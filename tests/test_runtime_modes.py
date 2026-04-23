import importlib
import sys

import pytest


def _clear_backend_modules():
    for name in [
        "backend.app",
        "backend.ai.inference",
        "backend.ai.model_registry_service",
        "backend.config",
        "backend.db",
        "backend.db.catalog",
        "backend.db.engine",
        "backend.db.models",
        "backend.services.demo_service",
        "backend.services.incident_storage",
        "backend.services.incident_service",
    ]:
        sys.modules.pop(name, None)


def test_customer_local_requires_real_auth_secret(tmp_path, monkeypatch):
    db_path = tmp_path / "customer-local.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    monkeypatch.delenv("FLASK_SECRET_KEY", raising=False)
    monkeypatch.delenv("FAST_BOOT", raising=False)
    monkeypatch.delenv("UNIT_TEST", raising=False)

    _clear_backend_modules()

    with pytest.raises(RuntimeError, match="customer_local"):
        importlib.import_module("backend.app")


def test_customer_local_rejects_weak_auth_secret(tmp_path, monkeypatch):
    db_path = tmp_path / "customer-local-weak.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")
    monkeypatch.setenv("AUTH_SECRET_KEY", "123456")
    monkeypatch.delenv("FLASK_SECRET_KEY", raising=False)
    monkeypatch.delenv("FAST_BOOT", raising=False)
    monkeypatch.delenv("UNIT_TEST", raising=False)

    _clear_backend_modules()

    with pytest.raises(RuntimeError, match="guessable value"):
        importlib.import_module("backend.app")


def test_demo_local_can_generate_temporary_auth_secret(tmp_path, monkeypatch):
    db_path = tmp_path / "demo-local.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VIGIL_MODE", "demo_local")
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")
    monkeypatch.setenv("SEED_DEMO_USERS", "0")
    monkeypatch.setenv("ALLOW_SELF_REGISTER", "1")
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    monkeypatch.delenv("FLASK_SECRET_KEY", raising=False)
    monkeypatch.delenv("FAST_BOOT", raising=False)
    monkeypatch.delenv("UNIT_TEST", raising=False)

    _clear_backend_modules()

    module = importlib.import_module("backend.app")
    importlib.reload(module)

    assert module.RUNTIME_MODE == "demo_local"
    assert isinstance(module.app.config["SECRET_KEY"], str)
    assert module.app.config["SECRET_KEY"]


def test_customer_local_login_still_works_for_existing_users(tmp_path, monkeypatch):
    db_path = tmp_path / "customer-login.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")
    monkeypatch.setenv("SEED_DEMO_USERS", "0")
    monkeypatch.setenv("AUTH_SECRET_KEY", "customer-local-secret-123")
    monkeypatch.setenv("UNIT_TEST", "1")
    monkeypatch.setenv("FAST_BOOT", "1")
    monkeypatch.setenv("DB_AUTO_CREATE", "1")
    monkeypatch.delenv("FLASK_SECRET_KEY", raising=False)

    _clear_backend_modules()

    module = importlib.import_module("backend.app")
    importlib.reload(module)

    from werkzeug.security import generate_password_hash

    from backend.db import User, get_session

    Session = get_session()
    with Session() as session:
        session.add(
            User(
                id="customer-admin-user",
                name="Customer Admin",
                email="admin@vigil.com",
                password_hash=generate_password_hash("CustomerLoginPass123!"),
                role="admin",
                status="active",
            )
        )
        session.commit()

    client = module.app.test_client()

    response = client.post(
        "/auth/login",
        json={
            "email": "admin@vigil.com",
            "password": "CustomerLoginPass123!",
            "role": "admin",
        },
    )
    assert response.status_code == 200, response.get_json()
    payload = response.get_json()
    assert payload["role"] == "admin"
    assert payload["token"]


def test_customer_local_public_signup_stays_disabled(tmp_path, monkeypatch):
    db_path = tmp_path / "customer-register.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")
    monkeypatch.setenv("AUTH_SECRET_KEY", "customer-local-secret-123")
    monkeypatch.setenv("UNIT_TEST", "1")
    monkeypatch.setenv("FAST_BOOT", "1")
    monkeypatch.setenv("DB_AUTO_CREATE", "1")
    monkeypatch.delenv("FLASK_SECRET_KEY", raising=False)

    _clear_backend_modules()

    module = importlib.import_module("backend.app")
    importlib.reload(module)
    client = module.app.test_client()

    response = client.post(
        "/auth/register",
        json={
            "email": "new.user@vigil.com",
            "password": "user-password-123",
            "role": "officer",
            "name": "New User",
        },
    )
    assert response.status_code == 403
    assert "disabled" in response.get_json()["error"].lower()


def test_pi_lite_boots_with_non_demo_flags(tmp_path, monkeypatch):
    db_path = tmp_path / "pi-lite.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VIGIL_MODE", "pi_lite")
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")
    monkeypatch.setenv("AUTH_SECRET_KEY", "pi-lite-secret-value-123")
    monkeypatch.setenv("UNIT_TEST", "1")
    monkeypatch.setenv("FAST_BOOT", "1")
    monkeypatch.setenv("DB_AUTO_CREATE", "1")
    monkeypatch.delenv("FLASK_SECRET_KEY", raising=False)

    _clear_backend_modules()

    module = importlib.import_module("backend.app")
    importlib.reload(module)
    client = module.app.test_client()

    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.get_json()

    assert module.RUNTIME_MODE == "pi_lite"
    assert payload["runtime_mode"] == "pi_lite"
    assert isinstance(payload["boot_id"], str)
    assert payload["boot_id"]
    assert payload["auth"]["demo_auth_enabled"] is False
    assert payload["auth"]["self_register_enabled"] is False
