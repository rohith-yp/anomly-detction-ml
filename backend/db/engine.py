"""Database engine/session configuration."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Optional

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.runtime_database import (
    default_sqlite_database_url,
    get_customer_database_error,
    normalize_database_url,
    resolve_runtime_mode,
)


def _normalize_url(url: str) -> str:
    return normalize_database_url(url)


def _get_bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except (TypeError, ValueError):
        return default


def _get_url() -> str:
    raw_url = os.getenv("DATABASE_URL", "")
    mode = resolve_runtime_mode()
    policy_error = get_customer_database_error(mode, raw_url)
    if policy_error:
        raise RuntimeError(policy_error)

    url = _normalize_url(raw_url)
    if url:
        return url
    # Demo/dev fallback for local smoke/testing when DATABASE_URL is absent.
    return default_sqlite_database_url()


def _is_sqlite(db_url: str) -> bool:
    return db_url.startswith("sqlite")


def _sqlite_connect_args() -> dict:
    # timeout avoids "database is locked" bursts during local concurrent writes.
    return {"check_same_thread": False, "timeout": 30}


def _engine_kwargs(db_url: str) -> dict:
    kwargs = {
        "echo": _get_bool_env("DB_ECHO", False),
        "future": True,
    }

    if _is_sqlite(db_url):
        kwargs["connect_args"] = _sqlite_connect_args()
        if db_url.endswith(":memory:") or db_url.endswith("://"):
            # Shared in-memory DB for tests/process-local sessions.
            kwargs["poolclass"] = StaticPool
    else:
        kwargs.update(
            {
                "pool_pre_ping": True,
                "pool_size": _get_int_env("DB_POOL_SIZE", 10),
                "max_overflow": _get_int_env("DB_MAX_OVERFLOW", 20),
                "pool_timeout": _get_int_env("DB_POOL_TIMEOUT", 30),
                "pool_recycle": _get_int_env("DB_POOL_RECYCLE", 1800),
            }
        )
        statement_timeout_ms = _get_int_env("DB_STATEMENT_TIMEOUT_MS", 30000)
        if statement_timeout_ms > 0:
            kwargs["connect_args"] = {
                "options": f"-c statement_timeout={statement_timeout_ms}",
            }

    return kwargs


_ENGINE_CACHE: dict[str, Engine] = {}


def _engine_for_url(db_url: str) -> Engine:
    cached = _ENGINE_CACHE.get(db_url)
    if cached is not None:
        return cached

    engine = create_engine(db_url, **_engine_kwargs(db_url))

    if _is_sqlite(db_url):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):  # type: ignore[unused-argument]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

    _ENGINE_CACHE[db_url] = engine
    return engine


def get_engine(url: Optional[str] = None) -> Engine:
    db_url = _normalize_url(url or _get_url())
    return _engine_for_url(db_url)


@lru_cache(maxsize=8)
def _sessionmaker_for_url(db_url: str):
    engine = get_engine(url=db_url)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, future=True)


def get_sessionmaker(url: Optional[str] = None):
    db_url = _normalize_url(url or _get_url())
    return _sessionmaker_for_url(db_url)


def get_session(url: Optional[str] = None):
    return get_sessionmaker(url=url)


def dispose_engine_cache() -> None:
    """Dispose every cached SQLAlchemy engine and clear the cache.

    Used in test teardown on Windows so SQLite WAL/SHM files can be
    deleted by tempdir cleanup; otherwise pooled connections keep them
    locked until interpreter exit.
    """
    for url, engine in list(_ENGINE_CACHE.items()):
        try:
            engine.dispose()
        except Exception:
            pass
    _ENGINE_CACHE.clear()
    _sessionmaker_for_url.cache_clear()
