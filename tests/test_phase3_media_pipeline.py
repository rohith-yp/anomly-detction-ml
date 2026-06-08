from __future__ import annotations

import io
import subprocess
import time
from pathlib import Path

import pytest

from tests.test_app_security import auth_headers


def _configure_media_dirs(app_module, monkeypatch, tmp_path: Path):
    service = app_module.app.extensions["vigil"]["camera_service"]
    media_root = tmp_path / "media"
    uploads_dir = media_root / "uploads"
    live_dir = media_root / "live"
    incidents_dir = media_root / "incidents"
    video_dir = tmp_path / "Videos"

    for path in (media_root, uploads_dir, live_dir, incidents_dir, video_dir):
        path.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(service, "media_root", media_root)
    monkeypatch.setattr(service, "uploads_dir", uploads_dir)
    monkeypatch.setattr(service, "live_dir", live_dir)
    monkeypatch.setattr(service, "incidents_dir", incidents_dir)
    monkeypatch.setattr(service, "video_dir", video_dir)
    monkeypatch.setattr(service, "legacy_video_dir", video_dir)
    monkeypatch.setattr(app_module, "VIDEO_DIR", video_dir)
    monkeypatch.setitem(app_module.app.extensions, "video_dir", video_dir)
    service.ensure_media_dirs()
    return service, media_root, video_dir


def _create_test_video(path: Path, *, duration: int = 4) -> None:
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=640x360:rate=15",
        "-t",
        str(duration),
        "-pix_fmt",
        "yuv420p",
        str(path),
    ]
    subprocess.run(command, check=True, timeout=60)


