"""357 fixtures only. Real archives never enter these tests or SQL."""
from dataclasses import replace
from datetime import datetime,timezone
from hashlib import sha256
import json,os
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4
import psycopg
from psycopg.rows import dict_row
import pytest
from fastapi.testclient import TestClient
from app.db.trial import TrialDatabase
from app.ingestion.local_lineage import VerifiedLocalContext,prepare_local_capture,local_export_identity
from app.ingestion.partial_service import PartialIngestionService
from app.ingestion.local_readers import LocalEvidenceReader
from app.local_capture.archive import capture_file
from app.local_capture.contracts import describe,Origin
from app.local_capture.decoder import CaptureAdapter
from app.local_capture.preflight import preflight_archive
from test_auctionator_cbor import encode,item

PREFIX=b'-- SIMULATED prices and availability; phase 7 fixture only\n'
MAX=2**63-1


def compact_literal(raw):
    return b'"'+b''.join(bytes([v]) if 32<=v<127 and v not in (34,92) else ('\\%03d'%v).encode() for v in raw)+b'"'


def fixture357(price=42000000000, *, count=2, days=1):
    chunks=[]
    for start in range(0,count,5000):
        data={str(100000+i).encode():item(l={str(2500+d).encode():min(5,price) if i==0 else 5 for d in range(days)},h={str(2500+d).encode():price if i==0 else 100 for d in range(days)},a={str(2500+d).encode():2 for d in range(days)},m=price if i==0 else 99) for i in range(start,min(count,start+5000))}
        if start==0:data|={b'version':2,b'suffixes':True}
        chunks.append(compact_literal(encode(data)))
    return PREFIX+b'AUCTIONATOR_PRICE_DATABASE={__dbversion=8,PvP={serialized=true,'+b','.join(b'['+str(i).encode()+b']='+chunk for i,chunk in enumerate(chunks,1))+b'}}'


def context357(raw, *, dataset='simulated', observer='phase7-fixture-observer'):
    return VerifiedLocalContext(contract='verified-local-capture-v1',serialized_codec='cbor-definite',
        provenance=dict(source_sha256=sha256(raw).hexdigest(),format_version='357',source_id=observer,region='fixture-eu',dataset=dataset,capture_phase=dataset,market_rulesets={'PvP':'PvP'},region_evidence_ref='fixture#region',market_evidence_ref='fixture#market',origin_evidence_ref='fixture#origin',capture_addon_version=dict(value='357',evidence_ref='fixture#version')),
        market_identities={'PvP':dict(economy=dict(value='phase7-economy-'+observer,evidence_ref='fixture#economy'),realm=None,faction=None,auction_house_scope='shared',scope_evidence_ref='fixture#scope')})


def prepared(raw=None, **options):
    raw=fixture357() if raw is None else raw
    decoded=CaptureAdapter().decode_bytes(raw,serialized_codec='cbor-definite')
    meta=describe(decoded,source_bytes=len(raw),captured_at=datetime(2026,12,1,tzinfo=timezone.utc),origin=Origin(),source_version=None,serialized_codec='cbor-definite')
    return prepare_local_capture(raw,meta,context357(raw,**options))


@pytest.mark.parametrize('price',[0,2**31,42000000000,2**53+1,MAX])
def test_357_exact_native_prices_and_legacy_stays_int32(price):
    from app.ingestion.partial_contracts import PartialObservation
    from app.ingestion.auctionator357 import Auctionator357Batch
    source=prepared(fixture357(price))
    assert isinstance(source.batch,Auctionator357Batch)
    assert max(f.value for f in source.native.facts if f.native_field=='m')==max(price,99)
    assert source.batch.scan_day_zero is None and source.native.provenance.format_version=='357'
    if price>2**31-1:
        with pytest.raises(ValueError):PartialObservation.model_validate(source.batch.observations[0].model_dump() | {'value':price})


@pytest.mark.parametrize('price',[-1,MAX+1,True])
def test_invalid_prices_never_reach_sql(price):
    with pytest.raises(ValueError):prepared(fixture357(price))


def test_synthetic_marker_cannot_be_relabelled_launch():
    with pytest.raises(ValueError,match='simulation'):prepared(dataset='launch')


