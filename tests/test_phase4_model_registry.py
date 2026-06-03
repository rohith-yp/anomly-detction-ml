import importlib
import sys

from tests.test_app_security import auth_headers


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
    ]:
        sys.modules.pop(name, None)


def test_model_registry_endpoint_lists_phase4_models(client, admin_token):
    response = client.get("/api/models", headers=auth_headers(admin_token))
    assert response.status_code == 200
    payload = response.get_json()

    tasks = {item["task"] for item in payload}
    assert {"violence", "crash", "people_count", "fire"}.issubset(tasks)

    fire_model = next(item for item in payload if item["task"] == "fire")
    assert fire_model["enabled"] is True
    assert fire_model["supported"] is True
    assert fire_model["health_state"] in {"loaded", "warming", "active", "degraded", "failed"}


def test_run_inference_emits_normalized_phase4_contract(app_module, monkeypatch):
    service = app_module.app.extensions["vigil"]["model_registry_service"]
    service._people_sample_counters.clear()

    monkeypatch.setattr(
        service._adapters["violence"],
        "detect",
        lambda video_path, descriptor: {
            "event": "violence",
            "confidence": 0.91,
            "latency_ms": 12,
            "timestamp": 1710000000.0,
            "score": 0.91,
            "model": descriptor.name,
        },
    )
    monkeypatch.setattr(
        service._adapters["people_count"],
        "detect",
        lambda video_path, descriptor: {
            "count": 3,
            "peak_count": 4,
            "confidence": 0.88,
            "sampled_frames": 4,
            "processed_frames": 8,
            "frame_stride": 2,
            "latency_ms": 7,
            "timestamp": 1710000001.0,
            "model": descriptor.name,
        },
    )

    payload = service.run_camera_inference("demo.mp4", camera_id="CAM-042")

    assert payload["output_version"] == "phase4.v1"
    assert payload["task"] == "violence"
    assert payload["success"] is True
    assert payload["model_id"] == "MODEL-VIOLENCE-V11"
    assert payload["runtime"] == "torchscript"
    assert payload["detections"] == [{"label": "violence", "confidence": 0.91}]
    assert payload["people_count_sampled"] is True
    assert payload["people_count"] == 3
    assert payload["auxiliary"]
    assert payload["auxiliary"][0]["task"] == "people_count"
    assert payload["auxiliary"][0]["metadata"]["people_count"] == 3


def test_secondary_incident_wins_over_high_confidence_normal_primary(app_module, monkeypatch):
    service = app_module.app.extensions["vigil"]["model_registry_service"]

    monkeypatch.setattr(
        service._adapters["violence"],
        "detect",
        lambda video_path, descriptor: {
            "event": "normal",
            "confidence": 0.99,
            "latency_ms": 10,
            "timestamp": 1710000000.0,
            "score": 0.01,
            "model": descriptor.name,
        },
    )
    monkeypatch.setattr(
        service._adapters["crash"],
        "detect",
        lambda video_path, descriptor: {
            "event": "car_crash",
            "confidence": 0.66,
            "latency_ms": 11,
            "timestamp": 1710000001.0,
            "accident_prob": 0.66,
            "normal_prob": 0.34,
            "model": descriptor.name,
        },
    )

    payload = service.run_camera_inference("unknown-camera.mp4", camera_id="CAM-999")

    assert payload["event"] == "crash"
    assert payload["task"] == "crash"
    assert payload["is_incident"] is True
    assert payload["incident_candidates"][0]["event"] == "crash"


def test_violence_incident_runs_people_count_for_custom_camera(app_module, monkeypatch):
    service = app_module.app.extensions["vigil"]["model_registry_service"]
    service._people_sample_counters.clear()

    monkeypatch.setattr(
        service._adapters["violence"],
        "detect",
        lambda video_path, descriptor: {
            "event": "violence",
            "confidence": 0.93,
            "latency_ms": 10,
            "timestamp": 1710000000.0,
            "score": 0.93,
            "model": descriptor.name,
        },
    )
    monkeypatch.setattr(
        service._adapters["crash"],
        "detect",
        lambda video_path, descriptor: {
            "event": "normal",
            "confidence": 0.99,
            "latency_ms": 11,
            "timestamp": 1710000001.0,
            "accident_prob": 0.01,
            "normal_prob": 0.99,
            "model": descriptor.name,
        },
    )
    monkeypatch.setattr(
        service._adapters["people_count"],
        "detect",
        lambda video_path, descriptor: {
            "count": 5,
            "peak_count": 6,
            "confidence": 0.84,
            "sampled_frames": 4,
            "processed_frames": 8,
            "frame_stride": 2,
            "latency_ms": 7,
            "timestamp": 1710000002.0,
            "model": descriptor.name,
        },
    )

    payload = service.run_camera_inference("custom-violence.mp4", camera_id="CAM-CUSTOM")

    assert payload["event"] == "violence"
    assert payload["is_incident"] is True
    assert payload["people_count_sampled"] is True
    assert payload["people_count"] == 5
    assert payload["people_peak_count"] == 6


def test_process_video_does_not_turn_normal_confidence_into_incident(app_module, monkeypatch):
    from backend.services import incident_service
    from backend.utils.smoothing import _history

    _history.clear()
    monkeypatch.setattr(
        incident_service,
        "run_inference",
        lambda video_path, camera_id=None, **_kwargs: {
            "event": "normal",
            "task": "violence",
            "confidence": 0.97,
            "threshold": 0.315,
            "metadata": {"score": 0.03},
            "latency_ms": 9,
            "timestamp": 1710000002.0,
            "model": "unit-test-model",
            "success": True,
            "is_incident": False,
            "incident_candidates": [],
        },
    )

    payload = incident_service.process_video("CAM-TEST", "normal.mp4", update_state=False)

    assert payload["event"] == "normal"
    assert payload["confidence"] == 0.97
    assert payload["smoothed_confidence"] == 0.03
    assert payload["is_incident"] is False


def test_customer_local_startup_fails_when_enabled_model_artifact_is_missing(tmp_path, monkeypatch):
    db_path = tmp_path / "customer-phase4.db"
    missing_model = tmp_path / "missing-violence-model.pt"

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VIGIL_MODE", "customer_local")
    monkeypatch.setenv("AUTH_SECRET_KEY", "customer-local-secret-123")
    monkeypatch.setenv("FAST_BOOT", "1")
    monkeypatch.setenv("UNIT_TEST", "1")
    monkeypatch.setenv("DB_AUTO_CREATE", "1")
    monkeypatch.setenv("DISABLE_SIMULATOR", "1")
    monkeypatch.setenv("VIOLENCE_MODEL_TS", str(missing_model))
    monkeypatch.setenv("VIOLENCE_EXPORT_CONFIG", str(tmp_path / "violence-config.json"))

    _clear_backend_modules()

    try:
        importlib.import_module("backend.app")
    except RuntimeError as exc:
        assert "Enabled model artifacts failed validation" in str(exc)
        assert "violence" in str(exc)
    else:
        raise AssertionError("backend.app should fail fast when an enabled customer_local model artifact is missing")


def test_retrain_endpoint_is_honestly_disabled_for_pilot_runtime(client, admin_token):
    response = client.post("/api/retrain", json={}, headers=auth_headers(admin_token))
    assert response.status_code == 501
    payload = response.get_json()
    assert payload["code"] == "retrain_unsupported"
    assert "not available in the pilot runtime" in payload["message"].lower()
