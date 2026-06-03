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
# Raised from 0.44 → 0.58 and the smoothing window from 5 → 6 to cut false
# positives on the live webcam demo: at 0.44 a brief motion spike crossing the
# 5-clip average was enough to fire. At 0.58 over a 6-clip (~6s) average the
# scene must be clearly and sustainedly violent. Override per-deploy via the
# VIOLENCE_THRESHOLD / SMOOTHING_WINDOW env vars.
VIOLENCE_THRESHOLD = _env_float("VIOLENCE_THRESHOLD", 0.58)
ACCIDENT_THRESHOLD = _env_float("ACCIDENT_THRESHOLD", 0.30)
FIRE_THRESHOLD = _env_float("FIRE_THRESHOLD", 0.40)
SMOOTHING_WINDOW = _env_int("SMOOTHING_WINDOW", 6)

# Baseline dashboard catalog. Recorded demo media is synced onto a subset of
# these cameras when bundled videos are available.
DEFAULT_CAMERAS = [
    "CAM-042",
    "CAM-128",
    "CAM-089",
    "CAM-156",
    "CAM-283",
    "CAM-074",
    "CAM-195",
    "CAM-267",
    "CAM-341",
    "CAM-412",
    "CAM-523",
    "CAM-604",
]

# Model identification.
MODEL_NAME = "Vigil-Violence-V11"

MODEL_PATHS = {
    "violence_ts": "backend/models/Violence.pt",
    "violence_config": "backend/models/Violence_config.json",
    "crash_lstm": "backend/ai/crash_detector/mobilenetv2_lstm_finetuned.pt",
    "people_counter": "backend/models/yolov8n.pt",
    "fire": "backend/models/fire_detector_yolo.pt",
    # Backward-compatible alias for older callers.
    "mobilenet_clip": "backend/models/Violence.pt",
}

# Phase 3 media storage: one stable local root with separated areas for uploads,
# live HLS cache, and incident evidence artifacts.
MEDIA_ROOT = Path(os.getenv("VIGIL_MEDIA_ROOT", str(BACKEND_ROOT / "media"))).resolve()
MEDIA_UPLOADS_DIR = MEDIA_ROOT / "uploads"
MEDIA_LIVE_DIR = MEDIA_ROOT / "live"
MEDIA_INCIDENTS_DIR = MEDIA_ROOT / "incidents"

# Generated report artifacts (PDF/CSV/JSON). Configurable so production can point
# it at durable storage (e.g. an EFS-backed path under the media mount); the
# default keeps reports beside the code for local dev. Without this, reports
# written to the image's ephemeral filesystem are lost on every container restart.
REPORTS_ROOT = Path(os.getenv("VIGIL_REPORTS_ROOT", str(BACKEND_ROOT / "reports"))).resolve()

# HLS / source runtime knobs.
HLS_SEGMENT_SECONDS = _env_int("HLS_SEGMENT_SECONDS", 1)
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
ENABLE_FIRE_MODEL = _env_bool("ENABLE_FIRE_MODEL", True)
FIRE_MODEL_RUNTIME = (os.getenv("FIRE_MODEL_RUNTIME") or "ultralytics").strip().lower() or "ultralytics"
LIVE_FIRE_INFERENCE_INTERVAL_SECONDS = max(1, _env_int("LIVE_FIRE_INFERENCE_INTERVAL_SECONDS", 6))
LIVE_FIRE_INCIDENT_COOLDOWN_SECONDS = max(1, _env_int("LIVE_FIRE_INCIDENT_COOLDOWN_SECONDS", 40))

# Continuous live inference for violence / crash on running HLS sources.
LIVE_INFERENCE_INTERVAL_SECONDS = max(1, _env_int("LIVE_INFERENCE_INTERVAL_SECONDS", 2))
LIVE_VIOLENCE_INCIDENT_COOLDOWN_SECONDS = max(1, _env_int("LIVE_VIOLENCE_INCIDENT_COOLDOWN_SECONDS", 40))
LIVE_CRASH_INCIDENT_COOLDOWN_SECONDS = max(1, _env_int("LIVE_CRASH_INCIDENT_COOLDOWN_SECONDS", 40))

# Browser-webcam live demo (POST /api/demo/webcam-clip) posts a fresh 1s clip
# every second. Persisting (and building ffmpeg evidence for) an incident on
# every clip both spams the incident list and can wedge the request loop, so we
# throttle persistence to at most one incident per camera per this window. The
# overlay/verdict still updates on every clip — only the DB incident is gated.
LIVE_WEBCAM_INCIDENT_COOLDOWN_SECONDS = max(1, _env_int("LIVE_WEBCAM_INCIDENT_COOLDOWN_SECONDS", 12))

# Evidence capture / retention knobs.
INCIDENT_EVIDENCE_CLIP_SECONDS = _env_int("INCIDENT_EVIDENCE_CLIP_SECONDS", 8)
INCIDENT_EVIDENCE_PRE_SECONDS = _env_int("INCIDENT_EVIDENCE_PRE_SECONDS", 5)
INCIDENT_EVIDENCE_POST_SECONDS = _env_int("INCIDENT_EVIDENCE_POST_SECONDS", 10)
INCIDENT_EVIDENCE_THUMBNAIL_AT_SECONDS = _env_float("INCIDENT_EVIDENCE_THUMBNAIL_AT_SECONDS", 1.0)

# Benchmark JSON consumed by ModelRegistryService.latest_benchmark_report() and
# written by scripts/benchmark_models.py. Lives under backend/data (a real data
# dir) rather than docs/, which is not shipped.
BENCHMARKS_DIR = PROJECT_ROOT / "backend" / "data" / "benchmarks"