def test_357_authentic_default_denies_before_connection():
    raw=fixture357().removeprefix(PREFIX)
    source=prepared(raw,dataset='launch')
    target=object.__new__(TrialDatabase);target.connection=MagicMock(side_effect=AssertionError('writer reached'))
    with pytest.raises(ValueError,match='specific_authentic_capture_authorization_required'):
        PartialIngestionService(trial_target=target).import_batch(source)
    target.connection.assert_not_called()


def test_357_missing_context_never_becomes_verified():
    raw=fixture357();context=context357(raw).model_dump();context['provenance']['region']='unknown'
    with pytest.raises(ValueError):VerifiedLocalContext.model_validate(context)
    context=context357(raw).model_dump();context['market_identities']={}
    with pytest.raises(ValueError):VerifiedLocalContext.model_validate(context)


@pytest.fixture
def phase7_lab():
    dsn=os.environ.get('PHASE7_DATABASE_URL');reference=os.environ.get('PHASE7_REFERENCE_URL')
    if not dsn or not reference:pytest.skip('Explicit phase 7 isolated laboratory required')
    from psycopg.conninfo import conninfo_to_dict
    name=conninfo_to_dict(dsn)['dbname']
    with TrialDatabase(dsn,reference,name) as target:yield dsn,reference,target


def test_357_sql_roundtrip_rollback_receipts_and_api(phase7_lab,monkeypatch,tmp_path):
    dsn,reference,target=phase7_lab
    raw=fixture357(MAX);source=prepared(raw,observer='phase7-'+uuid4().hex)
    service=PartialIngestionService(trial_target=target)
    a=service.import_batch(source);b=service.import_batch(source)
    assert a.status=='completed' and b.status=='duplicate' and a.export_id==b.export_id
    assert a.observations_changed==b.observations_changed==0
    with psycopg.connect(dsn,row_factory=dict_row) as c:
        assert c.execute('SELECT max(value) AS n FROM partial_export_facts WHERE export_id=%s',(a.export_id,)).fetchone()['n']==MAX
        market=c.execute('SELECT market_id FROM partial_export_facts WHERE export_id=%s LIMIT 1',(a.export_id,)).fetchone()['market_id']
        assert c.execute('SELECT count(*) AS n FROM partial_capture_receipts WHERE export_id=%s',(a.export_id,)).fetchone()['n']==2
        assert c.execute('SELECT count(*) AS n FROM partial_observations WHERE source_id=%s',(source.batch.source_id,)).fetchone()['n']==0
    reader=LocalEvidenceReader(lambda:psycopg.connect(dsn,row_factory=dict_row))
    assert len(reader.receipts(a.export_id))==2
    # Distinct states in exactly the same native bucket.
    changed=prepared(fixture357(MAX-1),observer=source.batch.source_id)
    persist=service._persist_export
    def failure(*args,**kwargs):
        persist(*args,**kwargs);raise psycopg.errors.CheckViolation('fixture rollback after COPY/seal')
    monkeypatch.setattr(service,'_persist_export',failure)
    with pytest.raises(psycopg.errors.CheckViolation):service.import_batch(changed)
    assert len(reader.states(market))>=1
    monkeypatch.setattr(service,'_persist_export',persist)
    recovered=service.import_batch(changed)
    assert recovered.export_id!=a.export_id
    assert {f['scan_day'] for f in reader.facts(recovered.export_id,market)}=={2500,None}
    from app.api import evidence
    from app.main import create_app
    monkeypatch.setattr(evidence,'connect',lambda:psycopg.connect(dsn,row_factory=dict_row))
    with TestClient(create_app()) as client:
        url=f'/evidence/v2/markets/{market}/states/{a.export_id}/items?dataset=simulated&limit=1'
        response=client.get(url);assert response.status_code==200,response.text
        page=response.json();assert page['has_more'] and page['item_count']==1 and page['total_items']==2
        assert any(row['native_m']==str(MAX) for row in page['items'])
        assert len({row['item_key'] for row in page['items']})==1
        assert client.get(url.replace('simulated','launch')).status_code==404
        assert client.get(url+'&search=not-found').json()['total_items']==0
    # CLI uses the actual archived fixture, not a real capture.
    path=tmp_path/'Auctionator.lua';path.write_bytes(raw)
    captured=capture_file(path,tmp_path/'archive',serialized_codec='cbor-definite')
    context=tmp_path/'context.json';context.write_text(context357(raw,observer=source.batch.source_id).model_dump_json())
    assert preflight_archive(tmp_path/'archive',captured.metadata.capture_id,context).batch.source_version=='357'
    with psycopg.connect(reference) as c:
        assert c.execute("SELECT count(*) FROM pg_tables WHERE schemaname='public'").fetchone()[0]==0


