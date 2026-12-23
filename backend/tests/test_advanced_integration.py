from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from uuid import uuid4
from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from app.db.connection import connect
from app.advisor.blizzard import market_client
from app.advisor.models import AdvisorProfile
from test_advanced_advisor import profile,book,snapshot


@pytest.fixture
def client(isolated_database,monkeypatch):
    p=profile(gold_copper='7000',reserve_copper='1000')
    s=snapshot(p);now=datetime.now(timezone.utc)
    s=s.model_copy(update={'listing_as_of':now,'commodity_as_of':now,'received_at':now})
    books=[b.model_copy(update={'as_of':now}) for b in (book(),book('100',((20000,10),)))]
    monkeypatch.setattr(market_client,'fetch',lambda market:(s.model_copy(update={'market_key':market.key}),books))
    with TestClient(create_app()) as c:
        c.post('/advisor/profile',json=dict(expected_revision=0,profile=p.model_dump(mode='json')))
        yield c


def refreshed(client):
    r=client.post('/advisor/market/refresh',json={'expected_revision':1})
    assert r.status_code==200,r.text
    p=client.get('/advisor/advanced-plan')
    assert p.status_code==200,p.text
    return p.json()


def reservation(plan):
    return dict(request_id=str(uuid4()),expected_revision=1,snapshot_id=plan['snapshot']['id'],action_ids=[a['id'] for a in plan['selected']])


def test_explicit_selection_preserves_evidence_and_idempotency(isolated_database):
    with TestClient(create_app()) as c:
        body=dict(request_id=str(uuid4()),expected_revision=0,house_id=113,compared_materials=4,maximum_difference_bps=200,statement='Synthetic user statement only')
        r=c.post('/advisor/market/select',json=body)
        assert r.status_code==200,r.text
        v=r.json();m=v['profile']['market']
        assert m['auction_house_id']==113 and m['selection_evidence']['confidence']=='high_operational'
        assert len(m['selection_evidence']['limitations'])==3 and v['revision']==1
        assert c.post('/advisor/market/select',json=body).json()==v
        assert c.post('/advisor/market/select',json=body|dict(statement='different')).status_code==409
        with connect() as db:
            assert db.execute('SELECT count(*) AS n FROM advisor_market_selections').fetchone()['n']==1
            assert db.execute('SELECT count(*) AS n FROM partial_exports').fetchone()['n']==0


def test_refresh_is_atomic_and_deduplicates_source_snapshot(client):
    p=refreshed(client)
    assert len(p['selected'])==1
    same=client.post('/advisor/market/refresh',json={'expected_revision':1})
    assert same.json()['id']==p['snapshot']['id']
    with connect() as c:
        assert c.execute('SELECT count(*) AS n FROM advisor_market_snapshots').fetchone()['n']==1
        assert c.execute('SELECT count(*) AS n FROM advisor_order_books').fetchone()['n']==2
    d=client.get('/advisor/depth',params=dict(item_key='101',quantity=5)).json()
    assert d['cost_copper']=='5000' and d['average_unit_copper']=='1000'
    assert client.post('/advisor/market/refresh',json={'expected_revision':0}).status_code==422


def test_reserve_twice_never_double_spends_and_result_is_applied_once(client):
    p=refreshed(client);request=reservation(p)
    first=client.post('/advisor/operations/reserve',json=request)
    assert first.status_code==200,first.text
    op=first.json()['operations'][0]
    assert client.post('/advisor/operations/reserve',json=request).json()==first.json()
    assert client.post('/advisor/operations/reserve',json=request|dict(request_id=str(uuid4()))).status_code==409
    assert client.get('/advisor/advanced-plan').json()['committed_copper']=='3000'
    v=client.get('/advisor/profile').json()
    assert client.post('/advisor/profile',json=dict(expected_revision=1,profile=v['profile']|dict(gold_copper='9000'))).status_code==409
    executed=client.post(f"/advisor/operations/{op['id']}/result",json=dict(expected_status='reserved',status='executed',actual_cost_copper='3000'))
    assert executed.status_code==200,executed.text
    result=dict(expected_status='executed',status='settled',actual_cost_copper='3000',actual_gross_copper='20000',actual_fees_copper='1000')
    settled=client.post(f"/advisor/operations/{op['id']}/result",json=result)
    assert settled.status_code==200,settled.text
    assert settled.json()['realized_profit_copper']=='16000'
    assert settled.json()['estimate_error_copper']=='0'
    assert client.get('/advisor/profile').json()['profile']['gold_copper']=='23000'
    assert client.post(f"/advisor/operations/{op['id']}/result",json=result).status_code==409
    assert client.get('/advisor/profile').json()['profile']['gold_copper']=='23000'
    with connect() as c:assert c.execute('SELECT count(*) AS n FROM advisor_operation_events').fetchone()['n']==3


