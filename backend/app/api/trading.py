from typing import Annotated
from uuid import UUID
from fastapi import APIRouter,HTTPException,Query
from psycopg import Error as DatabaseError
from app.advisor.advanced_models import (SelectMarket,RefreshMarket,SnapshotView,TradingPlan,DepthQuote,ReservePlan,
                                         TradingOperations,SettleOperation,TradingOperation,HybridSourceStatus)
from app.advisor.models import ProfileView
from app.advisor.repository import Conflict
from app.advisor.blizzard import ProviderUnavailable
from app.advisor.trading_repository import TradingRepository

router=APIRouter(prefix="/advisor",tags=["Advanced Gold Advisor"])


def perform(action):
    try:return action(TradingRepository())
    except Conflict as e:raise HTTPException(409,str(e)) from None
    except ProviderUnavailable as e:raise HTTPException(503,str(e)) from None
    except ValueError as e:raise HTTPException(422,str(e)) from None
    except DatabaseError:raise HTTPException(503,"Base del Advisor no disponible o faltan migraciones 009/010.") from None


@router.post("/market/select",response_model=ProfileView)
def select_market(request:SelectMarket):return perform(lambda repo:repo.select(request))


@router.post("/market/refresh",response_model=SnapshotView)
def refresh_market(request:RefreshMarket):return perform(lambda repo:repo.refresh(request))


@router.get("/advanced-plan",response_model=TradingPlan)
def advanced_plan():return perform(lambda repo:repo.plan())


@router.get("/depth",response_model=DepthQuote)
def depth(item_key:Annotated[str,Query(min_length=1,max_length=200)],quantity:Annotated[int,Query(ge=1,le=1000000)]=1):
    return perform(lambda repo:repo.depth(item_key,quantity))


@router.get("/operations",response_model=TradingOperations)
def operations():return perform(lambda repo:repo.operations())


@router.post("/operations/reserve",response_model=TradingOperations)
def reserve(request:ReservePlan):return perform(lambda repo:repo.reserve(request))


@router.post("/operations/{operation_id}/result",response_model=TradingOperation)
def result(operation_id:UUID,request:SettleOperation):return perform(lambda repo:repo.settle(str(operation_id),request))


@router.get("/hybrid-status",response_model=HybridSourceStatus)
def hybrid_status():
    from app.advisor.updater import state
    from app.core.config import settings
    def read(repo):
        with repo.connect() as c:
            native=c.execute("SELECT count(*) AS n FROM partial_exports WHERE sealed AND canonical_version=2 AND dataset='launch'").fetchone()['n']
            bound=c.execute("SELECT count(*) AS n FROM advisor_auctionator_bindings").fetchone()['n']
        return HybridSourceStatus(periodic_enabled=settings.blizzard_periodic_enabled,refresh_seconds=settings.blizzard_refresh_seconds,
            official_retention_days=settings.blizzard_book_retention_days,last_attempt=state['last_attempt'],last_success=state['last_success'],
            updater_status=state['status'],persisted_native_launch_states=native,reviewed_binding_count=bound,
            notes=["El watcher/parser/archivador existente conserva los originales; no se cambia ni se importa automáticamente al actualizar Blizzard.",
                   "Bindings sólo a exports v2 launch sellados con recibo. La selección de house 113 no autoriza una captura ni confirma su identidad histórica.",
                   "El formato de captura actual declara native_scan_timestamp=null. m/l/h no son un scan reciente por la fecha de escritura del Lua.",
                   "Fallback únicamente para precios con fecha efectiva por ítem verificable. Sin profundidad válida no se recomiendan compras por cantidad.",
                   "Se purgan sólo libros oficiales vencidos, preservando los ligados a operaciones abiertas. Auctionator mantiene su retención y evidencia inmutable independientes."])
    return perform(read)
