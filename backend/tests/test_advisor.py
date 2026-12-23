"""All quotes in these tests are synthetic fixtures, never shipped as market data."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app.advisor.engine import after_cut, build_plan, character_context
from app.advisor.models import AdvisorProfile, AdvisorQuote, ManualObservation, ProfileView, SessionView
from app.main import create_app

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


def profile(**updates):
    base = AdvisorProfile().model_dump()
    base.update(market=dict(region="US", ruleset="PvP", house="Horde", economy_id="fixture-market", attested=True, reference="fixture identity"),
                professions=[dict(name="Tailoring", level=300)],
                recipes=[dict(id="fixture-craft", name="Fixture craft", profession="Tailoring", skill_required=250,
                              known=True, confirmed_in_game=True, reference="fixture recipe, not real game data",
                              output_item="100", output_quantity=2, materials=[dict(item_key="101", quantity=3)])])
    base.update(updates)
    return AdvisorProfile.model_validate(base)


def quote(p, key="101", price="10000", **updates):
    return AdvisorQuote.model_validate(dict(id=str(uuid4()), market_key=p.market.key, item_key=key, name="Fixture item",
        unit_price_copper=price, quantity=10, kind="listing", observed_at=NOW, received_at=NOW,
        reference="synthetic fixture only") | updates)


def plan(p=None, quotes=None, sessions=None):
    p = p or profile()
    return build_plan(ProfileView(revision=1, updated_at=NOW, profile=p),
                      [quote(p), quote(p, "100", "50000")] if quotes is None else quotes, sessions or [], now=NOW)


def crafts(result):
    return [r for r in result.recommendations if r.module == "crafting"]


def test_exact_cost_commission_profit_and_roi():
    r = crafts(plan())[0]
    assert r.capital_copper == "30000"
    assert r.net_copper == "65000"  # output 100000 less 5000 fee and 30000 materials
    assert r.roi_bps == str(65000 * 10000 // 30000)
    assert len(r.evidence) == 2 and r.confidence == "low" and r.conditional
    assert after_cut(1, 500) == 0
    assert after_cut(2**63 - 1, 500) == (2**63 - 1) - ((2**63 - 1)*500+9999)//10000


def test_inventory_has_opportunity_cost_but_reduces_cash():
    r = crafts(plan(profile(inventory=[dict(item_key="101", quantity=3)])))[0]
    assert r.capital_copper == "0" and r.net_copper == "65000" and r.roi_bps is None


@pytest.mark.parametrize("updates", [dict(gold_copper="1000000"), dict(operation_cap_copper="29999"),
    dict(professions=[dict(name="Tailoring", level=None)]), dict(professions=[dict(name="Tailoring", level=249)])])
def test_capital_reserve_and_profession_constraints(updates):
    assert not crafts(plan(profile(**updates)))


@pytest.mark.parametrize("change", [dict(known=False), dict(confirmed_in_game=False),
    dict(cooldown_hours=96, ready_at=None), dict(cooldown_hours=96, ready_at=NOW+timedelta(hours=1))])
def test_recipe_knowledge_and_cooldowns(change):
    p = profile()
    p = profile(recipes=[p.recipes[0].model_dump() | change])
    assert not crafts(plan(p))


def test_ready_cooldown_and_service_deposit_costs():
    p = profile(deposit_budget_copper="1000")
    p = profile(deposit_budget_copper="1000", recipes=[p.recipes[0].model_dump() | dict(cooldown_hours=96, ready_at=NOW, service_fee_copper="1000")])
    r = crafts(plan(p))[0]
    assert r.capital_copper == "32000" and r.net_copper == "63000"


def test_stale_missing_depth_wrong_market_and_undated_not_used():
    p = profile()
    for bad in (quote(p, observed_at=NOW-timedelta(hours=2, seconds=1)), quote(p, quantity=2), quote(p, market_key="different")):
        assert not crafts(plan(p, [bad, quote(p, "100", "50000")]))
    p.market.attested = False
    assert plan(p).recommendations == []
    assert plan(p).market_attested is False


def test_extreme_current_price_is_excluded_after_three_distinct_days():
    p = profile()
    qs = [quote(p, price="1000000"), quote(p, "100", "50000")]
    qs += [quote(p, observed_at=NOW-timedelta(days=i), price="10000") for i in range(1, 4)]
    assert not crafts(plan(p, qs))


def test_listing_quantity_never_becomes_sales_or_liquidity():
    p = profile()
    qs = [quote(p, price="100", quantity=1_000_000, observed_at=NOW-timedelta(days=i)) for i in range(10)]
    assert not any(r.module == "flipping" for r in plan(p, qs).recommendations)
    assert any(a.module == "disenchant" for a in plan(p, qs).abstentions)


def test_flips_require_distinct_sale_days_discount_and_cap():
    p = profile()
    qs = [quote(p, price="7000")] + [quote(p, price="10000", kind="own_sale", observed_at=NOW-timedelta(days=i)) for i in range(1,4)]
    flip = next(r for r in plan(p, qs).recommendations if r.module == "flipping")
    assert flip.net_copper == "1550" and flip.capital_copper == "7000"
    same_day = [quote(p, price="10000", kind="own_sale", observed_at=NOW-timedelta(hours=i)) for i in range(1,4)]
    assert not any(r.module == "flipping" for r in plan(p, [qs[0], *same_day]).recommendations)


def test_consumables_compare_batch_rounding_service_cost_and_weekly_reserve():
    p = profile(consumables=[dict(item_key="100", name="Fixture consumable", per_raid=3, recipe_id="fixture-craft")])
    result = plan(p)
    assert result.raid_cost_copper == "60000"  # two batches of three reagents
    assert result.weekly_cost_copper == "120000"
    assert result.consumables[0].buy_copper == "150000"
    assert result.consumables[0].chosen == "Materiales + crafter"


def test_weekly_reserve_protects_crafting_capital():
    p = profile(gold_copper="100000", reserve_copper="0", consumables=[dict(item_key="100", name="Fixture", per_raid=2)])
    assert not crafts(plan(p)) and plan(p).spendable_copper == "0"


def test_int64_money_remains_exact_in_json_and_rejects_floats():
    p = profile()
    maxq = quote(p, price=str(2**63-1))
    assert f'"{2**63-1}"' in maxq.model_dump_json()
    for value in (True, 0.1, 100, "1.0", "-1", str(2**63)):
        with pytest.raises(ValueError):
            AdvisorProfile(gold_copper=value)


def test_duplicate_inventory_materials_and_timezone_rejected():
    with pytest.raises(ValueError):
        profile(inventory=[dict(item_key="101", quantity=1)] * 2)
    p = profile()
    with pytest.raises(ValueError):
        quote(p, observed_at=datetime(2026, 12, 23))
    with pytest.raises(ValueError):
        profile(recipes=[p.recipes[0].model_dump() | dict(materials=[dict(item_key="101", quantity=1)]*2)])


def test_farming_only_realized_income_is_in_estimated_profit():
    p = profile()
    sessions = [SessionView(id=str(uuid4()), farm_id="open-world-aoe", route_name="fixture route", patch="fixture patch", ended_at=NOW-timedelta(days=i), minutes=30,
        immediate_copper="10000", vendor_copper="20000", expenses_copper="5000", loot=[dict(item_key="101", quantity=1)],
        notes="fixture route and patch", character_context=character_context(p)) for i in range(3)]
    farm = next(r for r in plan(p, sessions=sessions).recommendations if r.module == "farming")
    assert farm.net_copper == "50000" and len(farm.session_ids) == 3
    assert "19000 copper/h" in " ".join(farm.calculation)
    assert not any(r.module == "farming" for r in plan(p, sessions=sessions[:2]).recommendations)
    sessions[0].character_context = "different spec"
    assert not any(r.module == "farming" for r in plan(p, sessions=sessions).recommendations)


def test_http_sources_no_external_io_and_invalid_money_before_database():
    with TestClient(create_app()) as client:
        assert client.get("/advisor/sources").json()["sources"][0]["status"] == "available"
        r = client.post("/advisor/profile", json=dict(expected_revision=0, profile=dict(gold_copper=1.5)))
        assert r.status_code == 422
        r = client.post("/advisor/observations", json=dict(id=str(uuid4()), expected_revision=1, item_key="101", name="Fixture",
             unit_price_copper="100", quantity=True, observed_at=NOW.isoformat(), reference="fixture", own_observation=True))
        assert r.status_code == 422


def test_default_profile_matches_character_and_does_not_invent_skills():
    p = AdvisorProfile()
    assert (p.character_class, p.race, p.level, p.gold_copper, p.mount_percent) == ("Mage", "Orc", 60, "4000000", 60)
    assert not p.market.attested and all(x.level is None for x in p.professions)
    assert p.recipes == [] and p.inventory == [] and p.goal_copper is None


def test_farming_does_not_mix_routes_or_patches():
    p = profile()
    sessions = [SessionView(id=str(uuid4()), farm_id="open-world-aoe", route_name="route-a", patch="patch-a",
        ended_at=NOW-timedelta(days=i), minutes=30, immediate_copper="10000", vendor_copper="20000",
        expenses_copper="5000", loot=[], notes="fixture", character_context=character_context(p)) for i in range(3)]
    sessions[0].patch = "patch-b"
    assert not any(r.module == "farming" for r in plan(p, sessions=sessions).recommendations)
    sessions[0].patch = "patch-a"
    sessions[0].route_name = "route-b"
    assert not any(r.module == "farming" for r in plan(p, sessions=sessions).recommendations)


def test_native_item_variants_are_preserved_and_never_merged():
    p = profile()
    assert quote(p, key="g:123:15").item_key == "g:123:15"
    assert quote(p, key="gr:123:random_suffix").item_key == "gr:123:random_suffix"
    for bad in ("00123", "123:unknown-variant", "g:123:015", "2147483648"):
        with pytest.raises(ValueError):
            quote(p, key=bad)
    qs = [quote(p, key="g:101:15"), quote(p, "100", "50000")]
    assert not crafts(plan(p, qs))
