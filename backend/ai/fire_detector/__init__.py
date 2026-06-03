"""Fire detection service wrapper."""

from backend.ai.fire_detector.yolov8 import (
    DEFAULT_THRESHOLD,
    detect_fire,
    load_fire_model,
    model_path,
)

__all__ = [
    "DEFAULT_THRESHOLD",
    "detect_fire",
    "load_fire_model",
    "model_path",
]
