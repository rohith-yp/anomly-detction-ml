import time

from sqlalchemy import select

from backend.db import Incident, ModelRegistry, StreamSource, User, get_session
from backend.services.camera_manager import update_camera_inference
from backend.services.incident_storage import add_incident
from backend.services.demo_seed_service import reset_demo_state


def auth_headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def officer_token(client) -> str:
    response = client.post(
        "/auth/login",
        json={
            "email": "officer@vigil.com",
            "password": "officer123",
            "role": "officer",
        },
    )
    assert response.status_code == 200, response.get_json()
    return response.get_json()["token"]


def test_health_endpoint_includes_observability_summary(client):
    response = client.get("/api/health")
    assert response.status_code == 200

    payload = response.get_json()
    assert payload["ok"] is True
    assert payload["database"]["ok"] is True
    assert payload["database"]["driver"]
    assert payload["summary"]["sources"]["total"] >= 1
    assert payload["summary"]["models"]["total"] >= 1
    assert isinstance(payload["summary"]["incidents"]["activeByType"], dict)
    assert "sampleCount" in payload["summary"]["inference"]


def test_system_stats_include_source_incident_and_inference_truth(client, admin_token):
    incident = add_incident(
        "CAM-042",
        "fire",
        0.96,
        "backend/media/incidents/demo-fire.mp4",
        "fire",
    )

    Session = get_session()
    with Session() as session:
        source = session.scalars(select(StreamSource).where(StreamSource.camera_id == "CAM-042")).first()
        assert source is not None
        source.state = "degraded"
        source.degraded = True
        source.restart_count = 3
        source.error_count = 2
        source.last_error = "ffmpeg stalled waiting for frames"
        model = session.scalars(select(ModelRegistry).where(ModelRegistry.task == "fire")).first()
        assert model is not None
        model.details = {**(model.details or {}), "last_latency_ms": 137}
        session.commit()

    update_camera_inference(
        "CAM-042",
        {
            "camera_id": "CAM-042",
            "event": "fire",
            "confidence": 96.0,
            "latency_ms": 137,
            "last_update": time.time(),
        },
    )

    response = client.get("/api/system-stats", headers=auth_headers(admin_token))
    assert response.status_code == 200

    payload = response.get_json()
    assert payload["db"]["ok"] is True
    assert payload["sources"]["degraded"] >= 1
    assert payload["sources"]["restartCountTotal"] >= 3
    assert payload["sources"]["errorCountTotal"] >= 2
    assert payload["counts"]["degradedSources"] >= 1
    assert payload["incidents"]["activeByType"]["fire"] >= 1
    assert payload["counts"]["activeIncidents"] >= 1
    assert payload["inference"]["modelLatencyMs"]["max"] >= 137
    assert payload["inference"]["averageLatencyMs"] > 0
    assert any(service["name"] == "Source Orchestrator" for service in payload["services"])
    assert incident["id"]


def test_officer_report_save_uses_authenticated_identity(client, app_module, tmp_path):
    report_service = app_module.app.extensions["vigil"]["report_service"]
    report_service.reports_dir = tmp_path / "reports"
    report_service.reports_dir.mkdir(parents=True, exist_ok=True)

    token = officer_token(client)
    response = client.post(
        "/api/reports/save",
        json={
            "name": "Phase 8 Incident Report",
            "type": "incidents",
            "format": "csv",
            "data": {
                "dateRange": "7days",
                "includeCharts": True,
                "includeRawData": False,
            },
        },
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.get_json()

    save_payload = response.get_json()
    assert save_payload["generated_by_name"] == "Officer User"
    assert save_payload["generated_by_role"] == "officer"

    listing = client.get("/api/reports", headers=auth_headers(token))
    assert listing.status_code == 200
    reports = listing.get_json()
    created = next(item for item in reports if item["id"] == save_payload["report_id"])
    assert created["type"] == "incidents"
    assert created["generated_by_name"] == "Officer User"
    assert created["generated_by_role"] == "officer"

    report_detail = client.get(f"/api/reports/{save_payload['report_id']}", headers=auth_headers(token))
    assert report_detail.status_code == 200
    detail = report_detail.get_json()
    assert detail["generated_by_name"] == "Officer User"
    assert detail["generated_by_role"] == "officer"
    assert detail["data"]["source"] == "database"


def test_demo_reset_reseeds_default_users_and_clears_incidents(app_module, tmp_path):
    add_incident("CAM-042", "violence", 0.93, "violence/demo.mp4", "test-model")

    Session = get_session()
    with Session() as session:
        session.add(
            User(
                id="extra-demo-user",
                name="Temporary Demo User",
                email="temp-demo@vigil.com",
                password_hash="hash",
                role="officer",
                status="active",
            )
        )
        session.commit()

    result = reset_demo_state(project_root=app_module.PROJECT_ROOT, include_media=False, include_reports=False)
    assert result["incidents_cleared"] is True

    with Session() as session:
        users = list(session.query(User).order_by(User.email.asc()).all())
        source_total = session.query(StreamSource).count()
        incident_total = session.query(Incident).count()

    assert len(users) == 3
    assert {user.email for user in users} == {"admin@vigil.com", "officer@vigil.com", "security@vigil.com"}
    assert source_total >= 1
    assert incident_total == 0
