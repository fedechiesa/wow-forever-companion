from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.imports import router as imports_router
from app.api.items import router as items_router
from app.api.snapshots import router as snapshots_router
from app.api.partial import router as partial_router
from app.api.market import router as market_router
from app.api.evidence import router as evidence_router
from app.api.catalog import router as catalog_router
from app.api.capture import router as capture_router
from app.api.advisor import router as advisor_router
from app.api.trading import router as trading_router
from app.core.config import settings
from app.advisor.updater import lifespan


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name,lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(imports_router)
    app.include_router(items_router)
    app.include_router(snapshots_router)
    app.include_router(partial_router)
    app.include_router(market_router)
    app.include_router(evidence_router)
    app.include_router(catalog_router)
    app.include_router(capture_router)
    app.include_router(advisor_router)
    app.include_router(trading_router)
    return app


app = create_app()

