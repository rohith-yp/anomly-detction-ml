"""People counter package exports."""

from backend.ai.people_counter.yolov8 import detect_people_count, load_yolo_model, model_path

__all__ = ["detect_people_count", "load_yolo_model", "model_path"]
