"""Price reconciliation only. A price fallback can never manufacture order depth."""
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
from fractions import Fraction

from .depth import exact


@dataclass(frozen=True)
class SourceObservation:
    source: str
    market_key: str
    item_key: str
    unit_price: Fraction
    effective_at: datetime | None
    received_at: datetime
    reference: str
    provenance_verified: bool
    authorized: bool
    semantics: str
    contains_depth: bool = False


@dataclass(frozen=True)
class ReconciledPrice:
    preferred: SourceObservation | None
    difference_bps: str | None
    reasons: tuple[str,...]
    usable: tuple[SourceObservation,...]


def reconcile(market_key,item_key,observations,*,now=None,discrepancy_bps=2500):
    now=now or datetime.now(timezone.utc)
    valid=[];reasons=[]
    for o in observations:
        if o.source not in ("blizzard_forever","auctionator_verified"):
            reasons.append("Fuente no reconocida.");continue
        if o.market_key!=market_key or o.item_key!=item_key:
            reasons.append(f"{o.source}: identidad o variante distinta; no se mezcla.");continue
        if not o.provenance_verified or not o.authorized:
            reasons.append(f"{o.source}: procedencia/autorización insuficiente.");continue
        if o.effective_at is None or o.semantics not in ("snapshot_unit_minimum","dated_scan_unit_minimum"):
            reasons.append(f"{o.source}: extremo o mínimo sin fecha efectiva de scan; adquisición/mtime no lo fechan.");continue
        age=now-o.effective_at
        ttl=timedelta(hours=2) if o.source=="blizzard_forever" else timedelta(minutes=30)
        if age<timedelta(0) or age>ttl:
            reasons.append(f"{o.source}: observación futura u obsoleta para su política.");continue
        if o.unit_price<=0:
            reasons.append(f"{o.source}: precio no positivo.");continue
        valid.append(o)
    latest={}
    for o in sorted(valid,key=lambda x:x.effective_at,reverse=True):latest.setdefault(o.source,o)
    values=list(latest.values())
    difference=None
    if len(values)>1:
        low=min(x.unit_price for x in values);high=max(x.unit_price for x in values)
        gap=(high-low)*10000/low
        difference=exact(gap)
        if gap>discrepancy_bps:
            return ReconciledPrice(None,difference,tuple(reasons+["Discrepancia significativa no resuelta: no se elige automáticamente un precio."]),tuple(values))
    preferred=max(values,key=lambda x:(x.effective_at,x.source=="blizzard_forever")) if values else None
    if preferred and preferred.source=="auctionator_verified" and not preferred.contains_depth:
        reasons.append("Fallback Auctionator de precio únicamente: sin profundidad ni ventas; no habilita compras por cantidad.")
    return ReconciledPrice(preferred,difference,tuple(reasons),tuple(values))


def read_bound_auctionator(c,market_key,wanted):
    """Only sealed, already-imported launch evidence with an explicit reviewed binding.

    No raw Lua is read or imported here. Current archive metadata explicitly has
    native_scan_timestamp=null, so native m/l/h cannot become a fresh quote.
    """
    rows=c.execute("""SELECT b.body AS binding,b.api_item_key,f.item_key,f.native_field,f.value,r.archive_metadata,r.acquired_at,
        r.source_sha256,e.id AS export_id FROM advisor_auctionator_bindings b
        JOIN partial_exports e ON e.id=b.export_id AND e.sealed AND e.canonical_version=2 AND e.dataset='launch'
        JOIN partial_capture_receipts r ON r.export_id=e.id AND r.source_sha256=b.source_sha256
        JOIN partial_export_facts f ON f.export_id=e.id AND f.market_id=b.native_market_id
            AND f.item_key=b.native_item_key AND f.native_field='m'
        WHERE b.market_key=%s AND b.api_item_key=ANY(%s)""",(market_key,sorted(wanted))).fetchall()
    result=[]
    for row in rows:
        binding=row['binding']
        if not binding.get('review_reference') or binding.get('approved_for_advisor') is not True:continue
        # A binding does not supply or override scan time. Only an explicitly
        # supported per-item scan record in verified archive metadata can do so.
        metadata=row['archive_metadata']
        timed=metadata.get('verified_scan_observations',[]) if metadata.get('schema_version')==2 else []
        matched=next((x for x in timed if x.get('item_key')==row['item_key'] and x.get('price_copper')==str(row['value'])
                      and x.get('source_sha256')==row['source_sha256'] and x.get('timestamp_evidence_ref')),None)
        effective=None
        if matched:
            try:
                effective=datetime.fromisoformat(matched['effective_at'])
                if effective.tzinfo is None:effective=None
            except (ValueError,KeyError,TypeError):pass
        result.append(SourceObservation(source="auctionator_verified",market_key=market_key,item_key=row['api_item_key'],
            unit_price=Fraction(row['value']),effective_at=effective,received_at=row['acquired_at'],
            reference=f"sealed-export:{row['export_id']}; capture-sha256:{row['source_sha256']}; {binding['review_reference']}",
            provenance_verified=True,authorized=True,semantics="dated_scan_unit_minimum" if effective else "undated_last_minimum"))
    return result
