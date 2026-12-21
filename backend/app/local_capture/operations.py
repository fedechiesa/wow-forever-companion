"""Offline capture runner and public projections. Never connects to SQL.

The configured archive is one source in quarantine, not a verified economy or
launch dataset. Native prices can be inspected without relaxing import guards.
"""
from dataclasses import asdict
from datetime import datetime, timezone
import logging
from logging.handlers import RotatingFileHandler
from threading import Event, RLock, Thread
import json
import os
from pathlib import Path
import re
import time
from uuid import uuid4

from app.local_capture.archive import (
    CaptureError, _archive_lock, _checked_path, _destination, _mkdir,
    _read_stable, _verify_entry, default_archive_directory,
)
from app.local_capture.contracts import Contract, canonical_json
from app.local_capture.decoder import CaptureAdapter
from app.local_capture.watcher import AuctionatorWatcher
from pydantic import Field


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def default_config_path():
    return default_archive_directory().parent / "capture-config.json"


class CaptureConfig(Contract):
    version: int = Field(default=1, ge=1, le=1)
    source: str
    archive: str
    origin_id: str = "forever-local"
    serialized_codec: str | None = None
    market_mapping: dict[str, str] = Field(default_factory=dict)


def load_config(path=None):
    path = _checked_path(path or default_config_path())
    raw = _read_stable(path, single_link=True)
    if len(raw) > 65536:
        raise ValueError("config_too_large")
    config = CaptureConfig.model_validate_json(raw)
    # Reuse the watcher's source/options/boundary guards before any writes.
    AuctionatorWatcher(Path(config.source), Path(config.archive), origin_id=config.origin_id,
                       serialized_codec=config.serialized_codec, market_mapping=config.market_mapping, require_source_parent=False)
    return config


def atomic_json(path, value):
    path = _checked_path(path)
    temporary = _checked_path(path.parent / (".status-" + uuid4().hex + ".tmp"))
    with temporary.open("xb") as stream:
        stream.write(canonical_json(value))
        stream.flush()
        os.fsync(stream.fileno())
    # Windows readers may briefly deny delete sharing. A status request must
    # never kill the collector while it atomically replaces its heartbeat.
    for attempt in range(40):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(.025)


def inventory(root):
    directory = _destination(root) / "captures"
    entries = [_verify_entry(p) for p in directory.iterdir()] if directory.exists() else []
    return sorted(entries, key=lambda m: (m.captured_at, m.capture_id))


def summary(entries):
    return dict(capture_count=len(entries), economic_state_count=len({m.market_sha256 for m in entries}),
                # Counts are per capture, not a sum claiming distinct item IDs.
                latest_item_count=entries[-1].item_count if entries else 0,
                latest_native_fact_count=entries[-1].native_fact_count if entries else 0,
                last_capture_at=entries[-1].captured_at.isoformat() if entries else None,
                last_capture_id=entries[-1].capture_id if entries else None)


