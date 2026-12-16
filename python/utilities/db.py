"""SQL Server connections through Microsoft ODBC Driver 18 (EDW's pattern, EDW DEC-31: no pooling)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Literal

import pyodbc

from utilities.config import Settings

pyodbc.pooling = False

Role = Literal["etl", "report", "sa"]
DRIVER = "ODBC Driver 18 for SQL Server"
LOGINS = {"etl": "erp_etl", "report": "erp_report", "sa": "sa"}


def connection_string(settings: Settings, role: Role = "etl", database: str | None = None) -> str:
    """'sa' is for setup only; the pipeline uses 'etl' and reporting uses 'report' (ERP-DEC-10)."""
    password = {"etl": settings.etl_password, "report": settings.report_password, "sa": settings.sa_password}[role]
    db = database if database is not None else settings.db_name
    # TrustServerCertificate: the local container uses a self-signed certificate; encryption stays on.
    return (
        f"DRIVER={{{DRIVER}}};SERVER={settings.db_host},{settings.db_port};DATABASE={db};"
        f"UID={LOGINS[role]};PWD={{{password.replace('}', '}}')}}};Encrypt=yes;TrustServerCertificate=yes;"
    )


@contextmanager
def connect(settings: Settings, role: Role = "etl", database: str | None = None,
            autocommit: bool = False) -> Iterator[pyodbc.Connection]:
    conn = pyodbc.connect(connection_string(settings, role, database), autocommit=autocommit, timeout=15)
    try:
        yield conn
    finally:
        conn.close()


def call(cur: pyodbc.Cursor, sql: str, *params):
    """Run a statement and drain every result set. Returns the first row of the first result set, if any."""
    cur.execute(sql, *params)
    first = None
    while True:
        if cur.description and first is None:
            first = cur.fetchone()
            cur.fetchall()
        if not cur.nextset():
            return first
