"""Deploy the SQL scripts in order: `python -m utilities.deploy [--drop]`.

Runs every .sql file under sql/00_setup, then the schema folders, procedures and seed data, in name order.
Scripts use sqlcmd-style $(VAR) placeholders and GO separators, so they also run unchanged in SSMS (SQLCMD
mode) on Windows (EDW's pattern).

--drop removes every object in the five erp_* schemas, then the schemas, and deploys again. It never drops
the database and never touches EDW's objects: an EDW rebuild drops the database itself (D4, ERP-DEC-07).
"""
from __future__ import annotations

import argparse
import logging
import re
from pathlib import Path

from utilities.config import REPO_ROOT, Settings, load_settings
from utilities.db import connect
from utilities.logging_setup import setup_logging

log = logging.getLogger("erp.deploy")

SQL_ROOT = REPO_ROOT / "sql"
FOLDERS = ["00_setup", "etl", "dq", "raw", "staging", "warehouse", "procedures", "seed"]
ERP_SCHEMAS = ("erp_raw", "erp_stg", "erp_dw", "erp_etl", "erp_dq")
_GO = re.compile(r"^\s*GO\s*;?\s*$", re.IGNORECASE | re.MULTILINE)
_VAR = re.compile(r"\$\((\w+)\)")


def render(sql: str, variables: dict[str, str]) -> str:
    def sub(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in variables:
            raise KeyError(f"Script uses $({name}) but no value is defined for it.")
        return variables[name].replace("'", "''")
    return _VAR.sub(sub, sql)


def batches(sql: str) -> list[str]:
    return [b.strip() for b in _GO.split(sql) if b.strip()]


def script_files() -> list[Path]:
    files: list[Path] = []
    for folder in FOLDERS:
        files.extend(sorted((SQL_ROOT / folder).glob("*.sql")))
    return files


DROP_ERP = """
DECLARE @sql nvarchar(max) = N'';
SELECT @sql += N'ALTER TABLE ' + QUOTENAME(s.name) + N'.' + QUOTENAME(t.name) + N' DROP CONSTRAINT ' + QUOTENAME(fk.name) + N';'
FROM sys.foreign_keys fk JOIN sys.tables t ON t.object_id = fk.parent_object_id JOIN sys.schemas s ON s.schema_id = t.schema_id
WHERE s.name IN ('erp_raw', 'erp_stg', 'erp_dw', 'erp_etl', 'erp_dq');
SELECT @sql += N'DROP ' + CASE o.type WHEN 'V' THEN N'VIEW ' WHEN 'P' THEN N'PROCEDURE ' ELSE N'FUNCTION ' END
             + QUOTENAME(s.name) + N'.' + QUOTENAME(o.name) + N';'
FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id
WHERE s.name IN ('erp_raw', 'erp_stg', 'erp_dw', 'erp_etl', 'erp_dq') AND o.type IN ('V', 'P', 'FN', 'IF', 'TF');
SELECT @sql += N'DROP TABLE ' + QUOTENAME(s.name) + N'.' + QUOTENAME(t.name) + N';'
FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id
WHERE s.name IN ('erp_raw', 'erp_stg', 'erp_dw', 'erp_etl', 'erp_dq');
SELECT @sql += N'DROP SCHEMA ' + QUOTENAME(name) + N';' FROM sys.schemas
WHERE name IN ('erp_raw', 'erp_stg', 'erp_dw', 'erp_etl', 'erp_dq');
EXEC sys.sp_executesql @sql;
"""


def drop_erp(settings: Settings) -> None:
    with connect(settings, role="sa", autocommit=True) as conn:
        log.warning("Dropping the erp_* schemas in %s (EDW's objects are left alone)", settings.db_name)
        conn.cursor().execute(DROP_ERP)


def deploy(settings: Settings, drop: bool = False) -> int:
    variables = {"EDW_DB_NAME": settings.db_name, "ERP_ETL_LOGIN_PASSWORD": settings.etl_password,
                 "ERP_REPORT_LOGIN_PASSWORD": settings.report_password}
    if drop:
        drop_erp(settings)
    with connect(settings, role="sa", database="master", autocommit=True) as conn:
        cur = conn.cursor()
        count = 0
        for path in script_files():
            log.info("Running %s", path.relative_to(REPO_ROOT))
            for batch in batches(render(path.read_text(encoding="utf-8"), variables)):
                cur.execute(batch)
                while cur.nextset():
                    pass
            count += 1
    log.info("Deployed %d scripts", count)
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy the erp_* schemas into EDW's database.")
    parser.add_argument("--drop", action="store_true", help="drop and recreate the erp_* schemas first")
    args = parser.parse_args()
    setup_logging()
    deploy(load_settings(), drop=args.drop)


if __name__ == "__main__":
    main()
