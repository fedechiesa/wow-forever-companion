"""Synthetic headless runner, persistent status and quarantine API; no SQL."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import signal
import time

from fastapi.testclient import TestClient
import pytest

from app.local_capture.archive import CaptureError, _archive_lock, capture_file
from app.local_capture.operations import (
    CaptureConfig, atomic_json, inventory, load_config, local_items,
    public_status, private_status, run_capture, compare_local_items,
)
from app.local_capture.watcher import WatchSettings
from app.main import create_app
from test_local_capture import lua


@pytest.fixture
def config(tmp_path):
    source = tmp_path / 'source' / 'Auctionator.lua'
    source.parent.mkdir()
    source.write_bytes(lua())
    return CaptureConfig(source=str(source), archive=str(tmp_path / 'archive'))


def test_lifetime_lock_excludes_second_runner(config):
    root = Path(config.archive)
    runtime = root / 'runtime'
    runtime.mkdir(parents=True)
    with _archive_lock(runtime):
        with pytest.raises(CaptureError, match='archive_busy'):
            run_capture(config)


def test_health_stale_stopped_and_public_allowlist(config):
    root = Path(config.archive)
    assert public_status(root)['health'] == 'not_started'
    runtime = root / 'runtime'
    runtime.mkdir(parents=True)
    now = datetime.now(timezone.utc)
    atomic_json(runtime / 'status.json', dict(status='watching', heartbeat_at=now.isoformat(),
        pid=123, run_id='SECRET', source='PRIVATE', last_error=None))
    assert public_status(root, now=now)['health'] == 'watching'
    stale = public_status(root, now=now+timedelta(seconds=16))
    assert stale['health'] == 'stale'
    assert all(value not in json.dumps(stale) for value in ('SECRET', 'PRIVATE', 'pid', 'run_id'))
    atomic_json(runtime / 'status.json', dict(status='stopped', heartbeat_at=now.isoformat()))
    assert public_status(root, now=now+timedelta(days=1))['health'] == 'stopped'


def test_native_prices_keep_large_integers_zero_and_unknown_time(config):
    source = Path(config.source)
    source.write_bytes(lua(high=2**63-1, minimum=0, available=0))
    capture = capture_file(source, Path(config.archive))
    result = local_items(config.archive, capture.metadata.capture_id)
    assert result['import_performed'] is False
    assert 'price_exceeds_persistence_int32' in result['import_blockers']
    assert result['items'][0]['last_minimum'] == '0'
    assert {o['value'] for o in result['items'][0]['observations']} == {'0', str(2**63-1)}
    assert {o['bucket'] for o in result['items'][0]['observations']} == {2485}
    assert local_items(config.archive, capture.metadata.capture_id, search='999')['items'] == []
    with pytest.raises(ValueError):
        local_items(config.archive, '../outside')


def test_explicit_file_comparison_preserves_exact_signed_changes_and_origin(config):
    source = Path(config.source)
    old = capture_file(source, Path(config.archive), origin_id='station').metadata
    source.write_bytes(lua(minimum=0))
    new = capture_file(source, Path(config.archive), origin_id='station').metadata
    page = compare_local_items(config.archive, new.capture_id, old.capture_id)
    assert page['items'][0]['change_copper'] == '-100'
    assert page['items'][0]['previous_minimum'] == '100'
    assert page['equivalent_state'] is False
    same = compare_local_items(config.archive, new.capture_id, new.capture_id)
    assert same['equivalent_state'] and same['items'][0]['change_copper'] == '0'
    source.write_bytes(lua(minimum=200))
    other = capture_file(source, Path(config.archive), origin_id='another-station').metadata
    with pytest.raises(ValueError, match='comparison_context_mismatch'):
        compare_local_items(config.archive, other.capture_id, old.capture_id)


def test_local_public_view_rejects_private_shapes(config):
    source = Path(config.source)
    source.write_bytes(lua(key='g:123:60'))
    m = capture_file(source, Path(config.archive)).metadata
    assert local_items(config.archive, m.capture_id)['items'][0]['item_key'] == 'g:123:60'


def test_api_read_only_integrity_and_invalid_selectors(config, tmp_path, monkeypatch):
    path = tmp_path / 'config.json'
    atomic_json(path, config.model_dump())
    monkeypatch.setenv('AUCTIONATOR_CAPTURE_CONFIG', str(path))
    m = capture_file(Path(config.source), Path(config.archive), origin_id=config.origin_id).metadata
    with TestClient(create_app()) as client:
        assert client.get('/capture/status').json()['capture_count'] == 1
        captures = client.get('/capture/captures').json()
        assert captures['items'][0]['capture_id'] == m.capture_id
        assert client.get('/capture/items', params={'capture_id':m.capture_id}).json()['total'] == 1
        compared = client.get('/capture/items', params={'capture_id':m.capture_id,'baseline_id':m.capture_id}).json()
        assert compared['equivalent_state'] and compared['items'][0]['change_copper'] == '0'
        for params in ({'capture_id':'../outside'}, {'capture_id':m.capture_id,'search':'private'},
                       {'capture_id':m.capture_id,'offset':-1}):
            assert client.get('/capture/items', params=params).status_code == 422
        assert client.post('/capture/status').status_code == 405
        original = Path(config.archive)/'captures'/m.capture_id/'Auctionator.lua'
        original.chmod(0o600)
        original.write_bytes(b'PRIVATE CORRUPTION')
        response = client.get('/capture/items', params={'capture_id':m.capture_id})
        assert response.status_code == 503 and 'PRIVATE' not in response.text


def test_standalone_dashboard_has_no_database_or_import_routes():
    from app.capture_main import app
    with TestClient(app) as client:
        assert client.get('/health').json()['sql_enabled'] is False
        assert client.post('/imports/snapshots', json={}).status_code == 404
        assert client.get('/evidence/v2/markets?dataset=launch').status_code == 404


def wait_for(predicate):
    deadline = time.monotonic()+12
    while time.monotonic()<deadline:
        try:
            if predicate():
                return
        except (FileNotFoundError, json.JSONDecodeError):
            pass
        time.sleep(.1)
    raise AssertionError('runner did not reach expected state')


def test_real_process_restart_recovery_dedup_and_source_untouched(config, tmp_path):
    """Starts actual CLI twice, crashes first, resumes persistent archive/lock."""
    config_file = tmp_path / 'config.json'
    atomic_json(config_file, config.model_dump())
    assert load_config(config_file) == config
    source = Path(config.source)
    before = source.stat()
    runner = Path(__file__).resolve().parents[1]/'scripts/run_capture.py'
    command = [sys.executable, '-B', str(runner), 'run', '--config', str(config_file)]
    processes = []
    try:
        first = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        processes.append(first)
        wait_for(lambda: public_status(config.archive)['capture_count'] == 1)
        metadata = inventory(config.archive)[0]
        state_file = Path(config.archive)/'runtime/status.json'
        first_state = json.loads(state_file.read_bytes())
        duplicate = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        assert duplicate.returncode == 0
        assert json.loads(state_file.read_bytes())['run_id'] == first_state['run_id']
        assert private_status(config)['running'] is True
        observed = public_status(config.archive)['last_change_observed_at']
        assert observed is not None
        # Windows venv launchers may have a different PID from the worker.
        os.kill(first_state['pid'], signal.SIGTERM)
        first.wait(timeout=5)
        second = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        processes.append(second)
        wait_for(lambda: public_status(config.archive)['last_success_at'] is not None
                 and json.loads(state_file.read_bytes())['run_id'] != first_state['run_id'])
        assert inventory(config.archive) == [metadata]
        assert public_status(config.archive)['last_change_observed_at'] == observed
        assert source.read_bytes() == lua() and source.stat().st_mtime_ns == before.st_mtime_ns
        source.write_bytes(lua(high=200))
        wait_for(lambda: public_status(config.archive)['capture_count'] == 2)
        subprocess.run([sys.executable, str(runner), 'stop', '--config', str(config_file)], check=True, timeout=5)
        second.wait(timeout=6)
        assert public_status(config.archive)['health'] == 'stopped'
        assert len(inventory(config.archive)) == 2
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)


def test_missing_source_parent_does_not_block_diagnostics_or_recovery(config, tmp_path):
    source=Path(config.source)
    source.unlink();source.parent.rmdir()
    path=tmp_path/'config.json';atomic_json(path,config.model_dump())
    assert load_config(path)==config
    assert private_status(config)['running'] is False
    assert private_status(config)['source']==str(source)


def test_heartbeat_advances_during_slow_capture_and_logs_rotate(config, monkeypatch):
    from threading import Event, Thread
    import app.local_capture.operations as module
    from app.local_capture.watcher import WatchEvent
    real_handler=module.RotatingFileHandler
    monkeypatch.setattr(module,'RotatingFileHandler',lambda path,**kw:real_handler(path,maxBytes=400,backupCount=3,encoding='ascii'))
    entered=Event();release=Event();stop=Event()
    class SlowWatcher:
        settings=WatchSettings(poll_interval=.25)
        def __init__(self,*args,on_event,**kwargs):self.event=on_event
        def step(self):
            for i in range(30):self.event(WatchEvent(kind='waiting',source_sha256=str(i),source_mtime_ns=i))
            entered.set();release.wait(8);stop.set()
    monkeypatch.setattr(module,'AuctionatorWatcher',SlowWatcher)
    thread=Thread(target=lambda:run_capture(config,stop_event=stop));thread.start()
    try:
        assert entered.wait(5)
        first=public_status(config.archive)['heartbeat_at']
        time.sleep(2.5)
        assert public_status(config.archive)['heartbeat_at']>first
        runtime=Path(config.archive)/'runtime'
        logs=list(runtime.glob('events.jsonl*'))
        assert len(logs)<=4 and all(p.stat().st_size<700 for p in logs)
        assert 'PRIVATE' not in ''.join(p.read_text() for p in logs)
    finally:
        release.set();thread.join(timeout=10)
    assert not thread.is_alive()
    assert private_status(config)['running'] is False


def test_status_retries_atomic_heartbeat_replacement(config,monkeypatch):
    import app.local_capture.operations as module
    runtime=Path(config.archive)/'runtime';runtime.mkdir(parents=True)
    atomic_json(runtime/'status.json',dict(status='watching',heartbeat_at=datetime.now(timezone.utc).isoformat()))
    real=module._read_stable;calls=[]
    def raced(path,*args,**kwargs):
        calls.append(path)
        if len(calls)==1:raise CaptureError('source_changed')
        return real(path,*args,**kwargs)
    monkeypatch.setattr(module,'_read_stable',raced)
    assert public_status(config.archive)['health']=='watching'
    assert len(calls)==2
