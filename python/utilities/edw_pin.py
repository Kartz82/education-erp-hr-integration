"""The EDW pin (ERP-DEC-11): `python -m utilities.edw_pin [--up]`.

Fails unless EDW_REPO_DIR holds the EDW this project was built against (its sql/schema_freeze.json has the
pinned SHA-256) and the database's latest EDW batch succeeded. --up first starts EDW's SQL Server container
with EDW's own `docker compose`.
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys

from utilities.config import Settings, load_settings
from utilities.db import connect

PINNED_FREEZE_SHA256 = "1e0dd876d9079d901d58b08dd5fca1f9dda767b33e4c831acddeafc8887b9b21"
PINNED_EDW_COMMIT = "bb5bcf0"


class EdwPinError(RuntimeError):
    pass


def check_repo(settings: Settings) -> str:
    freeze = settings.edw_repo_dir / "sql" / "schema_freeze.json"
    if not freeze.exists():
        raise EdwPinError(f"{freeze} not found. Set EDW_REPO_DIR to your EDW checkout.")
    digest = hashlib.sha256(freeze.read_bytes()).hexdigest()
    if digest != PINNED_FREEZE_SHA256:
        raise EdwPinError(f"EDW's schema freeze changed (SHA-256 {digest[:12]}…, pinned {PINNED_FREEZE_SHA256[:12]}…, "
                          f"EDW commit {PINNED_EDW_COMMIT}). Review the EDW amendment before building on it.")
    return digest


def check_database(settings: Settings, database: str | None = None) -> int:
    with connect(settings, role="sa", database=database, autocommit=True) as c:
        row = c.cursor().execute("SELECT TOP (1) BatchID, Status, AsOfDate FROM etl.BatchRun ORDER BY BatchID DESC;").fetchone()
    if row is None or row.Status != "Succeeded":
        raise EdwPinError(f"{database or settings.db_name}: EDW's latest batch is "
                          f"{'missing' if row is None else row.Status}. Load EDW first (EDW: make rebuild).")
    return row.BatchID


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the EDW this project depends on.")
    parser.add_argument("--up", action="store_true", help="start EDW's SQL Server container first")
    args = parser.parse_args()
    settings = load_settings()
    try:
        check_repo(settings)
        if args.up:
            subprocess.run(["docker", "compose", "up", "-d", "--wait", "sqlserver"], cwd=settings.edw_repo_dir, check=True)
        batch = check_database(settings)
    except (EdwPinError, subprocess.CalledProcessError) as exc:
        print(f"EDW check failed: {exc}", file=sys.stderr)
        return 1
    print(f"EDW pinned (freeze {PINNED_FREEZE_SHA256[:12]}…, commit {PINNED_EDW_COMMIT}); "
          f"{settings.db_name} has succeeded EDW batch {batch}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
