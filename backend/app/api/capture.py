"""Read-only operational/local quarantine view, independent of SQL."""
import os
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.local_capture.operations import load_config, compare_local_items, public_captures, public_status

router = APIRouter(prefix="/capture", tags=["Local capture (unverified, read only)"])


def configured(operation):
    try:
        config = load_config(os.environ.get("AUCTIONATOR_CAPTURE_CONFIG"))
        return operation(config.archive)
    except FileNotFoundError:
        raise HTTPException(503, "Captura local sin configurar") from None
    except Exception:
        raise HTTPException(503, "Archivo local no disponible o integridad no verificada") from None


@router.get("/status")
def status():
    return configured(public_status)


@router.get("/captures")
def captures(offset: Annotated[int, Query(ge=0, le=2147483647)] = 0):
    def page(root):
        rows = public_captures(root)
        return dict(items=rows[offset:offset+50], total=len(rows), has_more=offset+50 < len(rows))
    return configured(page)


@router.get("/items")
def items(capture_id: Annotated[str, Query(pattern=r"^[0-9a-f]{64}$")],
          search: Annotated[str, Query(pattern=r"^[0-9]{0,20}$")] = "",
          offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
          baseline_id: Annotated[str | None, Query(pattern=r"^[0-9a-f]{64}$")] = None):
    return configured(lambda root: compare_local_items(root, capture_id, baseline_id, search=search, offset=offset))
