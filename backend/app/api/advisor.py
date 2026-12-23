"""Local single-user API. External providers remain disabled until documented access exists."""
from fastapi import APIRouter, HTTPException
from psycopg import Error as DatabaseError

from app.advisor.models import (
    AdvisorPlan, AdvisorQuote, AdvisorSources, FarmSession, ManualObservation, ProfileView, SaveProfile, SessionView,
)
from app.advisor.repository import AdvisorRepository, Conflict

router = APIRouter(prefix="/advisor", tags=["Gold Advisor"])


def perform(action):
    try:
        return action(AdvisorRepository())
    except Conflict as error:
        raise HTTPException(409, str(error)) from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except DatabaseError:
        raise HTTPException(503, "PostgreSQL no disponible o falta migración 008. Revisar configuración del servidor.") from None


@router.get("/profile", response_model=ProfileView)
def profile():
    return perform(lambda repo: repo.profile())


@router.post("/profile", response_model=ProfileView)
def save_profile(request: SaveProfile):
    return perform(lambda repo: repo.save(request))


@router.get("/plan", response_model=AdvisorPlan)
def plan():
    return perform(lambda repo: repo.plan())


@router.post("/observations", response_model=AdvisorQuote)
def observation(request: ManualObservation):
    return perform(lambda repo: repo.observation(request))


@router.post("/sessions", response_model=SessionView)
def session(request: FarmSession):
    return perform(lambda repo: repo.session(request))


@router.get("/sources", response_model=AdvisorSources)
def sources():
    return AdvisorSources(sources=[
        dict(id="manual", name="Observación propia en el juego", status="available", url="",
             detail="Entrada manual de precio unitario y cantidad; declarar mercado y hora real. Sin fechas de recepción usadas como scans."),
        dict(id="auctionator", name="Auctionator local", status="protected", url="/docs/PHASE_7_REAL_MARKET_INTEGRATION.md",
             detail="El watcher sólo archiva. Falta contexto económico revisado y autorización específica por SHA y destino. Extremos sin fecha no son precios actuales."),
        dict(id="wowfah", name="wowfah", status="reference_only", url="https://wowfah.com/terms",
             detail="Consulta y citas permitidas; recopilación masiva de precios prohibida. Sin adaptador automático."),
        dict(id="azerite", name="Azerite Exchange · API pública", status="needs_access", url="https://azerite.exchange/terms",
             detail="API /api/v1 con clave de cuenta y límites compartidos. Faltan credenciales y contrato documentado de Forever. Sin consultas a API interna."),
        dict(id="blizzard", name="Blizzard · Forever", status="available_selected_market", url="https://develop.battle.net/documentation",
             detail="OAuth y lectura real verificados. US/PvP/Horde/113 seleccionado explícitamente por el usuario con contraste en el juego; alta confianza operativa, sin certificar capturas históricas."),
    ])
