"""Settings for every component, read from the environment (and .env if present).

Nothing here has a default password: a missing secret is an error, never a silent fallback.
The database is EDW's (D4); this project only adds the five erp_* schemas to it.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ConfigError(RuntimeError):
    """A required setting is missing or malformed."""


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_port: int
    db_name: str
    sa_password: str
    etl_password: str
    report_password: str
    api_url: str
    api_user: str
    api_password: str
    edw_repo_dir: Path
    edw_landing_dir: Path


def _required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise ConfigError(f"{name} is not set. Copy .env.example to .env and fill it in.")
    return value


def _path(name: str, default: str) -> Path:
    p = Path(os.environ.get(name, default)).expanduser()
    return p if p.is_absolute() else (REPO_ROOT / p).resolve()


def load_settings(env_file: Path | None = None) -> Settings:
    """Load settings; values already in the environment win over .env."""
    load_dotenv(env_file or REPO_ROOT / ".env", override=False)
    db_name = os.environ.get("EDW_DB_NAME", "EduDW")
    if not _IDENTIFIER.match(db_name):
        raise ConfigError(f"EDW_DB_NAME must be a plain identifier, got {db_name!r}.")
    return Settings(
        db_host=os.environ.get("EDW_DB_HOST", "localhost"),
        db_port=int(os.environ.get("EDW_DB_PORT", "1433")),
        db_name=db_name,
        sa_password=_required("MSSQL_SA_PASSWORD"),
        etl_password=_required("ERP_ETL_LOGIN_PASSWORD"),
        report_password=_required("ERP_REPORT_LOGIN_PASSWORD"),
        api_url=os.environ.get("ERP_API_URL", "http://localhost:8100"),
        api_user=_required("ERP_API_USER"),
        api_password=_required("ERP_API_PASSWORD"),
        edw_repo_dir=_path("EDW_REPO_DIR", "../enterprise-education-data-warehouse"),
        edw_landing_dir=_path("EDW_LANDING_DIR", "../enterprise-education-data-warehouse/datasets/landing"),
    )


def landing_dir_only() -> Path:
    """The EDW landing folder, for the generator, which needs no database or secrets."""
    load_dotenv(REPO_ROOT / ".env", override=False)
    return _path("EDW_LANDING_DIR", "../enterprise-education-data-warehouse/datasets/landing")
