"""Headless local capture; writes only the configured private archive."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.local_capture.operations import atomic_json, load_config, private_status, run_capture
from app.local_capture.archive import CaptureError, _destination, _read_stable


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "status", "stop"))
    parser.add_argument("--config", type=Path)
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        if args.action == "run":
            run_capture(config)
        elif args.action == "status":
            print(json.dumps(private_status(config), ensure_ascii=True))
        else:
            runtime = _destination(config.archive) / "runtime"
            if private_status(config)["running"]:
                state = json.loads(_read_stable(runtime / "status.json"))
                atomic_json(runtime / "stop.json", dict(run_id=state["run_id"]))
        return 0
    except CaptureError as error:
        # Another lifetime lock owner already watches this archive. Successful
        # no-op prevents Task Scheduler restart storms after simultaneous start.
        if args.action == "run" and error.code == "archive_busy":
            return 0
        if sys.stderr is not None:
            print(error.code, file=sys.stderr)
        return 1
    except Exception:
        # pythonw has no console. Live health still turns stale on startup failure.
        if sys.stderr is not None:
            print("capture_runner_failed: revisar configuración/archivo privado; no se modificó WoW", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
