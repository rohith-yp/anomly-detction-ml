from __future__ import annotations

import os
from pathlib import Path


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw.strip())
    except (TypeError, ValueError):
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"

# Camera type groupings for detector routing and seeded demo metadata.
VIOLENCE_CAMERAS = [
    "CAM-042",
    "CAM-128",
    "CAM-089",
    "CAM-156",
]
CRASH_CAMERAS = [
    "CAM-283",
    "CAM-074",
    "CAM-195",
    "CAM-267",
]
PEOPLE_COUNT_CAMERAS = VIOLENCE_CAMERAS

# Externalized thresholds for tunability.
VIOLENCE_THRESHOLD = _env_float("VIOLENCE_THRESHOLD", 0.315)
ACCIDENT_THRESHOLD = _env_float("ACCIDENT_THRESHOLD", 0.30)
FIRE_THRESHOLD = _env_float("FIRE_THRESHOLD", 0.55)
SMOOTHING_WINDOW = _env_int("SMOOTHING_WINDOW", 5)

# Default cameras aligned to the six recorded demo streams we actively ship.
DEFAULT_CAMERAS = [
    "CAM-042",
    "CAM-128",
    "CAM-089",
    "CAM-283",
    "CAM-074",
    "CAM-195",
]

# Model identification.
MODEL_NAME = "Vigil-Violence-V6-TorchScript"

MODEL_PATHS = {
    "violence_ts": "backend/models/violence_detector_v6_ts.pt",
    "violence_config": "backend/models/violence_detector_v6_config.json",
    "crash_lstm": "backend/ai/crash_detector/mobilenetv2_lstm_finetuned.pt",
    "people_counter": "backend/models/yolov8n.pt",
    "fire": "backend/models/fire_detector.onnx",
    # Backward-compatible alias for older callers.
    "mobilenet_clip": "backend/models/violence_detector_v6_ts.pt",
}

# Phase 3 media storage: one stable local root with separated areas for uploads,
# live HLS cache, and incident evidence artifacts.
MEDIA_ROOT = Path(os.getenv("VIGIL_MEDIA_ROOT", str(BACKEND_ROOT / "media"))).resolve()
MEDIA_UPLOADS_DIR = MEDIA_ROOT / "uploads"
MEDIA_LIVE_DIR = MEDIA_ROOT / "live"
MEDIA_INCIDENTS_DIR = MEDIA_ROOT / "incidents"

# HLS / source runtime knobs.
HLS_SEGMENT_SECONDS = _env_int("HLS_SEGMENT_SECONDS", 2)
HLS_PLAYLIST_LENGTH = _env_int("HLS_PLAYLIST_LENGTH", 6)
LIVE_STALL_SECONDS = _env_int("LIVE_STALL_SECONDS", 12)
LIVE_STARTUP_GRACE_SECONDS = _env_int("LIVE_STARTUP_GRACE_SECONDS", 10)
LIVE_RESTART_LIMIT = _env_int("LIVE_RESTART_LIMIT", 3)
LIVE_RESTART_BACKOFF_SECONDS = _env_int("LIVE_RESTART_BACKOFF_SECONDS", 2)
LIVE_RESTART_BACKOFF_MAX_SECONDS = _env_int("LIVE_RESTART_BACKOFF_MAX_SECONDS", 20)
LIVE_SIMULATOR_FRAME_RATE = _env_int("LIVE_SIMULATOR_FRAME_RATE", 15)
LIVE_SIMULATOR_WIDTH = _env_int("LIVE_SIMULATOR_WIDTH", 1280)
LIVE_SIMULATOR_HEIGHT = _env_int("LIVE_SIMULATOR_HEIGHT", 720)

# Phase 4 detector orchestration and tuning knobs.
CRASH_SAMPLE_FRAMES = _env_int("CRASH_SAMPLE_FRAMES", 16)
CRASH_INPUT_SIZE = _env_int("CRASH_INPUT_SIZE", 224)
PEOPLE_COUNT_SAMPLE_EVERY = max(1, _env_int("PEOPLE_COUNT_SAMPLE_EVERY", 3))
PEOPLE_COUNT_MAX_FRAMES = max(1, _env_int("PEOPLE_COUNT_MAX_FRAMES", 8))
PEOPLE_COUNT_FRAME_STRIDE = max(1, _env_int("PEOPLE_COUNT_FRAME_STRIDE", 2))
ENABLE_FIRE_MODEL = _env_bool("ENABLE_FIRE_MODEL", False)
FIRE_MODEL_RUNTIME = (os.getenv("FIRE_MODEL_RUNTIME") or "onnx").strip().lower() or "onnx"
LIVE_FIRE_INFERENCE_INTERVAL_SECONDS = max(1, _env_int("LIVE_FIRE_INFERENCE_INTERVAL_SECONDS", 6))
LIVE_FIRE_INCIDENT_COOLDOWN_SECONDS = max(1, _env_int("LIVE_FIRE_INCIDENT_COOLDOWN_SECONDS", 40))

# Evidence capture / retention knobs.
INCIDENT_EVIDENCE_CLIP_SECONDS = _env_int("INCIDENT_EVIDENCE_CLIP_SECONDS", 8)
INCIDENT_EVIDENCE_THUMBNAIL_AT_SECONDS = _env_float("INCIDENT_EVIDENCE_THUMBNAIL_AT_SECONDS", 1.0)
MEDIA_UPLOAD_RETENTION_DAYS = _env_int("MEDIA_UPLOAD_RETENTION_DAYS", 30)
MEDIA_LIVE_RETENTION_HOURS = _env_int("MEDIA_LIVE_RETENTION_HOURS", 12)
MEDIA_INCIDENT_RETENTION_DAYS = _env_int("MEDIA_INCIDENT_RETENTION_DAYS", 180)

BENCHMARKS_DIR = PROJECT_ROOT / "docs" / "benchmarks"

DATA_PATHS = {
    "demo_video": "demo.mp4",
}
