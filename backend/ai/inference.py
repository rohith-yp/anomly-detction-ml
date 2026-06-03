"""Unified phase-4 detector orchestration entrypoint."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from flask import current_app, has_app_context

from backend.ai.model_registry_service import ModelRegistryService
from backend.runtime_profiles import resolve_runtime_mode


def _bool_env(name: str) -> bool:
    return (os.getenv(name) or "").strip().lower() in {"1", "true", "yes", "on"}


@lru_cache(maxsize=1)
def _default_model_registry_service() -> ModelRegistryService:
    project_root = Path(__file__).resolve().parents[2]
    return ModelRegistryService(
        project_root=project_root,
        runtime_mode=resolve_runtime_mode(default="customer_local"),
        fast_boot=_bool_env("FAST_BOOT"),
        unit_test=_bool_env("UNIT_TEST"),
    )


def model_registry_service() -> ModelRegistryService:
    if has_app_context():
        state = current_app.extensions.get("vigil", {})
        service = state.get("model_registry_service")
        if isinstance(service, ModelRegistryService):
            return service
    return _default_model_registry_service()


def run_inference(
    video_path: str,
    camera_id: str | None = None,
    *,
    skip_auxiliary: bool = False,
    only_task: str | None = None,
) -> dict:
    """Route inference through the phase-4 model registry service."""
    return model_registry_service().run_camera_inference(
        video_path,
        camera_id=camera_id,
        skip_auxiliary=skip_auxiliary,
        only_task=only_task,
    )

