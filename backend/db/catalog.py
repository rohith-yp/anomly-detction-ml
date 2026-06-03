from __future__ import annotations

import os
from pathlib import Path

from backend.config import (
    ACCIDENT_THRESHOLD,
    CRASH_CAMERAS,
    DEFAULT_CAMERAS,
    ENABLE_FIRE_MODEL,
    FIRE_MODEL_RUNTIME,
    FIRE_THRESHOLD,
    MODEL_NAME,
    MODEL_PATHS,
    VIOLENCE_CAMERAS,
    VIOLENCE_THRESHOLD,
)


VIOLENCE_MODEL_ID = "MODEL-VIOLENCE-V11"
CRASH_MODEL_ID = "MODEL-CRASH-LSTM"
PEOPLE_COUNTER_MODEL_ID = "MODEL-PEOPLE-COUNTER"
VEHICLE_COUNTER_MODEL_ID = "MODEL-VEHICLE-COUNTER"
FIRE_MODEL_ID = "MODEL-FIRE-YOLOV8"


def camera_display_name(camera_id: str) -> str:
    return str(camera_id).strip() or "Unknown Camera"


def camera_location(camera_id: str) -> str:
    return f"Camera {camera_display_name(camera_id)}"


def simulator_source_id(camera_id: str) -> str:
    normalized = camera_display_name(camera_id).replace(" ", "-")
    return f"SRC-{normalized}-SIMULATOR"


def default_detection_profile(camera_id: str) -> str:
    if camera_id in VIOLENCE_CAMERAS:
        return "violence"
    if camera_id in CRASH_CAMERAS:
        return "crash"
    return "all"


def default_camera_row(camera_id: str) -> dict:
    return {
        "id": camera_id,
        "name": camera_display_name(camera_id),
        "location": camera_location(camera_id),
        "enabled": True,
        "active_source_id": simulator_source_id(camera_id),
        "health_status": "unknown",
        "health_summary": {"origin": "phase1-baseline"},
        "detection_profile": default_detection_profile(camera_id),
    }


def default_stream_source_row(camera_id: str) -> dict:
    return {
        "id": simulator_source_id(camera_id),
        "camera_id": camera_id,
        "label": f"{camera_display_name(camera_id)} Simulator",
        "kind": "simulator",
        "uri": f"simulator://{camera_id}",
        "device_name": None,
        "enabled": True,
        "is_primary": True,
        "state": "idle",
        "restart_count": 0,
        "error_count": 0,
        "last_frame_at": None,
        "last_error": None,
        "degraded": False,
        "hls_manifest_path": None,
        "last_started_at": None,
        "last_stopped_at": None,
        "last_exit_code": None,
    }


def default_camera_ids() -> list[str]:
    return list(DEFAULT_CAMERAS)


def _artifact_setting(env_name: str, default_relative_path: str, root: Path) -> Path:
    configured = (os.getenv(env_name) or "").strip()
    if configured:
        path = Path(configured)
        if not path.is_absolute():
            path = root / path
        return path.resolve()
    return (root / default_relative_path).resolve()


def _stored_path(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")
    except ValueError:
        return str(path.resolve())


def default_model_rows(repo_root: Path | None = None) -> list[dict]:
    root = repo_root or Path(__file__).resolve().parents[2]

    violence_path = _artifact_setting("VIOLENCE_MODEL_TS", MODEL_PATHS["violence_ts"], root)
    crash_path = _artifact_setting("CRASH_MODEL_PATH", MODEL_PATHS["crash_lstm"], root)
    people_counter_path = _artifact_setting("YOLO_WEIGHTS", MODEL_PATHS["people_counter"], root)
    fire_path = _artifact_setting("FIRE_MODEL_PATH", MODEL_PATHS["fire"], root)
    violence_config_path = _artifact_setting("VIOLENCE_EXPORT_CONFIG", MODEL_PATHS["violence_config"], root)

    return [
        {
            "id": VIOLENCE_MODEL_ID,
            "name": MODEL_NAME,
            "task": "violence",
            "runtime": "torchscript",
            "artifact_path": _stored_path(violence_path, root),
            "config_path": _stored_path(violence_config_path, root),
            "threshold": float(VIOLENCE_THRESHOLD),
            "enabled": True,
            "health_state": "loaded" if violence_path.exists() and violence_config_path.exists() else "failed",
            "details": {"origin": "phase4-registry", "primary_detector": True},
        },
        {
            "id": CRASH_MODEL_ID,
            "name": "Vigil-Crash-LSTM",
            "task": "crash",
            "runtime": "pytorch",
            "artifact_path": _stored_path(crash_path, root),
            "config_path": None,
            "threshold": float(ACCIDENT_THRESHOLD),
            "enabled": True,
            "health_state": "loaded" if crash_path.exists() else "failed",
            "details": {"origin": "phase4-registry", "primary_detector": True},
        },
        {
            "id": PEOPLE_COUNTER_MODEL_ID,
            "name": "YOLOv8n-PeopleCounter",
            "task": "people_count",
            "runtime": "ultralytics",
            "artifact_path": _stored_path(people_counter_path, root),
            "config_path": None,
            "threshold": None,
            "enabled": True,
            "health_state": "loaded" if people_counter_path.exists() else "failed",
            "details": {
                "origin": "phase4-registry",
                "primary_detector": False,
                "auxiliary_only": True,
                "sampling_strategy": "non_blocking",
                "classes": ["person"],
            },
        },
        {
            "id": VEHICLE_COUNTER_MODEL_ID,
            "name": "YOLOv8n-VehicleCounter",
            "task": "vehicle_count",
            "runtime": "ultralytics",
            "artifact_path": _stored_path(people_counter_path, root),
            "config_path": None,
            "threshold": None,
            "enabled": True,
            "health_state": "loaded" if people_counter_path.exists() else "failed",
            "details": {
                "origin": "phase4-registry",
                "primary_detector": False,
                "auxiliary_only": True,
                "sampling_strategy": "non_blocking",
                "classes": ["car", "motorcycle", "bus", "truck"],
            },
        },
        {
            "id": FIRE_MODEL_ID,
            "name": "Vigil-Fire-YOLOv8",
            "task": "fire",
            "runtime": FIRE_MODEL_RUNTIME,
            "artifact_path": _stored_path(fire_path, root),
            "config_path": None,
            "threshold": float(FIRE_THRESHOLD),
            "enabled": bool(ENABLE_FIRE_MODEL),
            "health_state": "loaded" if fire_path.exists() else "degraded",
            "details": {
                "origin": "phase4-registry",
                "primary_detector": True,
                "classes": ["fire"],
                "available": fire_path.exists(),
            },
        },
    ]


def model_registry_id_for_incident(event_type: str, model_name: str | None = None) -> str | None:
    event = (event_type or "").strip().lower()
    model = (model_name or "").strip().lower()

    if event == "violence" or "violence" in model:
        return VIOLENCE_MODEL_ID
    if event in {"crash", "traffic"} or "crash" in model or "lstm" in model:
        return CRASH_MODEL_ID
    if event in {"people_count", "people-count"} or "people" in model:
        return PEOPLE_COUNTER_MODEL_ID
    if event in {"vehicle_count", "vehicle-count"} or "vehicle" in model:
        return VEHICLE_COUNTER_MODEL_ID
    if "yolo" in model:
        return PEOPLE_COUNTER_MODEL_ID
    if event == "fire" or "fire" in model:
        return FIRE_MODEL_ID
    return None