def run_capture(config, *, stop_event=None, settings=None):
    root = _destination(config.archive)
    _mkdir(root)
    runtime = _checked_path(root / "runtime")
    _mkdir(runtime)
    # Separate lifetime lock: capture_file takes its own short publication lock.
    with _archive_lock(runtime):
        previous_path = runtime / "status.json"
        previous = json.loads(_read_stable(previous_path)) if previous_path.exists() else {}
        state = dict(contract="capture-ops-v1", run_id=uuid4().hex, pid=os.getpid(),
                     started_at=utcnow(), heartbeat_at=utcnow(), status="starting",
                     last_event=None, last_error=None, last_event_at=None,
                     last_success_at=None,
                     last_change_observed_at=previous.get("last_change_observed_at"),
                     last_observed_sha256=previous.get("last_observed_sha256"),
                     last_source_mtime_ns=previous.get("last_source_mtime_ns"), **summary([]))
        state_lock = RLock()
        heartbeat_stop = Event()
        handler = RotatingFileHandler(_checked_path(runtime / "events.jsonl"),
                                      maxBytes=1024*1024, backupCount=3, encoding="ascii")
        logger = logging.Logger("capture-events")
        logger.addHandler(handler)
        def save():
            with state_lock:
                state["heartbeat_at"] = utcnow()
                atomic_json(runtime / "status.json", state)

        def heartbeat():
            while not heartbeat_stop.wait(2):
                try:
                    save()
                except Exception:
                    # Main loop will retry/report a failed status write.
                    return

        heartbeat_thread = Thread(target=heartbeat, name="capture-heartbeat", daemon=True)

        def event(e):
            with state_lock:
                state["last_event"], state["last_event_at"] = e.kind, utcnow()
                if e.kind == "waiting":
                    if (state["last_observed_sha256"], state["last_source_mtime_ns"]) != (e.source_sha256, e.source_mtime_ns):
                        state["last_change_observed_at"] = utcnow()
                    state["last_observed_sha256"] = e.source_sha256
                    state["last_source_mtime_ns"] = e.source_mtime_ns
                if e.kind in ("archived", "identical"):
                    state.update(summary(inventory(root)))
                    state["status"], state["last_error"] = "watching", None
                    state["last_success_at"] = utcnow()
                elif e.kind in ("validation_error", "archive_error", "unavailable", "missing"):
                    state["status"], state["last_error"] = "degraded", e.code or e.kind
                elif e.kind in ("watching", "waiting", "available"):
                    if not state["last_error"]:
                        state["status"] = "watching"
                logger.warning(canonical_json(dict(at=utcnow(), **asdict(e))).decode("ascii"))
                handler.flush()
                os.fsync(handler.stream.fileno())
                save()

        try:
            save()
            heartbeat_thread.start()
            state.update(summary(inventory(root)))
            watcher = AuctionatorWatcher(Path(config.source), root, settings=settings,
                                        origin_id=config.origin_id, serialized_codec=config.serialized_codec,
                                        market_mapping=config.market_mapping, on_event=event, require_source_parent=False)
            while stop_event is None or not stop_event.is_set():
                request = runtime / "stop.json"
                if request.exists():
                    if json.loads(_read_stable(request)).get("run_id") == state["run_id"]:
                        break
                watcher.step()
                save()
                if stop_event is None:
                    time.sleep(watcher.settings.poll_interval)
                else:
                    stop_event.wait(watcher.settings.poll_interval)
        except KeyboardInterrupt:
            pass
        except Exception:
            state["status"], state["last_error"] = "failed", "runner_failed"
            save()
            raise
        finally:
            heartbeat_stop.set()
            if heartbeat_thread.ident is not None:
                heartbeat_thread.join(timeout=5)
            try:
                if state["status"] != "failed":
                    state["status"] = "stopped"
                save()
            finally:
                handler.close()


def _runtime_state(path):
    # Atomic replacement can race between lstat and open. Retry only this
    # mutable heartbeat; immutable evidence and SavedVariables guards stay strict.
    for attempt in range(4):
        try:
            return json.loads(_read_stable(path))
        except (CaptureError,OSError) as error:
            if attempt==3 or (isinstance(error,CaptureError) and error.code!='source_changed'):
                raise
            time.sleep(.01)


def public_status(root, *, now=None):
    runtime = _destination(root) / "runtime"
    path = runtime / "status.json"
    if not path.exists():
        return dict(health="not_started", heartbeat_at=None, last_success_at=None,
                    last_error=None, **summary(inventory(root)))
    state = _runtime_state(path)
    age = ((now or datetime.now(timezone.utc)) - datetime.fromisoformat(state["heartbeat_at"])).total_seconds()
    health = state["status"] if 0 <= age <= 15 or state["status"] in ("stopped", "failed") else "stale"
    # Explicit allowlist excludes PID, source/account paths and runtime tokens.
    return dict(health=health, **{key: state.get(key) for key in (
        "heartbeat_at", "last_success_at", "last_error", "capture_count", "economic_state_count",
        "latest_item_count", "latest_native_fact_count", "last_capture_at", "last_capture_id",
        "last_change_observed_at")})


