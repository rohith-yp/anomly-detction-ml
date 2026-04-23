from tests.test_app_security import auth_headers

from backend.services.incident_storage import add_incident


def test_new_incident_starts_detected_and_history_is_visible_via_api(client, admin_token):
    incident = add_incident("CAM-042", "violence", 0.94, "violence/detected.mp4", "test-model")

    detail_response = client.get(f"/api/incidents/{incident['id']}", headers=auth_headers(admin_token))
    assert detail_response.status_code == 200
    detail_payload = detail_response.get_json()
    assert detail_payload["status"] == "detected"
    assert detail_payload["actions"]
    assert detail_payload["actions"][0]["action_type"] == "detect"

    actions_response = client.get(f"/api/incidents/{incident['id']}/actions", headers=auth_headers(admin_token))
    assert actions_response.status_code == 200
    actions_payload = actions_response.get_json()
    assert [item["action_type"] for item in actions_payload][:1] == ["detect"]


def test_confirm_feedback_promotes_detected_incident_to_active(client, admin_token):
    incident = add_incident("CAM-042", "violence", 0.91, "violence/confirm.mp4", "test-model")

    response = client.post(
        f"/api/incidents/{incident['id']}/feedback",
        json={"feedback_type": "confirm"},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["incident"]["status"] == "active"
    assert "feedback-label" in {item["action_type"] for item in payload["incident"]["actions"]}


def test_dispatch_uses_real_db_users_and_security_route_has_no_static_fallback(client, admin_token):
    create_user_response = client.post(
        "/api/users",
        json={
            "name": "Responder One",
            "email": "responder.one@vigil.com",
            "phone": "555-0100",
            "role": "security",
            "password": "ResponderPass123!",
        },
        headers=auth_headers(admin_token),
    )
    assert create_user_response.status_code == 201
    responder = create_user_response.get_json()

    roster_response = client.get("/api/security", headers=auth_headers(admin_token))
    assert roster_response.status_code == 200
    roster = roster_response.get_json()
    roster_ids = {item["id"] for item in roster}
    assert responder["id"] in roster_ids
    assert "SEC-101" not in roster_ids

    incident = add_incident("CAM-283", "crash", 0.88, "crash/dispatch.mp4", "test-model")

    bad_dispatch = client.post(
        f"/api/incidents/{incident['id']}/dispatch",
        json={"security_id": "missing-user"},
        headers=auth_headers(admin_token),
    )
    assert bad_dispatch.status_code == 400

    good_dispatch = client.post(
        f"/api/incidents/{incident['id']}/dispatch",
        json={"security_id": responder["id"]},
        headers=auth_headers(admin_token),
    )
    assert good_dispatch.status_code == 200
    dispatch_payload = good_dispatch.get_json()
    assert dispatch_payload["incident"]["status"] == "dispatched"
    assert dispatch_payload["incident"]["assigned_security_id"] == responder["id"]
    assert any(item["action_type"] == "dispatch" for item in dispatch_payload["incident"]["actions"])


def test_security_user_cannot_dispatch_other_users_but_can_acknowledge(client):
    login_response = client.post(
        "/auth/login",
        json={
            "email": "security@vigil.com",
            "password": "security123",
            "role": "security",
        },
    )
    assert login_response.status_code == 200
    security_token = login_response.get_json()["token"]

    incident = add_incident("CAM-089", "violence", 0.89, "violence/security.mp4", "test-model")

    dispatch_response = client.post(
        f"/api/incidents/{incident['id']}/dispatch",
        json={"security_id": "some-other-user"},
        headers=auth_headers(security_token),
    )
    assert dispatch_response.status_code == 403

    ack_response = client.post(
        f"/api/incidents/{incident['id']}/ack",
        json={"user_id": "spoofed-security"},
        headers=auth_headers(security_token),
    )
    assert ack_response.status_code == 200
    ack_payload = ack_response.get_json()
    assert ack_payload["incident"]["status"] == "acknowledged"
    assert ack_payload["incident"]["ack_by_id"] == login_response.get_json()["user_id"]


def test_admin_user_creation_rejects_default_passwords(client, admin_token):
    response = client.post(
        "/api/users",
        json={
            "name": "Weak Password User",
            "email": "weak.password@vigil.com",
            "phone": "555-0101",
            "role": "officer",
            "password": "password123",
        },
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 400
    payload = response.get_json()
    assert payload["code"] == "validation_error"
    assert "guessable" in payload["error"].lower() or "default" in payload["error"].lower()
