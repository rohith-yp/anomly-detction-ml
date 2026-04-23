import sqlite3
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

REPO_ROOT = Path(__file__).resolve().parents[1]


def _clear_backend_modules():
    for name in list(sys.modules):
        if name.startswith("backend") or name.startswith("scripts.benchmark_models"):
            sys.modules.pop(name, None)


def _clear_engine_caches():
    from backend.db import engine as engine_module

    engine_module._engine_for_url.cache_clear()
    engine_module._sessionmaker_for_url.cache_clear()


def _alembic_config() -> Config:
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    return config


def _upgrade_to_head(monkeypatch, database_url: str, mode: str = "demo_local") -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("VIGIL_MODE", mode)
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase1-test-secret-123")
    monkeypatch.delenv("FAST_BOOT", raising=False)
    monkeypatch.delenv("UNIT_TEST", raising=False)
    _clear_backend_modules()
    _clear_engine_caches()
    command.upgrade(_alembic_config(), "head")


def _create_legacy_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    cur = conn.cursor()

    cur.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    cur.execute("INSERT INTO alembic_version(version_num) VALUES ('20260401_04')")

    cur.execute(
        """
        CREATE TABLE users (
            id VARCHAR PRIMARY KEY NOT NULL,
            name VARCHAR(120) NOT NULL,
            email VARCHAR(120) NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            phone VARCHAR(50),
            role VARCHAR(20) NOT NULL DEFAULT 'officer',
            status VARCHAR(20) NOT NULL DEFAULT 'active',
            incidents INTEGER DEFAULT 0,
            last_login VARCHAR(50),
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    cur.execute(
        "INSERT INTO users (id, name, email, password_hash, role, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("admin-user", "Admin User", "admin@vigil.com", "hash", "admin", "active", "2026-04-01 08:00:00", "2026-04-01 08:00:00"),
    )
    cur.execute(
        "INSERT INTO users (id, name, email, password_hash, role, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("security-user", "Security User", "security@vigil.com", "hash", "security", "active", "2026-04-01 08:00:00", "2026-04-01 08:00:00"),
    )

    cur.execute(
        """
        CREATE TABLE incidents (
            id VARCHAR PRIMARY KEY NOT NULL,
            incident_number INTEGER,
            type VARCHAR(50) NOT NULL,
            severity VARCHAR(20) NOT NULL,
            location VARCHAR(255),
            camera_id VARCHAR(50) NOT NULL,
            timestamp FLOAT NOT NULL,
            status VARCHAR(32) NOT NULL,
            acknowledged INTEGER,
            ack_by VARCHAR(120),
            assigned_security VARCHAR(120),
            description TEXT,
            confidence FLOAT,
            video_url VARCHAR(512),
            model VARCHAR(120),
            extra TEXT,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    cur.execute(
        """
        INSERT INTO incidents (
            id, incident_number, type, severity, location, camera_id, timestamp, status,
            acknowledged, ack_by, assigned_security, description, confidence, video_url,
            model, extra, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "INC-LEGACY-001",
            1,
            "violence",
            "critical",
            "Legacy Camera CAM-042",
            "CAM-042",
            1712832000.0,
            "resolved",
            1,
            "Admin User",
            "Security User",
            "Legacy incident payload",
            97.2,
            "violence/demo.mp4",
            "Vigil-Violence-V6-TorchScript",
            '{"feedback":"confirm","resolution_type":"resolved"}',
            "2026-04-10 12:00:00",
            "2026-04-10 12:05:00",
        ),
    )

    conn.commit()
    conn.close()


def _create_legacy_db_with_duplicate_suffix_incidents(path: Path) -> None:
    _create_legacy_db(path)

    conn = sqlite3.connect(path)
    cur = conn.cursor()

    duplicate_rows = [
        (
            "INC-1771160750-CAM-195",
            2,
            "crash",
            "critical",
            "Camera CAM-195",
            "CAM-195",
            1771160750.0,
            "resolved",
            1,
            "Admin User",
            "Security User",
            "Legacy crash incident A",
            92.4,
            "crash/WhatsApp Video 2026-02-08 at 7.20.26 PM.mp4",
            "CrashDetector",
            '{"feedback":"confirm","resolution_type":"resolved"}',
            "2026-02-15 13:05:50",
            "2026-02-15 13:06:10",
        ),
        (
            "INC-1771160490-CAM-195",
            3,
            "crash",
            "critical",
            "Camera CAM-195",
            "CAM-195",
            1771160490.0,
            "resolved",
            1,
            "Admin User",
            "Security User",
            "Legacy crash incident B",
            91.2,
            "crash/WhatsApp Video 2026-02-08 at 7.20.27 PM.mp4",
            "CrashDetector",
            '{"feedback":"confirm","resolution_type":"resolved"}',
            "2026-02-15 13:01:30",
            "2026-02-15 13:01:55",
        ),
    ]

    cur.executemany(
        """
        INSERT INTO incidents (
            id, incident_number, type, severity, location, camera_id, timestamp, status,
            acknowledged, ack_by, assigned_security, description, confidence, video_url,
            model, extra, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        duplicate_rows,
    )

    conn.commit()
    conn.close()


def test_fresh_db_upgrade_creates_phase1_schema(tmp_path, monkeypatch):
    db_path = tmp_path / "fresh-phase1.db"
    _upgrade_to_head(monkeypatch, f"sqlite:///{db_path}", mode="demo_local")

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    tables = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {
        "cameras",
        "stream_sources",
        "model_registry",
        "incident_actions",
        "incident_artifacts",
        "health_snapshots",
        "incidents",
        "users",
        "incident_dispatches",
        "demo_requests",
    }.issubset(tables)

    version = cur.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    assert version == "20260421_09"
    assert cur.execute("SELECT COUNT(*) FROM cameras").fetchone()[0] >= 12
    assert cur.execute("SELECT COUNT(*) FROM stream_sources").fetchone()[0] >= 12
    assert cur.execute("SELECT COUNT(*) FROM model_registry").fetchone()[0] >= 3
    source_columns = {
        row[1]
        for row in cur.execute("PRAGMA table_info(stream_sources)").fetchall()
    }
    assert {
        "degraded",
        "hls_manifest_path",
        "last_started_at",
        "last_stopped_at",
        "last_exit_code",
    }.issubset(source_columns)
    conn.close()


def test_legacy_sqlite_upgrade_backfills_phase1_entities(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy-phase1.db"
    _create_legacy_db(db_path)

    _upgrade_to_head(monkeypatch, f"sqlite:///{db_path}", mode="demo_local")

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    incident_row = cur.execute(
        """
        SELECT ack_by_id, assigned_security_id, source_id, model_registry_id, resolved_by_id, resolved_at, closure_note
        FROM incidents
        WHERE id = 'INC-LEGACY-001'
        """
    ).fetchone()
    assert incident_row[0] == "admin-user"
    assert incident_row[1] == "security-user"
    assert incident_row[2] == "SRC-CAM-042-SIMULATOR"
    assert incident_row[3] == "MODEL-VIOLENCE-V6"
    assert incident_row[4] == "admin-user"
    assert incident_row[5] is not None
    assert incident_row[6] == "resolved"

    artifact_count = cur.execute(
        "SELECT COUNT(*) FROM incident_artifacts WHERE incident_id = 'INC-LEGACY-001'"
    ).fetchone()[0]
    assert artifact_count == 1

    action_types = {
        row[0]
        for row in cur.execute(
            "SELECT action_type FROM incident_actions WHERE incident_id = 'INC-LEGACY-001'"
        ).fetchall()
    }
    assert {"acknowledge", "resolve", "feedback-label"}.issubset(action_types)

    camera_row = cur.execute(
        "SELECT active_source_id FROM cameras WHERE id = 'CAM-042'"
    ).fetchone()
    assert camera_row[0] == "SRC-CAM-042-SIMULATOR"

    conn.close()


def test_legacy_sqlite_upgrade_handles_duplicate_incident_suffixes_without_id_collisions(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy-phase1-duplicate-suffix.db"
    _create_legacy_db_with_duplicate_suffix_incidents(db_path)

    _upgrade_to_head(monkeypatch, f"sqlite:///{db_path}", mode="demo_local")

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    artifacts = cur.execute(
        """
        SELECT incident_id, id
        FROM incident_artifacts
        WHERE incident_id IN ('INC-1771160750-CAM-195', 'INC-1771160490-CAM-195')
        ORDER BY incident_id
        """
    ).fetchall()
    assert len(artifacts) == 2
    assert len({row[1] for row in artifacts}) == 2

    action_ids = {
        row[0]
        for row in cur.execute(
            """
            SELECT id
            FROM incident_actions
            WHERE incident_id IN ('INC-1771160750-CAM-195', 'INC-1771160490-CAM-195')
            """
        ).fetchall()
    }
    assert len(action_ids) >= 2

    conn.close()


def test_customer_local_rejects_sqlite_outside_test_boot(monkeypatch):
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./vigil.db")
    monkeypatch.delenv("FAST_BOOT", raising=False)
    monkeypatch.delenv("UNIT_TEST", raising=False)

    _clear_backend_modules()
    _clear_engine_caches()

    from backend.db.engine import get_engine

    with pytest.raises(RuntimeError, match="PostgreSQL"):
        get_engine()


def test_customer_local_accepts_postgres_dsn_for_engine(monkeypatch):
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@127.0.0.1:5432/vigil")
    monkeypatch.delenv("FAST_BOOT", raising=False)
    monkeypatch.delenv("UNIT_TEST", raising=False)

    _clear_backend_modules()
    _clear_engine_caches()

    from backend.db.engine import get_engine

    engine = get_engine()
    assert engine.url.drivername == "postgresql+psycopg"