def private_status(config):
    """Local CLI only; public HTTP projection never exposes source paths."""
    root = _destination(config.archive)
    runtime = root / "runtime"
    running = False
    if (runtime / ".capture.lock").exists():
        try:
            with _archive_lock(runtime):
                pass
        except CaptureError as error:
            if error.code != "archive_busy":
                raise
            running = True
    return dict(public_status(root), running=running, source=config.source,
                archive=config.archive)


def public_captures(root):
    return [dict(capture_id=m.capture_id, acquired_at=m.captured_at.isoformat(),
                 item_count=m.item_count, native_fact_count=m.native_fact_count,
                 market_sha256=m.market_sha256, simulated=m.simulated_marker)
            for m in reversed(inventory(root))]


def local_items(root, capture_id, *, search="", offset=0, limit=50):
    if not re.fullmatch(r"[0-9a-f]{64}", capture_id):
        raise ValueError("invalid_capture_id")
    entry = _checked_path(_destination(root) / "captures" / capture_id)
    metadata = _verify_entry(entry)
    mapping = {m.market_key: m.ruleset for m in metadata.markets if m.market_key not in ("PvE", "PvP", "HC", "RP")}
    decoded = CaptureAdapter().decode_bytes(_read_stable(entry / "Auctionator.lua"),
        serialized_codec=metadata.selected_serialized_codec, market_mapping=mapping)
    grouped = {}
    for fact in decoded.native.facts:
        # Key suffixes can contain arbitrary private strings. Public local view
        # supports only numeric native keys until identity has been reviewed.
        if not re.fullmatch(r"(?:[0-9]+|g:[0-9]+:[0-9]+)", fact.item_key):
            continue
        if search and search not in fact.external_item_id:
            continue
        identity = (fact.market_key, fact.item_key)
        # Never expose arbitrary market labels; the verified SQL view handles those.
        if fact.market_key not in ("PvP", "PvE", "HC", "RP"):
            continue
        row = grouped.setdefault(identity, dict(item_key=fact.item_key, external_item_id=fact.external_item_id,
            native_label=fact.market_key, last_minimum=None, observations=[]))
        if fact.native_field == "m":
            row["last_minimum"] = str(fact.value)
        else:
            row["observations"].append(dict(bucket=fact.scan_day, field=fact.native_field, value=str(fact.value)))
    rows = sorted(grouped.values(), key=lambda r: (r["native_label"], r["item_key"]))
    for row in rows:
        row["observations"].sort(key=lambda o: (o["bucket"], ("l", "h", "a").index(o["field"])))
    oversized = sum(f.value > 2**31-1 for f in decoded.native.facts if f.native_field in ("l", "h", "m"))
    return dict(capture_id=capture_id, classification="unverified_local", simulated=metadata.simulated_marker,
                import_performed=False, import_blockers=["verified_context_required", "phase_separation_required"]
                + (["price_exceeds_persistence_int32"] if oversized else []),
                oversized_price_facts=oversized, total=len(rows), offset=offset, limit=limit,
                has_more=offset+limit < len(rows), items=rows[offset:offset+limit])


def compare_local_items(root, capture_id, baseline_id, *, search="", offset=0):
    """Explicit file comparison, never a verified market trend or scan interval."""
    page = local_items(root, capture_id, search=search, offset=offset)
    if baseline_id is None:
        return page
    baseline = local_items(root, baseline_id, search=search, limit=200000)
    directory = _destination(root) / "captures"
    current_meta = _verify_entry(directory / capture_id)
    baseline_meta = _verify_entry(directory / baseline_id)
    if (not current_meta.origin.origin_id or current_meta.origin != baseline_meta.origin
            or current_meta.simulated_marker != baseline_meta.simulated_marker):
        raise ValueError("comparison_context_mismatch")
    old = {(row["native_label"], row["item_key"]): row for row in baseline["items"]}
    for row in page["items"]:
        previous = old.get((row["native_label"], row["item_key"]), {}).get("last_minimum")
        row["previous_minimum"] = previous
        row["change_copper"] = (str(int(row["last_minimum"])-int(previous))
                                if row["last_minimum"] is not None and previous is not None else None)
    page.update(baseline_id=baseline_id, equivalent_state=current_meta.market_sha256 == baseline_meta.market_sha256)
    return page
