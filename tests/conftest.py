import importlib
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture()
def app_module(tmp_path, monkeypatch):
    db_path = tmp_path / 'test_vigil.db'
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{db_path}')
    monkeypatch.setenv('UNIT_TEST', '1')
    monkeypatch.setenv('FAST_BOOT', '1')
    monkeypatch.setenv('DB_AUTO_CREATE', '1')
    monkeypatch.setenv('DISABLE_SIMULATOR', '1')
    monkeypatch.setenv('DEMO_MODE', '1')
    monkeypatch.setenv('SEED_DEMO_USERS', '1')
    monkeypatch.setenv('ALLOW_SELF_REGISTER', '0')
    monkeypatch.setenv('PROTECT_DEMO_BOOKING_CREATE', '0')
    monkeypatch.setenv('AUTH_SECRET_KEY', 'unit-test-secret-value-123')

    # Login rate limiter is process-global; reset between tests so a busy
    # test file doesn't lock out later tests that share the admin login.
    try:
        from backend.utils.rate_limit import reset_rate_limits
        reset_rate_limits()
    except Exception:
        pass

    for name in [
        'backend.app',
        'backend.ai.inference',
        'backend.ai.model_registry_service',
        'backend.config',
        'backend.db',
        'backend.db.catalog',
        'backend.db.engine',
        'backend.db.models',
        'backend.services.demo_service',
        'backend.services.incident_storage',
        'backend.services.incident_service',
    ]:
        sys.modules.pop(name, None)

    module = importlib.import_module('backend.app')
    importlib.reload(module)
    return module


@pytest.fixture()
def client(app_module):
    return app_module.app.test_client()


@pytest.fixture()
def admin_token(client):
    response = client.post('/auth/login', json={
        'email': 'admin@vigil.com',
        'password': 'admin123',
        'role': 'admin',
    })
    assert response.status_code == 200, response.get_json()
    return response.get_json()['token']
