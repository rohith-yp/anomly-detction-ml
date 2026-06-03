from __future__ import annotations

from pathlib import Path

from backend.services.incident_storage import add_incident
from tests.test_app_security import auth_headers


def _configure_bundled_video_repo(app_module, monkeypatch, tmp_path: Path):
    service = app_module.app.extensions["vigil"]["camera_service"]
    project_root = tmp_path / "repo"
    bundled_root = project_root / "backend" / "data" / "retraining" / "true_positives"
    video_dir = project_root / "Videos"
    media_root = tmp_path / "media"
    uploads_dir = media_root / "uploads"
    live_dir = media_root / "live"
    incidents_dir = media_root / "incidents"

    bundled_root.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    live_dir.mkdir(parents=True, exist_ok=True)
    incidents_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(service, "project_root", project_root)
    monkeypatch.setattr(service, "bundled_video_root", bundled_root)
    monkeypatch.setattr(service, "video_dir", video_dir)
    monkeypatch.setattr(service, "legacy_video_dir", video_dir)
    monkeypatch.setattr(service, "media_root", media_root)
    monkeypatch.setattr(service, "uploads_dir", uploads_dir)
    monkeypatch.setattr(service, "live_dir", live_dir)
    monkeypatch.setattr(service, "incidents_dir", incidents_dir)

    return service, bundled_root


def test_sync_bundled_video_sources_promotes_repo_videos_to_camera_sources(app_module, monkeypatch, tmp_path):
    service, bundled_root = _configure_bundled_video_repo(app_module, monkeypatch, tmp_path)
    (bundled_root / "violence_demo.MP4").write_bytes(b"violence-video")
    (bundled_root / "crash_demo.mp4").write_bytes(b"crash-video")

    summary = service.sync_bundled_video_sources(limit=2)

    assert summary["videos_found"] == 2
    assert summary["assigned"] == 2
    assert "CAM-042" in summary["camera_ids"]
    assert "CAM-283" in summary["camera_ids"]

    violence_camera = service.get_camera("CAM-042")
    crash_camera = service.get_camera("CAM-283")
    assert violence_camera is not None
    assert crash_camera is not None

    assert violence_camera["source_kind"] == "upload_mp4"
    assert violence_camera["status"] == "online"
    assert violence_camera["stream_url"].endswith("violence/violence_demo.MP4")
    assert service.resolve_served_media("violence/violence_demo.MP4") is not None

    assert crash_camera["source_kind"] == "upload_mp4"
    assert crash_camera["status"] == "online"
    assert crash_camera["stream_url"].endswith("crash/crash_demo.mp4")
    assert service.resolve_served_media("crash/crash_demo.mp4") is not None


def test_sync_bundled_video_sources_materializes_missing_incident_media_paths(app_module, monkeypatch, tmp_path):
    service, bundled_root = _configure_bundled_video_repo(app_module, monkeypatch, tmp_path)
    (bundled_root / "violence_demo.MP4").write_bytes(b"violence-video")

    add_incident("CAM-042", "violence", 0.95, "violence/legacy-demo.mp4", "test-model")

    service.sync_bundled_video_sources(limit=1)

    resolved = service.resolve_served_media("violence/legacy-demo.mp4")
    assert resolved is not None
    assert resolved.read_bytes() == b"violence-video"


def test_upload_mp4_runtime_uses_non_looping_input_args(app_module, monkeypatch, tmp_path):
    service, bundled_root = _configure_bundled_video_repo(app_module, monkeypatch, tmp_path)
    sample_video = bundled_root / "violence_demo.MP4"
    sample_video.write_bytes(b"violence-video")

    service.sync_bundled_video_sources(limit=1)
    camera = service.get_camera("CAM-042")
    assert camera is not None
    source = service.get_source(camera["active_source_id"])
    assert source is not None

    input_args = service._build_input_args(source)
    assert input_args[:2] == ["-re", "-i"]
    assert "-stream_loop" not in input_args


def test_recorded_detection_endpoint_processes_seeded_repo_video(client, admin_token, app_module, monkeypatch, tmp_path):
    service, bundled_root = _configure_bundled_video_repo(app_module, monkeypatch, tmp_path)
    sample_video = bundled_root / "violence_demo.MP4"
    sample_video.write_bytes(b"violence-video")
    service.sync_bundled_video_sources(limit=1)

    camera = service.get_camera("CAM-042")
    assert camera is not None
    source_id = camera["active_source_id"]

    monkeypatch.setitem(
        app_module.app.extensions["vigil"],
        "process_video",
        lambda camera_id, video_path: {
            "success": True,
            "event": "violence",
            "task": "violence",
            "confidence": 0.97,
            "threshold": 0.3,
            "is_incident": True,
            "model": "test-model",
            "model_name": "test-model",
            "model_id": "MODEL-VIOLENCE-V11",
            "runtime": "unit-test",
            "health_state": "loaded",
            "camera_id": camera_id,
            "video_path": video_path,
        },
    )

    response = client.post(
        f"/api/sources/{source_id}/detect",
        json={},
        headers=auth_headers(admin_token),
    )

    assert response.status_code == 200, response.get_json()
    payload = response.get_json()
    assert payload["status"] == "processed"
    assert payload["source"]["id"] == source_id
    assert payload["video_path"].endswith("violence_demo.MP4")
    assert payload["incident"]["source_id"] == source_id
    assert payload["incident"]["type"] == "violence"

    stream_response = client.get("/api/streams/CAM-042/live", headers=auth_headers(admin_token))
    assert stream_response.status_code == 200
    stream_payload = stream_response.get_json()
    assert stream_payload["playback"] == "file"
    assert stream_payload["stream_url"].endswith("violence/violence_demo.MP4")
