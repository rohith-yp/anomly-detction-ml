from __future__ import annotations

import io
import time

from tests.test_app_security import auth_headers
from tests.test_phase3_media_pipeline import _configure_media_dirs, _create_test_video, _wait_until


def test_fire_model_toggle_reports_missing_artifact_state(client, admin_token):
    response = client.get("/api/models", headers=auth_headers(admin_token))
    assert response.status_code == 200
    payload = response.get_json()

    fire_model = next(item for item in payload if item["task"] == "fire")
    assert fire_model["enabled"] is False
    assert fire_model["status"] == "disabled"
    assert fire_model["validation_errors"]
    assert "fire model artifact contract" in fire_model["validation_errors"][0].lower()

    enable_response = client.patch(
        f"/api/models/{fire_model['id']}",
        json={"enabled": True},
        headers=auth_headers(admin_token),
    )
    assert enable_response.status_code == 200, enable_response.get_json()
    enabled_payload = enable_response.get_json()
    assert enabled_payload["enabled"] is True
    assert enabled_payload["health_state"] == "failed"
    assert enabled_payload["validation_errors"]
    assert "fire model artifact contract" in enabled_payload["validation_errors"][0].lower()


def test_upload_processing_creates_fire_incident_and_evidence(client, admin_token, app_module, monkeypatch, tmp_path):
    service, media_root, video_dir = _configure_media_dirs(app_module, monkeypatch, tmp_path)
    sample_video = video_dir / "fire-upload.mp4"
    _create_test_video(sample_video)

    monkeypatch.setitem(
        app_module.app.extensions["vigil"],
        "process_video",
        lambda camera_id, video_path: {
            "success": True,
            "event": "fire",
            "confidence": 0.96,
            "model": "Fire Detector",
            "model_id": "MODEL-FIRE-RESERVED",
            "task": "fire",
            "runtime": "onnx",
            "health_state": "active",
            "threshold": 0.55,
            "latency_ms": 18,
            "timestamp": time.time(),
            "incident_candidates": [
                {
                    "success": True,
                    "event": "fire",
                    "confidence": 0.96,
                    "task": "fire",
                    "model_name": "Fire Detector",
                    "model_id": "MODEL-FIRE-RESERVED",
                    "runtime": "onnx",
                    "health_state": "active",
                    "threshold": 0.55,
                    "is_incident": True,
                }
            ],
        },
    )

    with sample_video.open("rb") as handle:
        response = client.post(
            "/api/uploads/process",
            data={
                "camera_id": "CAM-523",
                "persist_incident": "true",
                "file": (io.BytesIO(handle.read()), sample_video.name),
            },
            headers=auth_headers(admin_token),
            content_type="multipart/form-data",
        )

    assert response.status_code == 200, response.get_json()
    payload = response.get_json()
    assert payload["incidents"]
    incident = payload["incidents"][0]
    assert incident["type"] == "fire"
    assert incident["evidence_clip_url"]
    assert incident["thumbnail_url"]

    clip_artifact = next(item for item in incident["artifacts"] if item["artifact_kind"] == "clip")
    thumbnail_artifact = next(item for item in incident["artifacts"] if item["artifact_kind"] == "thumbnail")
    assert (media_root / clip_artifact["storage_path"]).exists()
    assert (media_root / thumbnail_artifact["storage_path"]).exists()


def test_live_fire_detection_creates_incident_from_running_source(client, admin_token, app_module, monkeypatch, tmp_path):
    service, _media_root, _video_dir = _configure_media_dirs(app_module, monkeypatch, tmp_path)
    registry = app_module.app.extensions["vigil"]["model_registry_service"]

    monkeypatch.setattr(registry._adapters["fire"], "validation_errors", lambda descriptor: [])
    monkeypatch.setattr(
        registry._adapters["fire"],
        "detect",
        lambda video_path, descriptor: {
            "event": "fire",
            "confidence": 0.92,
            "latency_ms": 9,
            "timestamp": time.time(),
        },
    )

    import backend.services.camera_source_service as camera_source_service_module

    monkeypatch.setattr(camera_source_service_module, "LIVE_FIRE_INFERENCE_INTERVAL_SECONDS", 1)
    monkeypatch.setattr(camera_source_service_module, "LIVE_FIRE_INCIDENT_COOLDOWN_SECONDS", 1)
    registry.update_model("fire", enabled=True)

    create_source = client.post(
        "/api/sources",
        json={
            "camera_id": "CAM-604",
            "label": "Synthetic Fire Webcam",
            "kind": "webcam",
            "uri": "lavfi:testsrc2=size=640x360:rate=15",
            "enabled": True,
            "is_primary": True,
        },
        headers=auth_headers(admin_token),
    )
    assert create_source.status_code == 201, create_source.get_json()
    source_id = create_source.get_json()["id"]

    start_response = client.post(f"/api/sources/{source_id}/start", json={}, headers=auth_headers(admin_token))
    assert start_response.status_code == 200, start_response.get_json()

    running_source = _wait_until(
        lambda: service.get_source(source_id) if (service.get_source(source_id) or {}).get("state") == "running" else None,
        timeout=20.0,
    )
    assert running_source is not None

    fire_incident = _wait_until(
        lambda: next(
            (
                item
                for item in client.get("/api/incidents?limit=20", headers=auth_headers(admin_token)).get_json()
                if item["type"] == "fire"
            ),
            None,
        ),
        timeout=20.0,
    )
    assert fire_incident is not None
    assert fire_incident["evidence_clip_url"]
    assert fire_incident["source_id"] == source_id

    camera_response = client.get("/api/cameras", headers=auth_headers(admin_token))
    assert camera_response.status_code == 200
    fire_camera = next(item for item in camera_response.get_json() if item["id"] == "CAM-604")
    assert fire_camera["event"] == "fire"

    client.post(f"/api/sources/{source_id}/stop", json={}, headers=auth_headers(admin_token))


def test_fire_report_generation_is_supported(client, admin_token):
    incident_response = client.post(
        "/api/uploads/process",
        json={"camera_id": "CAM-042", "video_path": ""},
        headers=auth_headers(admin_token),
    )
    assert incident_response.status_code == 400

    from backend.services.incident_storage import add_incident

    add_incident("CAM-042", "fire", 0.88, "fire/report.mp4", "Fire Detector")

    save_response = client.post(
        "/api/reports/save",
        json={
            "name": "Fire Incident Summary",
            "type": "fire",
            "format": "json",
            "data": {"dateRange": "30days"},
        },
        headers=auth_headers(admin_token),
    )
    assert save_response.status_code == 201, save_response.get_json()
    report_id = save_response.get_json()["report_id"]

    report_response = client.get(f"/api/reports/{report_id}", headers=auth_headers(admin_token))
    assert report_response.status_code == 200
    report_payload = report_response.get_json()
    report_data = report_payload["data"]
    assert report_data["reportType"] == "fire"
    assert report_data["statistics"]["byType"]["fire"] >= 1
    assert report_data["incidents"]
    assert all(item["type"] == "fire" for item in report_data["incidents"])
