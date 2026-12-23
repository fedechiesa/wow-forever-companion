"""Provision only the disposable PostgreSQL service of CI, never local defaults."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from scripts.migrate import run_migrations


def main():
    if os.environ.get("CI") != "true":
        raise SystemExit("Only the disposable CI service is supported")
    keys = ["DATABASE_URL", "TEST_DATABASE_URL", "TRIAL_INTEGRATION_DATABASE_URL", "PHASE7_DATABASE_URL"]
    urls = [os.environ[k] for k in keys]
    identities = [conninfo_to_dict(url) for url in urls]
    names = [x["dbname"] for x in identities]
    if len(set(names)) != 4 or not all(n.endswith("_test") for n in names):
        raise SystemExit("Four distinct test databases required")
    if len({(x.get("host"), x.get("port"), x.get("user")) for x in identities}) != 1:
        raise SystemExit("Only one explicitly configured CI service is supported")
    with psycopg.connect(urls[0], autocommit=True) as c:
        if c.execute("SELECT 1 FROM pg_tables WHERE schemaname='public'").fetchone():
            raise SystemExit("Reference must be empty")
        for name in names[1:]:
            c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    for url in urls[2:]:
        run_migrations(url)
    print("Disposable CI databases prepared")


if __name__ == "__main__":
    main()
