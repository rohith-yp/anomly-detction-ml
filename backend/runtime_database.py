from __future__ import annotations

import os
from pathlib import Path

from backend.runtime_profiles import resolve_runtime_mode as resolve_profile_mode

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNTIME_ROOT = REPO_ROOT / "runtime"
DEFAULT_SQLITE_PATH = RUNTIME_ROOT / "vigil.db"


def resolve_runtime_mode() -> str:
    return resolve_profile_mode(default="demo_local")


def default_sqlite_database_url() -> str:
    RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"


def normalize_database_url(url: str) -> str:
    clean = (url or "").strip()
    if clean.startswith("postgres://"):
        return "postgresql+psycopg://" + clean[len("postgres://") :]
    if clean.startswith("postgresql://") and "+psycopg" not in clean:
        return clean.replace("postgresql://", "postgresql+psycopg://", 1)
    return clean


def is_sqlite_url(url: str) -> bool:
    return normalize_database_url(url).startswith("sqlite")


def is_postgres_url(url: str) -> bool:
    normalized = normalize_database_url(url)
    return normalized.startswith("postgresql+psycopg://")


def allow_sqlite_for_customer_mode() -> bool:
    return (os.getenv("FAST_BOOT") or "").strip() == "1" or (os.getenv("UNIT_TEST") or "").strip() == "1"


def get_customer_database_error(mode: str, database_url: str) -> str | None:
    normalized = normalize_database_url(database_url)
    if mode != "customer_local" or allow_sqlite_for_customer_mode():
        return None
    if not normalized:
        return "customer_local requires DATABASE_URL to point to PostgreSQL. SQLite is reserved for demo_local and test-only boot paths."
    if not is_postgres_url(normalized):
        return "customer_local requires a PostgreSQL DATABASE_URL. SQLite is reserved for demo_local and test-only boot paths."
    return None