def test_concurrent_reservations_share_one_locked_budget(client):
    p=refreshed(client)
    requests=[reservation(p),reservation(p)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses=list(pool.map(lambda r:client.post('/advisor/operations/reserve',json=r).status_code,requests))
    assert sorted(statuses)==[200,409]


def test_owned_material_basis_and_cash_balance_are_distinct(client):
    view=client.get('/advisor/profile').json()
    new=view['profile']|dict(inventory=[dict(item_key='101',quantity=3)])
    client.post('/advisor/profile',json=dict(expected_revision=1,profile=new))
    client.post('/advisor/market/refresh',json={'expected_revision':2})
    p=client.get('/advisor/advanced-plan').json()
    request=reservation(p)|dict(expected_revision=2)
    op=client.post('/advisor/operations/reserve',json=request).json()['operations'][0]
    result=dict(expected_status='reserved',status='settled',actual_cost_copper='0',actual_gross_copper='20000',actual_fees_copper='1000')
    assert client.post(f"/advisor/operations/{op['id']}/result",json=result).status_code==422
    r=client.post(f"/advisor/operations/{op['id']}/result",json=result|dict(actual_inventory_basis_copper='3000'))
    assert r.status_code==200,r.text
    assert r.json()['realized_profit_copper']=='16000'
    view=client.get('/advisor/profile').json()
    assert view['profile']['gold_copper']=='26000' and view['profile']['inventory'][0]['quantity']==0


def test_periodic_retention_preserves_headers_open_operations_and_native_evidence(client):
    from psycopg.types.json import Jsonb
    from app.advisor.updater import update_once,state
    from datetime import timedelta
    refreshed(client)
    old=datetime.now(timezone.utc)-timedelta(days=31)
    expired,held=str(uuid4()),str(uuid4())
    with connect() as c:
        for sid in (expired,held):
            header=snapshot(profile()).model_copy(update=dict(id=sid,listing_as_of=old,commodity_as_of=old,content_hash=sid))
            c.execute("INSERT INTO advisor_market_snapshots(id,market_key,content_hash,listing_as_of,commodity_as_of,body) VALUES(%s,%s,%s,%s,%s,%s)",
                      (sid,header.market_key,sid,old,old,Jsonb(header.model_dump(mode='json'))))
            c.execute("INSERT INTO advisor_order_books(snapshot_id,item_key,body) VALUES(%s,'101',%s)",(sid,Jsonb(book().model_dump(mode='json'))))
        c.execute("INSERT INTO advisor_operations(id,request_id,market_key,status,body) VALUES(%s,%s,'fixture','reserved',%s)",
                  (str(uuid4()),str(uuid4()),Jsonb(dict(action=dict(snapshot_id=held)))))
    update_once()
    assert state['status']=='ready'
    with connect() as c:
        assert c.execute('SELECT count(*) AS n FROM advisor_order_books WHERE snapshot_id=%s',(expired,)).fetchone()['n']==0
        assert c.execute('SELECT count(*) AS n FROM advisor_order_books WHERE snapshot_id=%s',(held,)).fetchone()['n']==1
        assert c.execute('SELECT count(*) AS n FROM advisor_market_snapshots WHERE id=%s',(expired,)).fetchone()['n']==1
        assert c.execute('SELECT count(*) AS n FROM partial_exports').fetchone()['n']==0


def test_hybrid_status_does_not_invent_native_imports_or_reviewed_bindings(client):
    r=client.get('/advisor/hybrid-status')
    assert r.status_code==200,r.text
    assert r.json()['persisted_native_launch_states']==0 and r.json()['reviewed_binding_count']==0
    assert any('native_scan_timestamp=null' in n for n in r.json()['notes'])
