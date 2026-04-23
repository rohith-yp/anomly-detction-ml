from __future__ import annotations

from pathlib import Path

from flask import current_app


def vigil_state() -> dict:
    state = current_app.extensions.get("vigil")
    if not isinstance(state, dict):
        raise RuntimeError("VIGIL app state is not configured.")
    return state


def runtime_mode() -> str:
    return str(vigil_state()["runtime_mode"])


def runtime_profile():
    return vigil_state()["profile"]


def flag(name: str):
    return vigil_state()["flags"][name]


def camera_service():
    return vigil_state()["camera_service"]


def health_service():
    return vigil_state()["health_service"]


def report_service():
    return vigil_state()["report_service"]


def model_registry_service():
    return vigil_state()["model_registry_service"]


def socketio_instance():
    return vigil_state()["socketio"]


def project_root() -> Path:
    return vigil_state()["project_root"]


def video_dir() -> Path:
    return vigil_state()["video_dir"]


def process_video_fn():
    return vigil_state()["process_video"]


def retrain_model_fn():
    return vigil_state()["retrain_model"]


def simulator():
    return vigil_state().get("simulator")


def set_simulator(value) -> None:
    vigil_state()["simulator"] = value


def metrics_registry():
    return vigil_state()["metrics_registry"]
