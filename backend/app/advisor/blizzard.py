"""Official read-only Forever adapter. Credentials and OAuth tokens stay in memory."""
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from fractions import Fraction
from hashlib import sha256
import json
from threading import RLock
import time
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from app.core.config import settings
from .advanced_models import OrderBook, PriceLevel, SnapshotView

MAX_BYTES = 64 * 1024 * 1024


class ProviderUnavailable(ValueError):
    pass


def label(value):
    return value if isinstance(value, str) else value.get("en_US") if isinstance(value, dict) else None


def item_key(item):
    iid = item.get("id")
    if type(iid) is not int or not 0 < iid <= 2147483647:
        raise ProviderUnavailable("Blizzard devolvió un ID inválido; no se publica un snapshot parcial.")
    variant = {k:v for k,v in item.items() if k != "id" and v not in (None, [], {}, 0)}
    # Preserve every nonempty variant field, not just item ID. No suffix lookup
    # or alleged equivalence to Auctionator keys is inferred.
    if variant:
        digest = sha256(json.dumps(variant,sort_keys=True,separators=(",", ":")).encode()).hexdigest()
        return f"gr:{iid}:api-{digest}", iid
    return str(iid), iid


def normalize_books(ordinary, commodities, listing_at, commodity_at):
    groups = {}
    seen = set()
    for body, divisible, observed in ((ordinary,False,listing_at),(commodities,True,commodity_at)):
        rows = body.get("auctions", [])
        if not isinstance(rows,list) or len(rows) > 1000000:
            raise ProviderUnavailable("Formato o tamaño de publicaciones no soportado.")
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get("item"),dict):
                raise ProviderUnavailable("Publicación sin identidad; no se publica el snapshot.")
            key,iid = item_key(row["item"])
            auction_id,qty = row.get("id"),row.get("quantity")
            if type(auction_id) is not int or auction_id <= 0 or type(qty) is not int or not 0 < qty <= 1000000:
                raise ProviderUnavailable("Cantidad o ID de publicación inválidos.")
            if auction_id in seen:
                raise ProviderUnavailable("Publicaciones repetidas entre feeds; no se duplica profundidad.")
            seen.add(auction_id)
            group = groups.setdefault(key,dict(item_id=iid,levels=[],bid_only_units=0,as_of=observed))
            group["as_of"] = min(group["as_of"],observed)
            value = row.get("unit_price") if divisible else row.get("buyout")
            if value in (None,0) and not divisible:
                group["bid_only_units"] += qty
                continue
            if type(value) is not int or not 0 < value <= 2**63-1:
                raise ProviderUnavailable("Precio inválido; no se redondea ni omite evidencia.")
            price = Fraction(value,1 if divisible else qty)
            group["levels"].append((price,qty,str(auction_id),divisible))
    result = []
    for key,group in sorted(groups.items()):
        aggregated = defaultdict(int)
        individual = []
        for price,qty,aid,divisible in group["levels"]:
            if divisible:
                aggregated[price] += qty
            else:
                individual.append(PriceLevel(unit_numerator=str(price.numerator),unit_denominator=price.denominator,
                                              quantity=qty,auction_id=aid,divisible=False))
        levels = individual + [PriceLevel(unit_numerator=str(p.numerator),unit_denominator=p.denominator,
                                           quantity=q,auction_id=None,divisible=True) for p,q in aggregated.items()]
        levels.sort(key=lambda p:(Fraction(int(p.unit_numerator),p.unit_denominator),p.auction_id or ""))
        result.append(OrderBook(item_key=key,item_id=group["item_id"],levels=levels,
                                bid_only_units=group["bid_only_units"],as_of=group["as_of"]))
    return result,len(seen)


