"""Start/status for the workspace's explicitly prepared standalone local instance.

No installation, migration, existing-server changes or game actions. Connection
details stay in the ignored .local directory and are never printed.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

import psycopg
from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / ".local" / "gold-advisor-lab"
API_PORT, UI_PORT = 8765, 5174
HIDDEN = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def reachable(port):
    with socket.socket() as s:
        s.settimeout(.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def api_ready():
    try:
        with urlopen(f"http://127.0.0.1:{API_PORT}/advisor/profile", timeout=2) as r:
            return "profile" in json.load(r)
    except Exception:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "status"])
    args = parser.parse_args()
    config_path = PRIVATE / "environment.json"
    if not config_path.is_file():
        raise ValueError("Instancia local aún sin preparar. Usar el procedimiento PostgreSQL estándar de README y docs/GOLD_ADVISOR.md.")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    dsn = config["ADVISOR_LOCAL_DATABASE_URL"]
    info = conninfo_to_dict(dsn)
    if info.get("host") != "127.0.0.1" or info.get("dbname") != "gold_advisor_local":
        raise ValueError("Se requiere la base local dedicada gold_advisor_local en loopback.")
    if args.action == "status":
        print(json.dumps(dict(api_ready=api_ready(), frontend=reachable(UI_PORT), url=f"http://127.0.0.1:{UI_PORT}")))
        return
    if reachable(API_PORT) or reachable(UI_PORT):
        if api_ready() and reachable(UI_PORT):
            print(f"Gold Advisor ya está activo: http://127.0.0.1:{UI_PORT}")
            return
        raise ValueError("Un puerto está ocupado o el arranque anterior está incompleto. Revisar logs privados; no se detienen otros procesos.")
    # This path is fixed under this checkout; the launcher never selects a system
    # service or an arbitrary cluster from the DSN.
    pg_ctl = PRIVATE / "pgsql" / "bin" / ("pg_ctl.exe" if os.name == "nt" else "pg_ctl")
    cluster = PRIVATE / "cluster"
    if not pg_ctl.is_file() or not (cluster / "PG_VERSION").is_file():
        raise ValueError("No se encontró el clúster local preparado.")
    if subprocess.run([str(pg_ctl), "-D", str(cluster), "status"], capture_output=True, creationflags=HIDDEN).returncode:
        subprocess.run([str(pg_ctl), "-D", str(cluster), "-l", str(PRIVATE / "postgres.log"),
                        "-o", f"-p {int(info['port'])} -h 127.0.0.1", "-w", "start"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN)
    with psycopg.connect(dsn) as c:
        if not c.execute("SELECT 1 FROM schema_migrations WHERE id='010_hybrid_source_bindings.sql'").fetchone():
            raise ValueError("Aplicar migraciones hasta 010 en la base dedicada; el lanzador no aplica migraciones automáticamente.")
    env = os.environ.copy()
    env.update(DATABASE_URL=dsn, FRONTEND_ORIGINS=f"http://localhost:{UI_PORT},http://127.0.0.1:{UI_PORT}",
               VITE_API_BASE_URL=f"http://127.0.0.1:{API_PORT}",BLIZZARD_PERIODIC_ENABLED="true")
    with (PRIVATE / "api.log").open("a", encoding="utf-8") as out:
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", str(ROOT / "backend"),
                                "--host", "127.0.0.1", "--port", str(API_PORT)], cwd=ROOT / "backend", env=env,
                               stdout=out, stderr=subprocess.STDOUT, creationflags=HIDDEN)
    with (PRIVATE / "frontend.log").open("a", encoding="utf-8") as out:
        frontend = subprocess.Popen(["node", str(ROOT / "frontend/node_modules/vite/bin/vite.js"), "--host", "127.0.0.1",
                                     "--port", str(UI_PORT), "--strictPort"], cwd=ROOT / "frontend", env=env,
                                    stdout=out, stderr=subprocess.STDOUT, creationflags=HIDDEN)
    (PRIVATE / "application.json").write_text(json.dumps(dict(api_pid=api.pid, frontend_pid=frontend.pid)), encoding="utf-8")
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if api.poll() is not None or frontend.poll() is not None:
            raise ValueError("Un proceso no pudo iniciarse; revisar api.log y frontend.log privados.")
        if api_ready() and reachable(UI_PORT):
            print(f"Gold Advisor disponible: http://127.0.0.1:{UI_PORT}")
            return
        time.sleep(.25)
    raise ValueError("Arranque pendiente; consultar Status y los logs privados.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Drivers may include DSNs/credentials in exception details.
        print(str(error) if isinstance(error, ValueError) else "No se pudo iniciar la instancia local. Revisar el entorno y los logs privados.", file=sys.stderr)
        raise SystemExit(1)
