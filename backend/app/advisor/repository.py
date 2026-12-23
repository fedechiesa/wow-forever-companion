from datetime import datetime, timedelta, timezone

from psycopg.types.json import Jsonb

from app.db.connection import connect
from .engine import FARMS, build_plan, character_context, eligible_farm
from .models import AdvisorProfile, AdvisorQuote, FarmSession, ManualObservation, ProfileView, SaveProfile, SessionView


class Conflict(ValueError):
    pass


def profile_row(row):
    return (ProfileView(revision=row["revision"], updated_at=row["updated_at"], profile=AdvisorProfile.model_validate(row["body"]))
            if row else ProfileView(revision=0, updated_at=None, profile=AdvisorProfile()))


def check_revision(view, revision):
    if revision != view.revision:
        raise Conflict("El perfil cambió en otra ventana. Recargar antes de guardar.")


def check_time(value):
    if value > datetime.now(timezone.utc) + timedelta(seconds=5):
        raise ValueError("La observación o sesión no puede tener fecha futura.")


class AdvisorRepository:
    def __init__(self, connection_factory=connect):
        self.connect = connection_factory

    def profile(self):
        with self.connect() as c:
            return profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton").fetchone())

    def save(self, request: SaveProfile):
        body = request.profile.model_dump(mode="json")
        with self.connect() as c:
            current=c.execute("SELECT body FROM advisor_profile WHERE singleton FOR UPDATE").fetchone()
            ready=c.execute("SELECT to_regclass('advisor_operations') AS name").fetchone()['name']
            if current and ready and c.execute("SELECT 1 FROM advisor_operations WHERE status IN ('reserved','executed') LIMIT 1").fetchone():
                if any(current['body'].get(k,[])!=body.get(k,[]) for k in ('gold_copper','inventory')):
                    raise Conflict("Liquidar o cancelar las operaciones abiertas antes de ajustar manualmente oro o inventario; el registro aplica el resultado al saldo.")
            if request.expected_revision == 0:
                row = c.execute("""INSERT INTO advisor_profile(singleton,revision,body) VALUES(TRUE,1,%s)
                    ON CONFLICT DO NOTHING RETURNING revision,body,updated_at""", (Jsonb(body),)).fetchone()
            else:
                row = c.execute("""UPDATE advisor_profile SET revision=revision+1,body=%s,updated_at=now()
                    WHERE singleton AND revision=%s RETURNING revision,body,updated_at""",
                                (Jsonb(body), request.expected_revision)).fetchone()
            if not row:
                raise Conflict("El perfil cambió en otra ventana. Recargar antes de guardar.")
            return profile_row(row)

    @staticmethod
    def locked_profile(c, revision):
        row = c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton FOR SHARE").fetchone()
        view = profile_row(row)
        check_revision(view, revision)
        if not view.profile.market.attested:
            raise ValueError("Confirmar identidad de mercado y guardar Mi personaje primero.")
        return view

    def observation(self, request: ManualObservation):
        check_time(request.observed_at)
        with self.connect() as c:
            view = self.locked_profile(c, request.expected_revision)
            q = AdvisorQuote(id=request.id, market_key=view.profile.market.key,
                             received_at=datetime.now(timezone.utc),
                             **request.model_dump(exclude={"expected_revision", "own_observation", "id"}))
            row = c.execute("""INSERT INTO advisor_quotes(id,market_key,item_key,observed_at,body)
                VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
                            (q.id, q.market_key, q.item_key, q.observed_at, Jsonb(q.model_dump(mode="json")))).fetchone()
            if not row:
                existing = c.execute("SELECT body FROM advisor_quotes WHERE id=%s", (q.id,)).fetchone()["body"]
                if {k:v for k,v in existing.items() if k != "received_at"} != q.model_dump(mode="json", exclude={"received_at"}):
                    raise Conflict("El ID ya corresponde a otra observación; no se sobrescribe evidencia.")
                return AdvisorQuote.model_validate(existing)
            return q

    def session(self, request: FarmSession):
        check_time(request.ended_at)
        with self.connect() as c:
            view = self.locked_profile(c, request.expected_revision)
            p = view.profile
            farm = next((f for f in FARMS if f.id == request.farm_id), None)
            if farm is None or not eligible_farm(farm, p):
                raise ValueError("Ruta incompatible con el personaje o el tiempo configurado.")
            s = SessionView(character_context=character_context(p), **request.model_dump(exclude={"expected_revision"}))
            row = c.execute("""INSERT INTO advisor_farm_sessions(id,market_key,ended_at,body) VALUES(%s,%s,%s,%s)
                ON CONFLICT DO NOTHING RETURNING id""", (s.id, p.market.key, s.ended_at, Jsonb(s.model_dump(mode="json")))).fetchone()
            if not row:
                previous = c.execute("SELECT body,market_key FROM advisor_farm_sessions WHERE id=%s", (s.id,)).fetchone()
                if previous["body"] != s.model_dump(mode="json") or previous["market_key"] != p.market.key:
                    raise Conflict("El ID ya corresponde a otra sesión; no se sobrescribe.")
            return s

    def plan(self):
        with self.connect() as c:
            c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            view = profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton").fetchone())
            key = view.profile.market.key
            rows = c.execute("""SELECT body FROM advisor_quotes WHERE market_key=%s AND observed_at >= now()-interval '14 days'
                ORDER BY observed_at DESC,id LIMIT 5001""", (key,)).fetchall()
            session_rows = c.execute("""SELECT body FROM advisor_farm_sessions WHERE market_key=%s AND ended_at >= now()-interval '30 days'
                ORDER BY ended_at DESC,id LIMIT 1001""", (key,)).fetchall()
            if len(rows) > 5000 or len(session_rows) > 1000:
                raise Conflict("Historial personal demasiado grande para este MVP; no se calculan recomendaciones con evidencia truncada.")
            return build_plan(view, [AdvisorQuote.model_validate(r["body"]) for r in rows],
                              [SessionView.model_validate(r["body"]) for r in session_rows])
