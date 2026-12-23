"""Synthetic laboratory vectors only; production has no fabricated prices or DE tables."""
from datetime import datetime,timedelta,timezone
from fractions import Fraction
from uuid import uuid4

import httpx
from pydantic import SecretStr
import pytest

from app.advisor.advanced_models import OrderBook,PriceLevel,SnapshotView
from app.advisor.blizzard import BlizzardMarketClient,ProviderUnavailable,normalize_books
from app.advisor.depth import acquire
from app.advisor.disenchant import VerifiedDisenchantTable,Outcome
from app.advisor.models import AdvisorProfile,ProfileView,AdvisorQuote
from app.advisor.planner import build_trading_plan
from app.core.config import settings

NOW=datetime(2026,12,23,20,tzinfo=timezone.utc)


def profile(**changes):
    p=AdvisorProfile().model_dump(mode='json')
    p.update(market=dict(region='US',ruleset='PvP',house='Horde',economy_id='fixture',attested=True,reference='synthetic fixture',auction_house_id=113,api_ruleset_id=1,
        selection_evidence=dict(selected_at=NOW.isoformat(),basis='explicit_user_in_game_comparison',confidence='high_operational',compared_materials=4,maximum_difference_bps=200,statement='synthetic declaration',limitations=['fixture'])),
        professions=[dict(name='Tailoring',level=300),dict(name='Enchanting',level=300)],
        recipes=[dict(id='fixture-craft',name='Fixture craft',profession='Tailoring',skill_required=250,known=True,confirmed_in_game=True,reference='fixture recipe',output_item='100',materials=[dict(item_key='101',quantity=3)])],
        trading_policy=dict(minimum_profit_copper='1000',minimum_roi_bps=1000,exit_discount_bps=0,max_batches_per_recipe=5,max_plan_actions=20,priority='net_profit',disenchant_context='fixture',forever_build='fixture'))
    p.update(changes)
    return AdvisorProfile.model_validate(p)


def book(key='101',levels=((1000,100),),*,divisible=True):
    return OrderBook(item_key=key,item_id=int(key.split(':')[1] if ':' in key else key),levels=[PriceLevel(unit_numerator=str(p),unit_denominator=1,quantity=q,auction_id=None if divisible else str(i+1),divisible=divisible) for i,(p,q) in enumerate(levels)],bid_only_units=0,as_of=NOW)


def snapshot(p):
    return SnapshotView(id=str(uuid4()),market_key=p.market.key,listing_as_of=NOW,commodity_as_of=NOW,received_at=NOW,namespace='dynamic-forever-us',house_id=113,content_hash='fixture',item_count=2,listing_count=10)


def plan(p=None,books=None,quotes=None,history=None,tables=(),header=None):
    p=p or profile()
    return build_trading_plan(ProfileView(revision=1,updated_at=NOW,profile=p),header or snapshot(p),books or [book(),book('100',((20000,10),))],quotes or [],[],history or {},now=NOW,tables=tables)


def test_depth_weighted_acquisition_and_indivisible_stacks():
    fill=acquire(book(levels=((100,3),(200,10))),5)
    assert (fill.cost,fill.quantity,fill.marginal)==(700,5,Fraction(200))
    assert Fraction(fill.cost,fill.quantity)==140
    b=book(divisible=False);b.levels=[PriceLevel(unit_numerator='1000',unit_denominator=3,quantity=3,auction_id='9',divisible=False)]
    fill=acquire(b,1)
    assert (fill.cost,fill.quantity,fill.auction_ids)==(1000,3,['9'])
    assert acquire(b,4) is None


def test_normalizer_preserves_variant_and_does_not_turn_bid_only_into_depth():
    raw={'auctions':[dict(id=1,item=dict(id=100,bonus_lists=[1]),quantity=1,buyout=100),dict(id=2,item=dict(id=100,bonus_lists=[2]),quantity=1,buyout=200),dict(id=3,item=dict(id=101),quantity=5,bid=10)]}
    books,count=normalize_books(raw,{'auctions':[]},NOW,NOW)
    assert count==3 and len(books)==3
    variants=[b for b in books if b.item_id==100]
    assert len({b.item_key for b in variants})==2
    assert next(b for b in books if b.item_id==101).levels==[]
    assert next(b for b in books if b.item_id==101).bid_only_units==5
    with pytest.raises(ProviderUnavailable):normalize_books(raw,raw,NOW,NOW)


def test_profit_roi_ceiling_and_exact_purchase_instructions():
    r=plan().selected[0]
    assert r.capital_copper=='3000' and r.estimated_net_copper=='16000'
    assert r.purchases[0].purchase_quantity==3
    assert r.purchases[0].maximum_unit_copper=='5757'
    assert plan(books=[book(levels=((5757,100),)),book('100',((20000,10),))]).selected
    assert not plan(books=[book(levels=((5758,100),)),book('100',((20000,10),))]).selected
    assert r.exits[0].exit=='venta_materiales' and r.exits[0].net_receipts_copper=='2850'


def test_optimizer_respects_shared_cash_inventory_and_depth():
    p=profile(gold_copper='7000',reserve_copper='1000',operation_cap_copper='5000',inventory=[dict(item_key='101',quantity=2)])
    r=p.recipes[0].model_dump();r.update(id='second',output_item='102')
    p=profile(gold_copper='7000',reserve_copper='1000',operation_cap_copper='5000',inventory=[dict(item_key='101',quantity=2)],recipes=[p.recipes[0].model_dump(),r])
    result=plan(p,books=[book(levels=((1000,3),(2000,2))),book('100',((20000,10),)),book('102',((22000,10),))])
    assert int(result.selected_capital_copper)<=6000
    assert sum(m.quantity for a in result.selected for m in a.inventory_used)<=2
    assert sum(m.quantity for a in result.selected for m in a.market_used)<=5
    assert len({a.output_item for a in result.selected})==len(result.selected)
    assert all(int(a.capital_copper)<=5000 for a in result.selected)


