from datetime import datetime,timedelta,timezone
from fractions import Fraction
import json
from uuid import uuid4

from psycopg.types.json import Jsonb

from app.db.connection import connect
from .advanced_models import SnapshotView,OrderBook,DepthQuote,TradingOperation,TradingOperations
from .blizzard import market_client
from .depth import acquire,exact
from .disenchant import VERIFIED_TABLES
from .models import AdvisorProfile,AdvisorQuote,MarketSelectionEvidence
from .planner import build_trading_plan
from .repository import profile_row,check_revision,Conflict


WATCH = ["14342","14256","16203","13463","13468"]


class TradingRepository:
    def __init__(self,connection_factory=connect,provider=market_client):
        self.connect=connection_factory
        self.provider=provider

    def select(self,request):
        with self.connect() as c:
            old=c.execute("SELECT body FROM advisor_market_selections WHERE request_id=%s",(request.request_id,)).fetchone()
            if old:
                if old['body']['request']!=request.model_dump(mode="json"):raise Conflict("ID de selección ya usado con otra evidencia.")
                return profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton").fetchone())
            view=profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton FOR UPDATE").fetchone())
            check_revision(view,request.expected_revision)
            evidence=MarketSelectionEvidence(selected_at=datetime.now(timezone.utc),basis="explicit_user_in_game_comparison",confidence="high_operational",
                compared_materials=request.compared_materials,maximum_difference_bps=request.maximum_difference_bps,statement=request.statement,
                limitations=["La API devuelve casas de otros rulesets dentro del mismo índice; la ruta por sí sola no certifica la partición económica.",
                             "El usuario reporta cuatro materiales con diferencias inferiores al 2%; no aportó los cuatro precios individuales del juego.",
                             "Selección operativa del usuario; no verifica capturas históricas de Auctionator ni autoriza su importación."])
            body=view.profile.model_dump(mode="json")
            body['market']=dict(region="US",ruleset="PvP",house="Horde",economy_id="blizzard-forever-us-house-113",attested=True,
                                reference=request.statement,auction_house_id=113,api_ruleset_id=1,selection_evidence=evidence.model_dump(mode="json"))
            body=AdvisorProfile.model_validate(body).model_dump(mode="json")
            c.execute("INSERT INTO advisor_market_selections(request_id,body) VALUES(%s,%s)",(request.request_id,Jsonb(dict(request=request.model_dump(mode="json"),evidence=evidence.model_dump(mode="json")))))
            if view.revision:
                row=c.execute("UPDATE advisor_profile SET body=%s,revision=revision+1,updated_at=now() WHERE singleton RETURNING revision,body,updated_at",(Jsonb(body),)).fetchone()
            else:
                row=c.execute("INSERT INTO advisor_profile(singleton,revision,body) VALUES(TRUE,1,%s) RETURNING revision,body,updated_at",(Jsonb(body),)).fetchone()
            return profile_row(row)

    def refresh(self,request):
        with self.connect() as c:
            view=profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton").fetchone())
            check_revision(view,request.expected_revision)
        header,books=self.provider.fetch(view.profile.market)
        with self.connect() as c:
            current=profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton FOR SHARE").fetchone())
            check_revision(current,request.expected_revision)
            if current.profile.market.key!=header.market_key:raise Conflict("La fuente no coincide con el mercado seleccionado.")
            row=c.execute("""INSERT INTO advisor_market_snapshots(id,market_key,content_hash,listing_as_of,commodity_as_of,body)
                VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING body""",
                (header.id,header.market_key,header.content_hash,header.listing_as_of,header.commodity_as_of,Jsonb(header.model_dump(mode="json")))).fetchone()
            if row:
                with c.cursor().copy("COPY advisor_order_books(snapshot_id,item_key,body) FROM STDIN") as copy:
                    for b in books:copy.write_row((header.id,b.item_key,json.dumps(b.model_dump(mode="json"),separators=(',',':'))))
                return header
            row=c.execute("""SELECT body FROM advisor_market_snapshots WHERE market_key=%s AND content_hash=%s
                AND listing_as_of=%s AND commodity_as_of=%s""",(header.market_key,header.content_hash,header.listing_as_of,header.commodity_as_of)).fetchone()
            return SnapshotView.model_validate(row['body'])

    @staticmethod
    def snapshot(c,key):
        row=c.execute("""SELECT body FROM advisor_market_snapshots WHERE market_key=%s
            ORDER BY LEAST(listing_as_of,commodity_as_of) DESC,received_at DESC LIMIT 1""",(key,)).fetchone()
        if not row:return None
        s=SnapshotView.model_validate(row['body'])
        return s.model_copy(update=dict(stale=min(s.listing_as_of,s.commodity_as_of)<datetime.now(timezone.utc)-timedelta(hours=2)))

    @staticmethod
    def operations_in(c,all_rows=False):
        rows=c.execute("SELECT body FROM advisor_operations"+(" ORDER BY (body->>'created_at') DESC LIMIT 200" if all_rows else " WHERE status IN ('reserved','executed')")).fetchall()
        if len(rows)>1000:raise Conflict("Demasiadas operaciones abiertas; no se calcula con reservas truncadas.")
        return [TradingOperation.model_validate(r['body']) for r in rows]

    def operations(self):
        with self.connect() as c:return TradingOperations(operations=self.operations_in(c,True))

    def _plan(self,c,view):
        p=view.profile
        snapshot=self.snapshot(c,p.market.key)
        operations=self.operations_in(c)
        wanted=set(WATCH)
        for r in p.recipes:
            wanted.add(r.output_item);wanted.update(m.item_key for m in r.materials)
        for i in p.inventory:wanted.add(i.item_key)
        for t in VERIFIED_TABLES:
            wanted.add(str(t.item_id))
            for o in t.outcomes:wanted.update(key for key,_ in o.materials)
        from .hybrid import read_bound_auctionator
        hybrid=read_bound_auctionator(c,p.market.key,wanted)
        if not snapshot:return build_trading_plan(view,None,[],[],operations,{},hybrid_observations=hybrid)
        rows=c.execute("SELECT body FROM advisor_order_books WHERE snapshot_id=%s AND (item_key=ANY(%s) OR (body->>'item_id')::int=ANY(%s))",
                       (snapshot.id,sorted(wanted),[t.item_id for t in VERIFIED_TABLES])).fetchall()
        books=[OrderBook.model_validate(r['body']) for r in rows]
        qr=c.execute("""SELECT body FROM advisor_quotes WHERE market_key=%s AND observed_at>=now()-interval '14 days'
            AND body->>'kind'='own_sale' LIMIT 5001""",(p.market.key,)).fetchall()
        if len(qr)>5000:raise Conflict("Ventas propias exceden el límite de evaluación; no se truncan.")
        hist=c.execute("""SELECT b.item_key,b.body,s.commodity_as_of,s.listing_as_of FROM advisor_order_books b
            JOIN advisor_market_snapshots s ON s.id=b.snapshot_id WHERE s.market_key=%s AND b.item_key=ANY(%s)
            AND s.commodity_as_of>=now()-interval '14 days' ORDER BY s.commodity_as_of DESC LIMIT 20001""",(p.market.key,sorted(wanted))).fetchall()
        if len(hist)>20000:raise Conflict("Historial excesivo; no se publica un ranking parcial.")
        from .depth import minimum
        history={}
        for r in hist:
            book=OrderBook.model_validate(r['body']);price=minimum(book)
            if price is not None:history.setdefault(book.item_key,[]).append((book.as_of,price))
        return build_trading_plan(view,snapshot,books,[AdvisorQuote.model_validate(r['body']) for r in qr],operations,history,hybrid_observations=hybrid)

    def plan(self):
        with self.connect() as c:
            c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            view=profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton").fetchone())
            return self._plan(c,view)

    def depth(self,key,quantity):
        with self.connect() as c:
            c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            view=profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton").fetchone())
            s=self.snapshot(c,view.profile.market.key)
            if not s:raise Conflict("Actualizar primero el mercado oficial.")
            row=c.execute("SELECT body FROM advisor_order_books WHERE snapshot_id=%s AND item_key=%s",(s.id,key)).fetchone()
            b=OrderBook.model_validate(row['body']) if row else None
            fill=acquire(b,quantity)
            return DepthQuote(snapshot=s,item_key=key,requested_quantity=quantity,purchased_quantity=fill.quantity if fill else 0,
                total_available=sum(l.quantity for l in b.levels) if b else 0,cost_copper=str(fill.cost) if fill else None,
                average_unit_copper=exact(Fraction(fill.cost,fill.quantity)) if fill else None,marginal_unit_copper=exact(fill.marginal) if fill else None,
                levels=b.levels if b else [],warnings=(["Snapshot obsoleto: sólo consulta, no compra recomendada."] if s.stale else [])+
                (["No alcanza la cantidad publicada con compra directa."] if not fill else [])+["Profundidad publicada, sin órdenes de compra ni ventas confirmadas."])

    def reserve(self,request):
        with self.connect() as c:
            view=profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton FOR UPDATE").fetchone())
            previous=c.execute("SELECT body FROM advisor_operations WHERE request_id=%s",(request.request_id,)).fetchall()
            if previous:
                ops=[TradingOperation.model_validate(r['body']) for r in previous]
                if sorted(o.action.id for o in ops)!=sorted(request.action_ids) or any(o.action.snapshot_id!=request.snapshot_id or o.profile_revision!=request.expected_revision for o in ops):
                    raise Conflict("El ID de reserva ya se usó con otro plan.")
                return TradingOperations(operations=ops)
            check_revision(view,request.expected_revision)
            plan=self._plan(c,view)
            if not plan.snapshot or plan.snapshot.id!=request.snapshot_id or plan.snapshot.stale:raise Conflict("Recalcular con el snapshot vigente antes de reservar.")
            selected={a.id:a for a in plan.selected}
            if len(set(request.action_ids))!=len(request.action_ids) or any(a not in selected for a in request.action_ids):
                raise Conflict("Sólo se reservan operaciones del plan financiable recalculado; el ranking no es una cartera.")
            result=[];now=datetime.now(timezone.utc)
            for aid in request.action_ids:
                op=TradingOperation(id=str(uuid4()),request_id=request.request_id,market_key=view.profile.market.key,profile_revision=view.revision,
                    created_at=now,updated_at=now,status="reserved",action=selected[aid])
                c.execute("INSERT INTO advisor_operations(id,request_id,market_key,status,body) VALUES(%s,%s,%s,%s,%s)",
                          (op.id,op.request_id,op.market_key,op.status,Jsonb(op.model_dump(mode="json"))))
                c.execute("INSERT INTO advisor_operation_events(operation_id,body) VALUES(%s,%s)",(op.id,Jsonb(op.model_dump(mode="json"))))
                result.append(op)
            return TradingOperations(operations=result)

    def settle(self,operation_id,request):
        with self.connect() as c:
            view=profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton FOR UPDATE").fetchone())
            row=c.execute("SELECT body FROM advisor_operations WHERE id=%s FOR UPDATE",(operation_id,)).fetchone()
            if not row:raise Conflict("Operación no encontrada.")
            old=TradingOperation.model_validate(row['body'])
            if old.status!=request.expected_status:raise Conflict("La operación cambió; recargar antes de registrar su resultado.")
            if old.status=="executed" and request.status=="cancelled":raise Conflict("Una compra ejecutada debe liquidarse con ingresos y gastos reales, aunque termine en pérdida.")
            data=old.model_dump(mode="json")|request.model_dump(mode="json",exclude={'expected_status'})
            data['updated_at']=datetime.now(timezone.utc)
            if request.status=="settled":
                if old.action.inventory_used and request.actual_inventory_basis_copper is None:
                    raise ValueError("Declarar el coste contable real de materiales propios para comparar beneficio económico.")
                cash=int(request.actual_gross_copper)-int(request.actual_fees_copper)-int(request.actual_cost_copper)
                realized=cash-int(request.actual_inventory_basis_copper or 0)
                data.update(realized_profit_copper=str(realized),estimate_error_copper=str(realized-int(old.action.estimated_net_copper)))
                body=view.profile.model_dump(mode="json")
                balance=int(body['gold_copper'])+cash
                if not 0<=balance<=2**63-1:raise ValueError("El resultado deja el saldo fuera de rango; revisar costes e ingresos.")
                body['gold_copper']=str(balance)
                used={m.item_key:m.quantity for m in old.action.inventory_used}
                for i in body['inventory']:
                    if i['quantity']<used.get(i['item_key'],0):raise Conflict("Inventario reservado ya no coincide; revisar antes de liquidar.")
                    i['quantity']-=used.get(i['item_key'],0)
                for recipe in body['recipes']:
                    if recipe['id']==old.action.recipe_id and old.action.strategy=='service':
                        recipe['confirmed_orders']=max(0,recipe.get('confirmed_orders',0)-1)
                    if recipe['id']==old.action.recipe_id and recipe.get('cooldown_hours',0):
                        execution=old.updated_at if old.status=="executed" else datetime.now(timezone.utc)
                        ready=execution+timedelta(hours=recipe['cooldown_hours'])
                        previous=datetime.fromisoformat(recipe['ready_at']) if recipe.get('ready_at') else ready
                        recipe['ready_at']=max(ready,previous).isoformat()
                c.execute("UPDATE advisor_profile SET body=%s,revision=revision+1,updated_at=now() WHERE singleton",(Jsonb(body),))
            op=TradingOperation.model_validate(data)
            c.execute("UPDATE advisor_operations SET body=%s,status=%s WHERE id=%s",(Jsonb(op.model_dump(mode="json")),op.status,op.id))
            c.execute("INSERT INTO advisor_operation_events(operation_id,body) VALUES(%s,%s)",(op.id,Jsonb(op.model_dump(mode="json"))))
            return op
