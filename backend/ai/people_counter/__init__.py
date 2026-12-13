"""People / vehicle counter package exports."""

from backend.ai.people_counter.yolov8 import (
    detect_people_count,
    detect_vehicle_count,
    load_yolo_model,
    model_path,
    track_video_objects,
)

__all__ = [
    "detect_people_count",
    "detect_vehicle_count",
    "load_yolo_model",
    "model_path",
    "track_video_objects",
]