def _wait_until(predicate, *, timeout: float = 20.0, interval: float = 0.5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    return None


def test_camera_and_source_crud_surfaces(client, admin_token):
    create_camera = client.post(
        "/api/cameras",
        json={"id": "CAM-701", "name": "North Lobby", "location": "HQ / North Lobby"},
        headers=auth_headers(admin_token),
    )
    assert create_camera.status_code == 201, create_camera.get_json()

    create_source = client.post(
        "/api/sources",
        json={
            "camera_id": "CAM-701",
            "label": "Synthetic Webcam",
            "kind": "webcam",
            "uri": "lavfi:testsrc2=size=640x360:rate=15",
            "enabled": True,
            "is_primary": True,
        },
        headers=auth_headers(admin_token),
    )
    assert create_source.status_code == 201, create_source.get_json()
    source = create_source.get_json()

    list_sources = client.get("/api/sources?camera_id=CAM-701", headers=auth_headers(admin_token))
    assert list_sources.status_code == 200
    assert any(item["id"] == source["id"] for item in list_sources.get_json())

    disable_source = client.post(f"/api/sources/{source['id']}/disable", json={}, headers=auth_headers(admin_token))
    assert disable_source.status_code == 200
    assert disable_source.get_json()["enabled"] is False


def test_webcam_source_start_creates_hls_manifest(client, admin_token, app_module, monkeypatch, tmp_path):
    service, media_root, _ = _configure_media_dirs(app_module, monkeypatch, tmp_path)

    create_source = client.post(
        "/api/sources",
        json={
            "camera_id": "CAM-042",
            "label": "Synthetic Webcam",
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

    started_source = _wait_until(
        lambda: service.get_source(source_id) if (service.get_source(source_id) or {}).get("state") == "running" else None,
        timeout=20.0,
    )
    assert started_source is not None
    manifest_path = media_root / started_source["hls_manifest_path"]
    assert manifest_path.exists()

    live_response = client.get("/api/streams/CAM-042/live", headers=auth_headers(admin_token))
    assert live_response.status_code == 200
    live_payload = live_response.get_json()
    assert live_payload["status"] == "ready"
    assert live_payload["stream_url"].endswith(".m3u8")

    client.post(f"/api/sources/{source_id}/stop", json={}, headers=auth_headers(admin_token))


def test_rtsp_source_reports_degraded_and_restart_attempts(client, admin_token, app_module, monkeypatch, tmp_path):
    service, _, _ = _configure_media_dirs(app_module, monkeypatch, tmp_path)

    import backend.services.camera_source_service as camera_source_service_module

    monkeypatch.setattr(camera_source_service_module, "LIVE_STARTUP_GRACE_SECONDS", 1)
    monkeypatch.setattr(camera_source_service_module, "LIVE_RESTART_BACKOFF_SECONDS", 1)
    monkeypatch.setattr(camera_source_service_module, "LIVE_RESTART_BACKOFF_MAX_SECONDS", 1)
    monkeypatch.setattr(camera_source_service_module, "LIVE_RESTART_LIMIT", 1)

    create_source = client.post(
        "/api/sources",
        json={
            "camera_id": "CAM-128",
            "label": "Broken RTSP",
            "kind": "rtsp",
            "uri": "rtsp://127.0.0.1:65530/unavailable",
            "enabled": True,
            "is_primary": True,
        },
        headers=auth_headers(admin_token),
    )
    assert create_source.status_code == 201, create_source.get_json()
    source_id = create_source.get_json()["id"]

    start_response = client.post(f"/api/sources/{source_id}/start", json={}, headers=auth_headers(admin_token))
    assert start_response.status_code == 200, start_response.get_json()

    degraded_source = _wait_until(
        lambda: service.get_source(source_id)
        if (service.get_source(source_id) or {}).get("restart_count", 0) >= 1
        else None,
        timeout=12.0,
    )
    assert degraded_source is not None
    assert degraded_source["error_count"] >= 1
    assert degraded_source["restart_count"] >= 1
    assert degraded_source["degraded"] is True or degraded_source["state"] in {"degraded", "error"}
    assert degraded_source["last_error"]


def test_upload_processing_creates_incident_evidence(client, admin_token, app_module, monkeypatch, tmp_path):
    service, media_root, video_dir = _configure_media_dirs(app_module, monkeypatch, tmp_path)
    sample_video = video_dir / "upload-sample.mp4"
    _create_test_video(sample_video)

    monkeypatch.setitem(
        app_module.app.extensions["vigil"],
        "process_video",
        lambda camera_id, video_path: {
            "success": True,
            "event": "violence",
            "confidence": 0.98,
            # Real process_video always reports the gated incident decision; the
            # route trusts is_incident / incident_candidates rather than
            # fabricating an incident from the headline.
            "is_incident": True,
            "model": "unit-test-model",
            "timestamp": time.time(),
            "latency_ms": 12,
            "people_count": 4,
            "people_peak_count": 5,
            "people_confidence": 0.87,
        },
    )

    with sample_video.open("rb") as handle:
        response = client.post(
            "/api/uploads/process",
            data={
                "camera_id": "CAM-195",
                "persist_incident": "true",
                "file": (io.BytesIO(handle.read()), sample_video.name),
            },
            headers=auth_headers(admin_token),
            content_type="multipart/form-data",
        )

    assert response.status_code == 200, response.get_json()
    payload = response.get_json()
    incident = payload["incident"]
    assert incident
    # Peak is now the headline (per the audit fix; avg under-counts).
    assert incident["people_count"] == 5
    assert incident["people_peak_count"] == 5
    assert incident["people_confidence"] == 0.87
    assert "5 people" in incident["description"]
    assert incident["evidence_clip_url"]
    assert incident["thumbnail_url"]

    clip_artifact = next(item for item in incident["artifacts"] if item["artifact_kind"] == "clip")
    thumbnail_artifact = next(item for item in incident["artifacts"] if item["artifact_kind"] == "thumbnail")

    clip_path = media_root / clip_artifact["storage_path"]
    thumbnail_path = media_root / thumbnail_artifact["storage_path"]
    assert clip_path.exists()
    assert thumbnail_path.exists()

    ffprobe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "default=noprint_wrappers=1",
            str(clip_path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert "codec_type=video" in ffprobe.stdout

    clip_response = client.get(clip_artifact["public_url"], headers=auth_headers(admin_token))
    thumbnail_response = client.get(thumbnail_artifact["public_url"], headers=auth_headers(admin_token))
    assert clip_response.status_code == 200
    assert thumbnail_response.status_code == 200
