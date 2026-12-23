"""PostgreSQL tests use the existing dedicated DB + isolated schema fixture."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app.advisor.models import AdvisorProfile, SaveProfile
from app.advisor.repository import AdvisorRepository, Conflict
from app.db.connection import connect
from app.main import create_app
from test_advisor import profile


def observe(view, **updates):
    return dict(id=str(uuid4()), expected_revision=view["revision"], item_key="101", name="Synthetic fixture",
                unit_price_copper="10000", quantity=10, kind="listing", observed_at=datetime.now(timezone.utc).isoformat(),
                reference="synthetic integration fixture", own_observation=True) | updates


def test_profile_quotes_plan_restart_and_idempotency(isolated_database):
    with TestClient(create_app()) as client:
        assert client.get("/advisor/profile").json()["revision"] == 0
        v = client.post("/advisor/profile", json=dict(expected_revision=0, profile=profile().model_dump(mode="json"))).json()
        assert v["revision"] == 1
        a = observe(v)
        assert client.post("/advisor/observations", json=a).status_code == 200
        assert client.post("/advisor/observations", json=a).status_code == 200
        assert client.post("/advisor/observations", json=a | dict(quantity=20)).status_code == 409
        assert client.post("/advisor/observations", json=observe(v, item_key="100", unit_price_copper="50000")).status_code == 200
        result = client.get("/advisor/plan")
        assert result.status_code == 200, result.text
        result = result.json()
        assert len(result["quotes"]) == 2
        assert next(r for r in result["recommendations"] if r["module"] == "crafting")["net_copper"] == "65000"
    with TestClient(create_app()) as fresh_client:
        assert fresh_client.get("/advisor/profile").json() == v
        assert len(fresh_client.get("/advisor/plan").json()["quotes"]) == 2
    with connect() as c:
        assert c.execute("SELECT count(*) AS n FROM partial_exports").fetchone()["n"] == 0
        assert c.execute("SELECT count(*) AS n FROM advisor_quotes").fetchone()["n"] == 2


def test_market_switch_revision_futures_and_exact_bigint(isolated_database):
    with TestClient(create_app()) as client:
        v = client.post("/advisor/profile", json=dict(expected_revision=0, profile=profile().model_dump(mode="json"))).json()
        a = observe(v, unit_price_copper=str(2**63-1))
        assert client.post("/advisor/observations", json=a).json()["unit_price_copper"] == str(2**63-1)
        future = observe(v, observed_at=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat())
        assert client.post("/advisor/observations", json=future).status_code == 422
        modified = v["profile"] | dict(market=v["profile"]["market"] | dict(economy_id="other-fixture"))
        assert client.post("/advisor/profile", json=dict(expected_revision=1, profile=modified)).status_code == 200
        assert client.post("/advisor/observations", json=observe(v)).status_code == 409
        assert client.get("/advisor/plan").json()["quotes"] == []
        assert client.post("/advisor/profile", json=dict(expected_revision=1, profile=modified)).status_code == 409


def test_unattested_market_blocks_writes(isolated_database):
    with TestClient(create_app()) as client:
        v = client.post("/advisor/profile", json=dict(expected_revision=0, profile=AdvisorProfile().model_dump(mode="json"))).json()
        assert client.post("/advisor/observations", json=observe(v)).status_code == 422
        assert client.get("/advisor/plan").json()["recommendations"] == []


def test_concurrent_first_save_detects_conflict(isolated_database):
    def save():
        try:
            return AdvisorRepository().save(SaveProfile(expected_revision=0, profile=profile())).revision
        except Conflict:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: save(), range(2)), key=str) == [1, "conflict"]


def test_farm_sessions_are_persisted_deduplicated_and_profitable(isolated_database):
    with TestClient(create_app()) as client:
        v = client.post("/advisor/profile", json=dict(expected_revision=0, profile=profile().model_dump(mode="json"))).json()
        session = dict(id=str(uuid4()), expected_revision=1, farm_id="open-world-aoe", route_name="fixture route", patch="fixture patch", ended_at=datetime.now(timezone.utc).isoformat(),
                       minutes=30, immediate_copper="10000", vendor_copper="20000", expenses_copper="5000", loot=[], notes="fixture same route and patch")
        assert client.post("/advisor/sessions", json=session).status_code == 200
        assert client.post("/advisor/sessions", json=session).status_code == 200
        assert client.post("/advisor/sessions", json=session | dict(minutes=31)).status_code == 409
        for i in range(1, 3):
            r = client.post("/advisor/sessions", json=session | dict(id=str(uuid4()), ended_at=(datetime.now(timezone.utc)-timedelta(days=i)).isoformat()))
            assert r.status_code == 200, r.text
        result = client.get("/advisor/plan").json()
        assert len(result["sessions"]) == 3
        assert next(r for r in result["recommendations"] if r["module"] == "farming")["net_copper"] == "50000"
