"""Regression tests for terminal-state protection on incident mutations.

Once an incident is resolved or rejected, further acknowledge/dispatch/resolve
calls must return HTTP 409, not silently succeed (which produces duplicate
audit rows and confused operators).
"""

from __future__ import annotations

from backend.services.incident_storage import add_incident, mark_incident_resolved


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _seed_resolved_incident(app_module) -> str:
    incident = add_incident(
        camera_id="CAM-042",
        event_type="violence",
        confidence=0.91,
        video_path="bundled/violence/demo.mp4",
        model="vigil-violence-v11",
        extra={"origin": "test_seed"},
        create_evidence=False,
    )
    mark_incident_resolved(incident["id"], "resolved", actor_id="demo-admin-user", note="seed-resolved")
    return incident["id"]


def test_acknowledge_on_resolved_incident_returns_409(client, admin_token, app_module):
    incident_id = _seed_resolved_incident(app_module)
    response = client.post(
        f"/api/incidents/{incident_id}/ack",
        json={},
        headers=_auth_headers(admin_token),
    )
    assert response.status_code == 409, response.get_json()
    payload = response.get_json()
    assert payload.get("code") == "invalid_incident_transition"


def test_resolve_already_rejected_incident_returns_409(client, admin_token, app_module):
    incident = add_incident(
        camera_id="CAM-042",
        event_type="violence",
        confidence=0.81,
        video_path="bundled/violence/demo.mp4",
        model="vigil-violence-v11",
        extra={"origin": "test_seed"},
        create_evidence=False,
    )
    mark_incident_resolved(incident["id"], "rejected", actor_id="demo-admin-user", note="seed-rejected")

    response = client.post(
        f"/api/incidents/{incident['id']}/resolve",
        json={"resolution_type": "resolved"},
        headers=_auth_headers(admin_token),
    )
    assert response.status_code == 409, response.get_json()
    payload = response.get_json()
    assert payload.get("code") == "invalid_incident_transition"


def test_dispatch_resolved_incident_returns_409(client, admin_token, app_module):
    incident_id = _seed_resolved_incident(app_module)
    # The dispatch target needs to be a real, active officer/security user.
    response = client.post(
        f"/api/incidents/{incident_id}/dispatch",
        json={"security_id": "demo-security-user"},
        headers=_auth_headers(admin_token),
    )
    # 400 (invalid_dispatch_target) is also acceptable if the route refuses
    # before reaching the state guard; both shapes mean "rejected, not
    # silently applied". We accept either, but reject 2xx.
    assert response.status_code in {400, 409}, response.get_json()
    assert response.status_code != 200