def test_cooldown_and_skill_missing_abstain():
    p=profile()
    for change in (dict(known=False),dict(cooldown_hours=96,ready_at=None),dict(cooldown_hours=96,ready_at=(NOW+timedelta(hours=1)).isoformat())):
        assert not plan(profile(recipes=[p.recipes[0].model_dump(mode='json')|change])).selected
    assert not plan(profile(professions=[dict(name='Tailoring',level=None)])).selected


def test_services_use_configured_receipts_and_confirmed_orders():
    p=profile();r=p.recipes[0].model_dump()|dict(sale_mode='service',customer_price_copper='30000',customer_materials=True,confirmed_orders=0)
    assert not plan(profile(recipes=[r])).selected
    r['confirmed_orders']=2
    result=plan(profile(recipes=[r]))
    assert len(result.selected)==2
    assert result.selected_capital_copper=='0' and result.estimated_net_copper=='60000'
    assert result.selected[0].exit_method=='service'


def test_no_false_disenchant_without_complete_forever_table():
    result=plan()
    assert any('Shuffle' in a for a in result.abstentions)
    assert next(x for x in result.ranking[0].exits if x.exit=='desencantar').net_receipts_copper is None
    with pytest.raises(ValueError):VerifiedDisenchantTable(100,'fixture','fixture','https://fixture.invalid',NOW,(Outcome(Fraction(1,2),(('102',1),)),),'uncommon')


def test_reviewed_table_uses_joint_exact_probabilities_and_context():
    table=VerifiedDisenchantTable(100,'fixture','fixture','https://fixture.invalid/reviewed',NOW,(Outcome(Fraction(1,4),(('102',1),)),Outcome(Fraction(3,4),(('102',3),('103',1)))),'uncommon')
    result=plan(books=[book(),book('100',((20000,10),)),book('102',((20000,10),)),book('103',((10000,10),))],tables=(table,))
    shuffle=next(r for r in result.ranking if r.recipe_id=='fixture-craft')
    # E[net]: .25*19000 + .75*(57000+9500) = 54625
    assert next(x for x in shuffle.exits if x.exit=='desencantar').net_receipts_copper=='54625'
    assert shuffle.strategy=='shuffle'
    assert plan(profile(trading_policy={'forever_build':'different'}),tables=(table,)).ranking[0].strategy=='craft'


def test_statistical_candidate_requires_history_and_own_sales_for_allocation():
    p=profile(recipes=[])
    books=[book('101',((50000,10),))]
    history={'101':[(NOW-timedelta(days=i),Fraction(100000)) for i in range(1,8)]}
    q=[AdvisorQuote(id=str(uuid4()),market_key=p.market.key,item_key='101',name='fixture',unit_price_copper='100000',quantity=10,kind='own_sale',observed_at=NOW-timedelta(days=i),received_at=NOW,reference='fixture') for i in range(1,4)]
    assert plan(p,books=books,history=history).ranking and not plan(p,books=books,history=history).selected
    result=plan(p,books=books,history=history,quotes=q)
    assert len(result.selected)==1 and result.selected[0].strategy=='statistical_flip'
    assert not plan(p,books=books,quotes=q).ranking


def test_stale_snapshot_never_allocates_or_rejuvenates_by_receipt():
    p=profile();s=snapshot(p).model_copy(update={'commodity_as_of':NOW-timedelta(hours=3),'received_at':NOW})
    assert not plan(p,header=s).selected


def test_adapter_keeps_oauth_in_memory_and_filters_errors(monkeypatch):
    monkeypatch.setattr(settings,'blizzard_client_id',SecretStr('fixture-client'))
    monkeypatch.setattr(settings,'blizzard_client_secret',SecretStr('fixture-secret'))
    requests=[]
    def handler(request):
        requests.append(request)
        if request.url.host=='oauth.battle.net':return httpx.Response(200,json={'access_token':'fixture-token','token_type':'bearer','expires_in':3600})
        assert request.headers['authorization']=='Bearer fixture-token'
        assert 'fixture-token' not in str(request.url)
        return httpx.Response(403,json={'reflected_secret':'fixture-secret'})
    source=BlizzardMarketClient(lambda:httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(ProviderUnavailable) as error:source.fetch(profile().market)
    assert 'fixture-secret' not in str(error.value) and 'fixture-token' not in str(error.value)
    assert '403' in str(error.value) and len(requests)==2


def test_provider_rate_limit_pauses_even_without_a_cached_snapshot(monkeypatch):
    monkeypatch.setattr(settings,'blizzard_client_id',SecretStr('fixture-client'))
    monkeypatch.setattr(settings,'blizzard_client_secret',SecretStr('fixture-secret'))
    requests=[]
    def handler(request):
        requests.append(request)
        return httpx.Response(429)
    source=BlizzardMarketClient(lambda:httpx.Client(transport=httpx.MockTransport(handler)))
    for _ in range(2):
        with pytest.raises(ProviderUnavailable):source.fetch(profile().market)
    assert len(requests)==1


def test_disenchant_table_never_assumes_a_variant_has_the_base_items_distribution():
    from app.advisor.disenchant import lookup
    table=VerifiedDisenchantTable(100,'fixture','fixture','https://fixture.invalid/reviewed',NOW,(Outcome(Fraction(1),(('102',1),)),),'uncommon')
    assert lookup('100',profile().trading_policy,(table,)) is table
    assert lookup('g:100:60',profile().trading_policy,(table,)) is None