@pytest.mark.skipif(os.environ.get('PHASE7_LARGE_FIXTURE')!='1',reason='Opt-in bounded full-scale fixture')
def test_full_scale_357_fixture_parser_and_sql(phase7_lab,tmp_path):
    dsn,_,target=phase7_lab
    raw=fixture357(count=60000,days=3)
    assert len(raw)<=16*1024*1024
    source=prepared(raw,observer='phase7-large-'+uuid4().hex)
    assert source.local_capture.metadata.item_count==60000
    assert len(source.native.facts)==600000
    result=PartialIngestionService(trial_target=target).import_batch(source)
    reader=LocalEvidenceReader(lambda:psycopg.connect(dsn,row_factory=dict_row))
    with psycopg.connect(dsn) as c:
        market=c.execute('SELECT market_id FROM partial_export_facts WHERE export_id=%s LIMIT 1',(result.export_id,)).fetchone()[0]
    rows,total,count=reader.web_item_facts(result.export_id,market,'simulated',limit=25)
    assert total==60000 and count==25 and sum(r['native_fact_count'] for r in rows)==250
    assert len({r['item_key'] for r in rows})==25
    (tmp_path/'large-fixture-result.json').write_text(json.dumps(dict(bytes=len(raw),items=60000,facts=600000,export_id=result.export_id)))


def test_357_receipt_and_copy_rollback_together(phase7_lab,monkeypatch):
    dsn,_,target=phase7_lab
    source=prepared(fixture357(MAX-2),observer='phase7-rollback-'+uuid4().hex)
    service=PartialIngestionService(trial_target=target)
    original=psycopg.Connection.execute
    def failed_link(connection,query,params=None,**kwargs):
        if isinstance(query,str) and 'INSERT INTO partial_export_imports' in query:
            raise psycopg.errors.CheckViolation('fixture failure after 357 receipt')
        return original(connection,query,params,**kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection,'execute',failed_link)
        with pytest.raises(psycopg.errors.CheckViolation):service.import_batch(source)
    with psycopg.connect(dsn) as c:
        assert c.execute('SELECT count(*) FROM partial_exports WHERE source_id=%s',(source.batch.source_id,)).fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM partial_capture_receipts r JOIN partial_import_runs i ON i.id=r.import_id WHERE i.source_id=%s',(source.batch.source_id,)).fetchone()[0]==0
    a=service.import_batch(source);b=service.import_batch(source)
    assert a.status=='completed' and b.status=='duplicate'


def test_357_preserves_full_gear_and_pet_variants():
    records={b'version':2,b'suffixes':True}
    records.update({key:item() for key in (b'gr:123:15',b'gr:123:16',b'g:123:60',b'p:123')})
    raw=PREFIX+b'AUCTIONATOR_PRICE_DATABASE={__dbversion=8,PvP={serialized=true,[1]='+compact_literal(encode(records))+b'}}'
    source=prepared(raw)
    assert {f.item_key for f in source.native.facts}=={'gr:123:15','gr:123:16','g:123:60','p:123'}


def test_context_draft_stays_private_incomplete_and_offline(tmp_path,monkeypatch,capsys):
    from scripts import capture_context
    raw=fixture357();source=tmp_path/'Auctionator.lua';source.write_bytes(raw)
    captured=capture_file(source,tmp_path/'archive',serialized_codec='cbor-definite')
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path/'private'))
    monkeypatch.setattr(capture_context,'default_archive_directory',lambda:tmp_path/'private'/'local-capture')
    monkeypatch.setattr('psycopg.connect',MagicMock(side_effect=AssertionError('draft reached SQL')))
    assert capture_context.main(['draft','--archive',str(tmp_path/'archive'),'--capture-id',captured.metadata.capture_id,'--source-version','357'])==0
    result=json.loads(capsys.readouterr().out);draft=Path(result['context_file'])
    assert tmp_path in draft.parents and 'incomplete' in result['status']
    assert capture_context.main(['check','--context-file',str(draft)])==1
    assert 'provenance.region' in capsys.readouterr().out
