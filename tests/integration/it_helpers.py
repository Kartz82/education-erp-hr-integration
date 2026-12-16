"""Integration helpers: an EDW underneath every scenario, fresh databases, an API per as_of, batches.

The first scenario of a session builds `EduDW_IT_ERP_Base`: EDW's own `orchestration.rebuild` (run from
EDW_REPO_DIR in a subprocess, so the two projects' packages never mix) loads a full EDW year. It's backed up
once; every scenario restores that backup as `EduDW_IT_ERP_<name>` and deploys the erp_* schemas into it.
"""
from __future__ import annotations

import os
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from pathlib import Path

from mock_api.serve import ApiServer
from orchestration.run import Runner
from utilities.config import load_settings
from utilities.db import connect
from utilities.deploy import deploy
from utilities.edw_pin import check_database, check_repo

YEAR_END = date(2026, 6, 30)
SQL_DIR = Path(__file__).resolve().parents[1] / "sql"
BASE = "EduDW_IT_ERP_Base"
BAK = "/var/opt/mssql/data/EduDW_IT_ERP_Base.bak"
_base_ready = False


def settings_for(db: str):
    return replace(load_settings(), db_name=db)


def _sa(sql: str, *params, db: str = "master") -> list:
    with connect(load_settings(), role="sa", database=db, autocommit=True) as c:
        cur = c.cursor()
        cur.execute(sql, *params)
        rows = cur.fetchall() if cur.description else []
        while cur.nextset():
            pass
        return rows


def ensure_base() -> None:
    """Build and back up an EDW-loaded database once per session (reused if it already exists)."""
    global _base_ready
    if _base_ready:
        return
    s = load_settings()
    check_repo(s)
    exists = _sa("SELECT DB_ID(?)", BASE)[0][0] is not None
    if exists:
        try:
            check_database(s, BASE)
        except Exception:
            exists = False
    if not exists:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ERP_", "EDW_"))}
        env.update(EDW_DB_NAME=BASE, PYTHONPATH="python")
        subprocess.run([sys.executable, "-m", "orchestration.rebuild", "--as-of", "2026-06-01"],
                       cwd=s.edw_repo_dir, env=env, check=True, capture_output=True)
        check_database(s, BASE)
    _sa(f"BACKUP DATABASE [{BASE}] TO DISK = N'{BAK}' WITH INIT, COPY_ONLY, COMPRESSION;")
    _base_ready = True


def fresh_db(name: str):
    """EduDW_IT_ERP_<name>: a restored copy of the EDW base with the erp_* schemas deployed."""
    ensure_base()
    db = f"EduDW_IT_ERP_{name}"
    files = _sa(f"RESTORE FILELISTONLY FROM DISK = N'{BAK}';")
    moves = ", ".join(f"MOVE N'{f.LogicalName}' TO N'/var/opt/mssql/data/{db}_{i}.{'mdf' if f.Type == 'D' else 'ldf'}'"
                      for i, f in enumerate(files))
    _sa(f"IF DB_ID(N'{db}') IS NOT NULL BEGIN ALTER DATABASE [{db}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
        f"DROP DATABASE [{db}]; END;")
    _sa(f"RESTORE DATABASE [{db}] FROM DISK = N'{BAK}' WITH {moves}, REPLACE;")
    settings = settings_for(db)
    deploy(settings)
    return settings


@contextmanager
def runner_as_of(settings, store: Path, as_of, **switches):
    with ApiServer(store, as_of, settings.api_user, settings.api_password, **switches) as url:
        yield Runner(settings, api_url=url)


def run_batch(settings, store: Path, kind: str, as_of: date, **switches) -> int:
    with runner_as_of(settings, store, as_of, **switches) as r:
        return getattr(r, kind)(as_of)


def query(settings, sql: str, *params, role: str = "etl") -> list:
    with connect(settings, role=role, autocommit=True) as c:
        cur = c.cursor()
        cur.execute(sql, *params)
        return cur.fetchall()


def sql_check(settings, script: str) -> list:
    """Run a tests/sql assertion script; it returns rows only when the check fails."""
    with connect(settings) as c:
        return c.cursor().execute((SQL_DIR / script).read_text()).fetchall()
