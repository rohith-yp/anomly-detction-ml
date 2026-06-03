import importlib
import sys
from unittest.mock import Mock


def _clear_modules():
    for name in list(sys.modules):
        if name.startswith("backend") or name == "scripts.preflight":
            sys.modules.pop(name, None)


def test_preflight_uses_persisted_model_registry_state_for_enabled_fire(tmp_path, monkeypatch):
    db_path = tmp_path / "preflight-phase0.db"

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VIGIL_MODE", "demo_local")
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("UNIT_TEST", "1")
    monkeypatch.setenv("FAST_BOOT", "1")
    monkeypatch.setenv("DB_AUTO_CREATE", "1")
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase0-preflight-secret-123")
    # Point the fire artifact at a non-existent path so we can verify preflight
    # surfaces a missing-artifact failure when the registry has fire enabled.
    monkeypatch.setenv("FIRE_MODEL_PATH", str(tmp_path / "no-such-fire.pt"))

    _clear_modules()

    app_module = importlib.import_module("backend.app")
    importlib.reload(app_module)

    service = app_module.app.extensions["vigil"]["model_registry_service"]
    payload = service.update_model("fire", enabled=True)
    assert payload["enabled"] is True

    preflight = importlib.import_module("scripts.preflight")
    importlib.reload(preflight)

    results = preflight._check_model_artifacts("demo_local")
    fire_result = next(item for item in results if item.name == "model:fire")
    assert fire_result.ok is False
    assert "fire" in fire_result.detail.lower()


def test_preflight_surfaces_friendly_postgres_auth_failure(monkeypatch):
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("DATABASE_URL", "postgresql://demo:wrong-password@127.0.0.1:5432/vigil")

    _clear_modules()

    engine_module = importlib.import_module("backend.db.engine")
    importlib.reload(engine_module)

    monkeypatch.setattr(
        engine_module,
        "get_engine",
        Mock(side_effect=RuntimeError('connection failed: FATAL:  password authentication failed for user "demo"')),
    )

    preflight = importlib.import_module("scripts.preflight")
    importlib.reload(preflight)

    result = preflight._check_db("customer_local")
    assert result.ok is False
    assert "password authentication failed" in result.detail.lower()
    assert "database_url username/password" in result.detail.lower()
