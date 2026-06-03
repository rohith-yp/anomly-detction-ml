"""Lock-in regression tests for the most likely auth footguns.

These guard the parts of /auth/* that are easy to silently weaken: admin
escalation through self-register, missing role gates, and login brute-force
through the rate limiter.
"""

from __future__ import annotations

import pytest

from backend.utils import rate_limit


@pytest.fixture(autouse=True)
def _reset_rate_limit_state():
    rate_limit.reset_rate_limits()
    yield
    rate_limit.reset_rate_limits()


def _enable_self_register(monkeypatch, app_module):
    """demo_local + ALLOW_SELF_REGISTER are required for /auth/register to fire."""
    monkeypatch.setattr(app_module, "DEMO_AUTH_ENABLED", True)
    monkeypatch.setattr(app_module, "ALLOW_SELF_REGISTER", True)
    state = app_module.app.extensions["vigil"]
    state["flags"]["demo_auth_enabled"] = True
    state["flags"]["allow_self_register"] = True


def test_self_register_refuses_admin_role(app_module, client, monkeypatch):
    _enable_self_register(monkeypatch, app_module)
    response = client.post(
        "/auth/register",
        json={
            "email": "attacker@example.com",
            "password": "longenoughpassword",
            "name": "Attacker",
            "role": "admin",
        },
    )
    # The handler must refuse — admin role is reserved for explicit
    # provisioning via scripts/user_admin.py or the admin UI.
    assert response.status_code == 403, response.get_json()
    payload = response.get_json()
    assert payload.get("code") in {"admin_signup_forbidden", "forbidden"}


def test_self_register_defaults_to_officer_when_role_omitted(app_module, client, monkeypatch):
    _enable_self_register(monkeypatch, app_module)
    response = client.post(
        "/auth/register",
        json={
            "email": "new-officer@example.com",
            "password": "longenoughpassword",
            "name": "New Officer",
        },
    )
    assert response.status_code == 200, response.get_json()
    payload = response.get_json()
    # The handler should never return admin even when the body omits role.
    assert payload.get("role") != "admin"


def test_login_rate_limit_trips_after_repeated_failures(client, monkeypatch):
    # Tight window so the test is fast but still exercises the limiter.
    monkeypatch.setenv("AUTH_LOGIN_RATE_LIMIT", "3")
    monkeypatch.setenv("AUTH_LOGIN_RATE_WINDOW_SECONDS", "60")

    for _ in range(3):
        response = client.post(
            "/auth/login",
            json={"email": "nobody@example.com", "password": "wrong"},
        )
        assert response.status_code == 401, response.get_json()

    # The fourth attempt is the one that should be rate-limited.
    response = client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "wrong"},
    )
    assert response.status_code == 429, response.get_json()
    payload = response.get_json()
    assert payload.get("code") == "login_rate_limited"
    assert payload.get("details", {}).get("retry_after_seconds", 0) > 0
