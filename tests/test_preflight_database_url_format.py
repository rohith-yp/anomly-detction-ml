import importlib
import sys


def _clear_modules():
    for name in list(sys.modules):
        if name.startswith("backend") or name == "scripts.preflight":
            sys.modules.pop(name, None)


def test_preflight_rejects_database_url_with_placeholder_angle_brackets(monkeypatch):
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("AUTH_SECRET_KEY", "customer-local-secret-123")
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:<secret>@127.0.0.1:5432/vigil")

    _clear_modules()

    preflight = importlib.import_module("scripts.preflight")
    importlib.reload(preflight)

    results = preflight._check_runtime_env("customer_local")
    database_result = next(item for item in results if item.name == "database-url")
    assert database_result.ok is False
    assert "angle brackets" in database_result.detail.lower()


def test_preflight_redacts_database_password_in_display(monkeypatch):
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("AUTH_SECRET_KEY", "customer-local-secret-123")
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:secret%23value@127.0.0.1:5432/vigil")

    _clear_modules()

    preflight = importlib.import_module("scripts.preflight")
    importlib.reload(preflight)

    results = preflight._check_runtime_env("customer_local")
    database_result = next(item for item in results if item.name == "database-url")
    assert database_result.ok is True
    assert "***" in database_result.detail
    assert "secret" not in database_result.detail.lower()