class BlizzardMarketClient:
    def __init__(self, client_factory=None):
        self.client_factory = client_factory or (lambda: httpx.Client(timeout=httpx.Timeout(40,connect=10),trust_env=False,follow_redirects=False))
        self._token = None
        self._expires = 0
        self._lock = RLock()
        self._cached = None
        self._next_refresh = 0
        self._retry_after = 0

    def fetch(self, market):
        if (market.region,market.ruleset,market.house,market.auction_house_id,market.api_ruleset_id) != ("US","PvP","Horde",113,1) or not market.selection_evidence:
            raise ProviderUnavailable("Seleccionar explícitamente US / PvP / Horde / 113 antes de actualizar.")
        with self._lock:
            if time.monotonic() < self._retry_after:
                raise ProviderUnavailable("Blizzard solicitó una pausa; reintentar después del intervalo de espera.")
            if self._cached and time.monotonic() < self._next_refresh and self._cached[0].market_key == market.key:
                return self._cached
            if not settings.blizzard_client_id or not settings.blizzard_client_secret or settings.blizzard_region.lower() != "us":
                raise ProviderUnavailable("Configurar las credenciales Blizzard de US sólo en backend/.env.")
            try:
                with self.client_factory() as client:
                    if not self._token or time.monotonic() >= self._expires:
                        response = client.post("https://oauth.battle.net/token",auth=httpx.BasicAuth(
                            settings.blizzard_client_id.get_secret_value(), settings.blizzard_client_secret.get_secret_value()),
                            data={"grant_type":"client_credentials"})
                        if response.status_code != 200:
                            if response.status_code == 429:self._retry_after=time.monotonic()+60
                            raise ProviderUnavailable(f"OAuth Blizzard: HTTP {response.status_code}. Credenciales y respuesta omitidas.")
                        body = response.json()
                        if not isinstance(body.get("access_token"),str) or not body["access_token"] or str(body.get("token_type","")).lower() != "bearer":
                            raise ProviderUnavailable("Contrato OAuth no válido.")
                        lifetime = body.get("expires_in")
                        if type(lifetime) is not int or lifetime < 60:
                            raise ProviderUnavailable("Caducidad OAuth no válida.")
                        self._token,self._expires = body["access_token"],time.monotonic()+lifetime-30

                    def read(path):
                        url = "https://us.api.blizzard.com"+path
                        with client.stream("GET",url,params={"namespace":"dynamic-forever-us","locale":"en_US"},
                                           headers={"Authorization":"Bearer "+self._token,"Accept":"application/json"}) as r:
                            if r.status_code != 200:
                                if r.status_code == 401:self._expires=0
                                if r.status_code == 429:self._retry_after=time.monotonic()+60
                                raise ProviderUnavailable(f"Blizzard devolvió HTTP {r.status_code}; no se publican datos parciales.")
                            raw = bytearray()
                            for chunk in r.iter_bytes():
                                if len(raw)+len(chunk)>MAX_BYTES:raise ProviderUnavailable("Respuesta Blizzard supera 64 MiB.")
                                raw.extend(chunk)
                            modified = parsedate_to_datetime(r.headers["last-modified"]).astimezone(timezone.utc)
                            if modified > datetime.now(timezone.utc)+timedelta(minutes=1):
                                raise ProviderUnavailable("Fecha futura en el snapshot Blizzard.")
                            body=json.loads(raw)
                            return body,modified,sha256(raw).hexdigest()

                    ordinary,listing_at,ordinary_hash = read("/data/wow/ruleset/1/auctions/113")
                    if ordinary.get("id") != 113 or label(ordinary.get("name")) != "Horde Auction House":
                        raise ProviderUnavailable("La identidad devuelta no coincide con la casa seleccionada.")
                    link = ordinary.get("commodities",{}).get("href")
                    if not link:
                        link = ordinary.get("commodities",{}).get("key",{}).get("href")
                    u=urlsplit(link or "")
                    if u.scheme != "https" or u.hostname != "us.api.blizzard.com" or u.port not in (None,443) or u.username or u.password or u.path != "/data/wow/ruleset/1/auctions/113/commodities":
                        raise ProviderUnavailable("Falta el enlace oficial de commodities de esta casa.")
                    commodities,commodity_at,commodity_hash = read(u.path)
                    if abs((commodity_at-listing_at).total_seconds())>300:
                        raise ProviderUnavailable("Los dos feeds pertenecen a cortes separados por más de 5 minutos.")
                    books,count = normalize_books(ordinary,commodities,listing_at,commodity_at)
                    digest=sha256((ordinary_hash+commodity_hash).encode()).hexdigest()
                    header=SnapshotView(id=str(uuid4()),market_key=market.key,listing_as_of=listing_at,commodity_as_of=commodity_at,
                                        received_at=datetime.now(timezone.utc),namespace="dynamic-forever-us",house_id=113,
                                        content_hash=digest,item_count=len(books),listing_count=count)
                    self._cached=(header,books)
                    self._next_refresh=time.monotonic()+300
                    return self._cached
            except ProviderUnavailable:
                raise
            except Exception:
                raise ProviderUnavailable("No se pudo validar la respuesta de Blizzard. No se registran tokens, credenciales ni errores de transporte sin filtrar.") from None


market_client = BlizzardMarketClient()
