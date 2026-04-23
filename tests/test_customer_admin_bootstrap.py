import importlib
import sys

import pytest
from werkzeug.security import check_password_hash


def _clear_modules():
    for name in list(sys.modules):
        if name.startswith("backend") or name == "scripts.user_admin":
            sys.modules.pop(name, None)


def _prepare_database(tmp_path, monkeypatch):
    db_path = tmp_path / "customer-admin-bootstrap.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("UNIT_TEST", "1")
    monkeypatch.setenv("FAST_BOOT", "1")

    _clear_modules()

    from backend.db import Base, User, get_engine, get_session

    Base.metadata.create_all(get_engine())
    return User, get_session


def test_ensure_admin_user_creates_active_admin(tmp_path, monkeypatch):
    User, get_session = _prepare_database(tmp_path, monkeypatch)

    service = importlib.import_module("backend.services.user_account_service")
    importlib.reload(service)

    user, created, updated = service.ensure_admin_user(
        email="local-admin@vigil.com",
        password="CustomerAdminPass123!",
        name="Customer Admin",
        runtime_mode="customer_local",
    )

    assert created is True
    assert updated is True
    assert user.email == "local-admin@vigil.com"
    assert user.role == "admin"
    assert user.status == "active"

    Session = get_session()
    with Session() as session:
        stored = session.query(User).filter_by(email="local-admin@vigil.com").one()
        assert stored.name == "Customer Admin"
        assert stored.role == "admin"
        assert check_password_hash(stored.password_hash, "CustomerAdminPass123!")


def test_ensure_admin_user_updates_password_only_when_requested(tmp_path, monkeypatch):
    User, get_session = _prepare_database(tmp_path, monkeypatch)

    service = importlib.import_module("backend.services.user_account_service")
    importlib.reload(service)

    original, _, _ = service.ensure_admin_user(
        email="local-admin@vigil.com",
        password="CustomerAdminPass123!",
        name="Customer Admin",
        runtime_mode="customer_local",
    )
    original_hash = original.password_hash

    user, created, updated = service.ensure_admin_user(
        email="local-admin@vigil.com",
        password="ChangedCustomerPass456!",
        name="Customer Admin",
        runtime_mode="customer_local",
        update_password=False,
    )

    assert created is False
    assert updated is False
    assert user.password_hash == original_hash

    updated_user, created_again, updated_again = service.ensure_admin_user(
        email="local-admin@vigil.com",
        password="ChangedCustomerPass456!",
        name="Customer Admin",
        runtime_mode="customer_local",
        update_password=True,
    )

    assert created_again is False
    assert updated_again is True
    assert updated_user.password_hash != original_hash

    Session = get_session()
    with Session() as session:
        stored = session.query(User).filter_by(email="local-admin@vigil.com").one()
        assert check_password_hash(stored.password_hash, "ChangedCustomerPass456!")


def test_user_admin_script_rejects_weak_customer_password(tmp_path, monkeypatch):
    _prepare_database(tmp_path, monkeypatch)

    script = importlib.import_module("scripts.user_admin")
    importlib.reload(script)

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "scripts.user_admin",
            "--mode",
            "customer_local",
            "ensure",
            "--email",
            "local-admin@vigil.com",
            "--password",
            "password123",
            "--name",
            "Customer Admin",
        ],
    )

    assert script.main() == 1


def test_sync_default_access_users_replaces_legacy_admin_and_preserves_incident_refs(tmp_path, monkeypatch):
    User, get_session = _prepare_database(tmp_path, monkeypatch)

    from backend.db import Camera, Incident

    seed_service = importlib.import_module("backend.services.demo_seed_service")
    importlib.reload(seed_service)

    Session = get_session()
    with Session() as session:
        session.add(
            User(
                id="legacy-admin",
                name="Legacy Admin",
                email=seed_service.LEGACY_DEFAULT_USER_EMAILS[0],
                password_hash="hash",
                role="admin",
                status="active",
            )
        )
        session.add(
            Camera(
                id="CAM-042",
                name="North Lobby",
                location="HQ - North Lobby",
                enabled=True,
                health_status="offline",
            )
        )
        session.add(
            Incident(
                id="INC-legacy-admin",
                type="crash",
                severity="high",
                camera_id="CAM-042",
                timestamp=1.0,
                status="acknowledged",
                acknowledged=1,
                ack_by_id="legacy-admin",
                confidence=92.0,
            )
        )
        session.commit()

    result = seed_service.sync_default_access_users()
    assert result["removed"] == 1
    assert result["migrated_references"] >= 1

    with Session() as session:
        users_by_email = {user.email: user for user in session.query(User).all()}
        incident = session.get(Incident, "INC-legacy-admin")

    assert seed_service.LEGACY_DEFAULT_USER_EMAILS[0] not in users_by_email
    assert {"admin@vigil.com", "officer@vigil.com", "security@vigil.com"}.issubset(users_by_email)
    assert incident is not None
    assert incident.ack_by_id == users_by_email["admin@vigil.com"].id
