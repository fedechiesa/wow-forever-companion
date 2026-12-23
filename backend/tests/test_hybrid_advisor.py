from datetime import timedelta
from fractions import Fraction
from unittest.mock import Mock

from app.advisor.hybrid import SourceObservation,reconcile,read_bound_auctionator
from app.advisor.models import ProfileView
from app.advisor.planner import build_trading_plan
from test_advanced_advisor import NOW,profile,book,snapshot


def observed(p,key='101',source='auctionator_verified',price=1000,**changes):
    args=dict(source=source,market_key=p.market.key,item_key=key,unit_price=Fraction(price),effective_at=NOW-timedelta(minutes=1),
              received_at=NOW,reference='synthetic verified-source fixture',provenance_verified=True,authorized=True,
              semantics='dated_scan_unit_minimum',contains_depth=False)
    return SourceObservation(**(args|changes))


def test_recent_valid_native_quote_wins_without_claiming_depth():
    p=profile()
    api=observed(p,source='blizzard_forever',price=1100,effective_at=NOW-timedelta(minutes=10),semantics='snapshot_unit_minimum',contains_depth=True)
    native=observed(p)
    r=reconcile(p.market.key,'101',[api,native],now=NOW)
    assert r.preferred is native and not r.preferred.contains_depth
    assert r.difference_bps=='1000'


def test_mtime_or_receipt_never_dates_undated_native_minimum():
    p=profile()
    n=observed(p,effective_at=None,received_at=NOW,semantics='undated_last_minimum')
    assert reconcile(p.market.key,'101',[n],now=NOW).preferred is None
    for changes in (dict(provenance_verified=False),dict(authorized=False),dict(effective_at=NOW-timedelta(minutes=31)),dict(item_key='g:101:15'),dict(market_key='other-market')):
        assert reconcile(p.market.key,'101',[observed(p,**changes)],now=NOW).preferred is None


def test_unresolved_discrepancy_blocks_valuation_instead_of_cherry_picking():
    p=profile()
    native=observed(p,price=1000)
    api=observed(p,source='blizzard_forever',price=5000,semantics='snapshot_unit_minimum')
    r=reconcile(p.market.key,'101',[native,api],now=NOW)
    assert r.preferred is None and r.difference_bps=='40000'


def test_price_only_fallback_supports_owned_stock_but_never_a_purchase():
    p=profile(inventory=[dict(item_key='101',quantity=3)])
    native=[observed(p),observed(p,key='100',price=20000)]
    result=build_trading_plan(ProfileView(revision=1,updated_at=NOW,profile=p),None,[],[],[],{},now=NOW,hybrid_observations=native)
    assert result.snapshot.primary_source=='auctionator_verified' and result.snapshot.depth_available is False
    assert len(result.selected)==1 and result.selected_capital_copper=='0'
    assert result.selected[0].market_used==[] and result.selected[0].estimated_net_copper=='16000'
    assert all('auctionator_verified' in x for x in result.selected[0].valuation_sources)
    empty=profile()
    result=build_trading_plan(ProfileView(revision=1,updated_at=NOW,profile=empty),None,[],[],[],{},now=NOW,hybrid_observations=native)
    assert result.selected==[]


def test_existing_schema_one_native_receipt_stays_undated_even_if_binding_claims_a_time():
    p=profile()
    row=dict(binding=dict(review_reference='fixture review',approved_for_advisor=True,effective_at=NOW.isoformat()),api_item_key='101',item_key='101',native_field='m',value=1000,
             archive_metadata=dict(schema_version=1,native_scan_timestamp=None,captured_at=NOW.isoformat()),acquired_at=NOW,source_sha256='a'*64,export_id=1)
    c=Mock();c.execute.return_value.fetchall.return_value=[row]
    points=read_bound_auctionator(c,p.market.key,{'101'})
    assert len(points)==1 and points[0].effective_at is None
    assert reconcile(p.market.key,'101',points,now=NOW).preferred is None


def test_hybrid_recommendation_preserves_both_clocks_and_source_depth():
    p=profile()
    api=snapshot(p)
    books=[book(),book('100',((20000,10),))]
    native=[observed(p,price=1050)]
    result=build_trading_plan(ProfileView(revision=1,updated_at=NOW,profile=p),api,books,[],[],{},now=NOW,hybrid_observations=native)
    row=next(x for x in result.source_comparisons if x.item_key=='101')
    assert len(row.observations)==2
    n=next(o for o in row.observations if o.source=='auctionator_verified')
    assert n.age_seconds==60 and n.effective_at!=n.received_at and not n.contains_depth
    assert result.selected[0].capital_copper=='3000'  # purchase is always the official curve


def test_conflicting_input_blocks_purchases_as_well_as_owned_valuation():
    p=profile()
    result=build_trading_plan(ProfileView(revision=1,updated_at=NOW,profile=p),snapshot(p),[book(),book('100',((20000,10),))],[],[],{},now=NOW,
                              hybrid_observations=[observed(p,price=5000)])
    assert not result.selected and not result.ranking


def test_single_source_price_anomaly_blocks_craft_and_retains_evidence():
    p=profile()
    history={'100':[(NOW-timedelta(days=i),Fraction(1000)) for i in range(1,8)]}
    result=build_trading_plan(ProfileView(revision=1,updated_at=NOW,profile=p),snapshot(p),[book(),book('100',((20000,10),))],[],[],history,now=NOW)
    assert not result.selected
    row=next(c for c in result.source_comparisons if c.item_key=='100')
    assert row.preferred_source is None and any('anómalo' in r for r in row.reasons)
    assert row.observations[0].price_copper=='20000'


def test_changed_hybrid_exit_reissues_action_id_even_with_the_same_official_snapshot():
    p=profile();view=ProfileView(revision=1,updated_at=NOW,profile=p)
    books=[b.model_copy(update={'as_of':NOW-timedelta(minutes=5)}) for b in (book(),book('100',((20000,10),)))]
    args=(view,snapshot(p),books,[],[],{})
    a=build_trading_plan(*args,now=NOW,hybrid_observations=[observed(p,key='100',price=19000,effective_at=NOW)]).selected[0]
    b=build_trading_plan(*args,now=NOW,hybrid_observations=[observed(p,key='100',price=21000,effective_at=NOW)]).selected[0]
    assert a.snapshot_id==b.snapshot_id and a.capital_copper==b.capital_copper
    assert a.id!=b.id and a.estimated_net_copper!=b.estimated_net_copper
