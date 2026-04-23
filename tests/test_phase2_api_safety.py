from backend.services.incident_storage import add_incident

from tests.test_app_security import auth_headers


def test_invalid_user_payload_returns_consistent_error(client, admin_token):
    response = client.post(
        "/api/users",
        json={"email": "new.user@vigil.com"},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 400
    payload = response.get_json()
    assert payload["ok"] is False
    assert payload["code"] == "validation_error"
    assert payload["request_id"]
    assert "required" in payload["error"].lower()


def test_invalid_offline_mode_payload_returns_consistent_error(client, admin_token):
    response = client.post(
        "/api/offline-mode",
        json={"offline_mode": "yes"},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 400
    payload = response.get_json()
    assert payload["ok"] is False
    assert payload["code"] == "validation_error"
    assert "boolean" in payload["error"].lower()


def test_invalid_incident_feedback_payload_returns_consistent_error(client, admin_token):
    incident = add_incident("CAM-042", "violence", 0.92, "violence/demo.mp4", "test-model")
    response = client.post(
        f"/api/incidents/{incident['id']}/feedback",
        json={"feedback_type": "maybe"},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 400
    payload = response.get_json()
    assert payload["ok"] is False
    assert payload["code"] == "validation_error"
    assert payload["request_id"]


def test_request_logs_include_request_and_incident_context(client, admin_token, app_module, monkeypatch):
    incident = add_incident("CAM-042", "violence", 0.92, "violence/demo.mp4", "test-model")
    captured: list[dict] = []

    original_info = app_module.logger.info

    def capture_info(message, *args, **kwargs):
        captured.append(dict(kwargs.get("extra", {})))
        return original_info(message, *args, **kwargs)

    monkeypatch.setattr(app_module.logger, "info", capture_info)

    response = client.post(
        f"/api/incidents/{incident['id']}/ack",
        json={},
        headers=auth_headers(admin_token),
    )

    assert response.status_code == 200
    assert any(
        record.get("incident_id") == incident["id"]
        and record.get("request_id", "-") != "-"
        and record.get("camera_id", "-") != "-"
        for record in captured
    )
