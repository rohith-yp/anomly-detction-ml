from __future__ import annotations

from pathlib import Path

import pytest

from backend.ai.people_counter.yolov8 import track_video_objects
from tests.test_app_security import auth_headers


@pytest.fixture(autouse=True)
def _force_demo_mode(monkeypatch):
    monkeypatch.setenv("VIGIL_MODE", "demo_local")


def test_track_video_objects_returns_normalized_boxes_and_track_ids():
    sample_video = Path(__file__).resolve().parents[1] / "backend" / "media" / "violence" / "HVSv9sgz2ZI_1.mp4"
    assert sample_video.exists(), "Bundled demo video is required for tracking test"

    result = track_video_objects(str(sample_video), max_frames=6)
    assert result["available"] is True
    assert result["width"] > 0
    assert result["height"] > 0
    assert result["duration_s"] > 0
    assert len(result["frames"]) == 6

    all_objects = [obj for frame in result["frames"] for obj in frame["objects"]]
    assert len(all_objects) > 0

    first = all_objects[0]
    assert isinstance(first["track_id"], int)
    assert first["label"] in {"person", "car", "motorcycle", "bus", "truck"}
    assert 0.0 <= first["confidence"] <= 1.0
    assert first["severity"] == "normal"
    assert len(first["bbox"]) == 4
    assert len(first["bbox_norm"]) == 4
    nx1, ny1, nx2, ny2 = first["bbox_norm"]
    assert 0.0 <= nx1 <= nx2 <= 1.0
    assert 0.0 <= ny1 <= ny2 <= 1.0


def test_live_status_and_cameras_remain_backward_compatible(client, admin_token):
    live_res = client.get("/api/live-status", headers=auth_headers(admin_token))
    assert live_res.status_code == 200
    live_payload = live_res.get_json()
    assert isinstance(live_payload, dict)
    cameras = live_payload["cameras"]
    assert isinstance(cameras, list)
    assert len(cameras) > 0
    for item in cameras:
        assert "camera_id" in item
        assert "status" in item
        assert "event" in item
        assert "confidence" in item

    cams_res = client.get("/api/cameras", headers=auth_headers(admin_token))
    assert cams_res.status_code == 200
    cams_payload = cams_res.get_json()
    assert isinstance(cams_payload, list)
    assert len(cams_payload) > 0
    assert "id" in cams_payload[0]
