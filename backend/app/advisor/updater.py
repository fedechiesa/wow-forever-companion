import asyncio
from contextlib import asynccontextmanager
from datetime import datetime,timezone
from app.core.config import settings
from .advanced_models import RefreshMarket
from .repository import profile_row
from .trading_repository import TradingRepository

state={"enabled":False,"last_attempt":None,"last_success":None,"status":"disabled"}


def update_once():
    repo=TradingRepository()
    with repo.connect() as c:
        view=profile_row(c.execute("SELECT revision,body,updated_at FROM advisor_profile WHERE singleton").fetchone())
    if not view.profile.market.auction_house_id:
        state['status']='awaiting_explicit_market';return
    state.update(last_attempt=datetime.now(timezone.utc).isoformat(),status='updating')
    try:
        repo.refresh(RefreshMarket(expected_revision=view.revision))
        # Official books only. Preserve headers/digests and any open operation's
        # snapshot; never touch Auctionator originals, exports or receipts.
        with repo.connect() as c:
            c.execute("""DELETE FROM advisor_order_books b USING advisor_market_snapshots s
                WHERE b.snapshot_id=s.id AND s.body->>'namespace'='dynamic-forever-us'
                AND s.commodity_as_of<now()-(%s*interval '1 day')
                AND NOT EXISTS(SELECT 1 FROM advisor_operations o WHERE o.status IN ('reserved','executed')
                    AND o.body->'action'->>'snapshot_id'=s.id::text)""",(settings.blizzard_book_retention_days,))
        state.update(last_success=datetime.now(timezone.utc).isoformat(),status='ready')
    except Exception:
        # Neither raw exceptions, URLs with auth nor credentials enter logs/state.
        state['status']='provider_unavailable_or_context_changed'


async def loop():
    while True:
        try:await asyncio.to_thread(update_once)
        except asyncio.CancelledError:raise
        except Exception:state['status']='updater_unavailable'
        await asyncio.sleep(settings.blizzard_refresh_seconds)


@asynccontextmanager
async def lifespan(app):
    task=None
    state['enabled']=settings.blizzard_periodic_enabled
    if settings.blizzard_periodic_enabled:task=asyncio.create_task(loop())
    try:yield
    finally:
        if task:
            task.cancel()
            try:await task
            except asyncio.CancelledError:pass
