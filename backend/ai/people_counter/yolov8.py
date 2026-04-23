"""
YOLOv8 People Counter Integration

This module loads a YOLOv8 model and counts people in a video.
Requires ultralytics package: pip install ultralytics
"""
import os
import time
from pathlib import Path

import cv2
import torch
from torch.serialization import add_safe_globals
from torch.nn.modules.container import Sequential
from ultralytics import YOLO
from ultralytics.nn.tasks import DetectionModel

# PyTorch 2.7+ defaults to weights_only=True in torch.load which breaks legacy YOLOv8 weights.
# 1) Allowlist known Ultralytics classes.
add_safe_globals([DetectionModel, Sequential])
# 2) Force torch.load to fall back to weights_only=False unless explicitly overridden.
_torch_load = torch.load


def _safe_load(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _torch_load(*args, **kwargs)


torch.load = _safe_load

_DEFAULT_YOLO_PATH = Path(__file__).parent.parent.parent / "models" / "yolov8n.pt"


def model_path() -> Path:
    configured = Path(os.getenv("YOLO_WEIGHTS", str(_DEFAULT_YOLO_PATH))).resolve()
    if configured.exists():
        return configured
    fallback = (_DEFAULT_YOLO_PATH.parent / "people_detector_yolov8n.pt").resolve()
    if fallback.exists():
        return fallback
    return configured

# Global model cache
_yolo_model = None


def load_yolo_model():
    global _yolo_model
    if _yolo_model is None:
        _yolo_model = YOLO(str(model_path()))
    return _yolo_model


def detect_people_count(
    video_path: str,
    *,
    max_frames: int | None = None,
    frame_stride: int | None = None,
) -> dict:
    from backend.config import PEOPLE_COUNT_FRAME_STRIDE, PEOPLE_COUNT_MAX_FRAMES

    model = load_yolo_model()
    cap = cv2.VideoCapture(video_path)
    max_frames = int(max_frames or PEOPLE_COUNT_MAX_FRAMES)
    frame_stride = int(frame_stride or PEOPLE_COUNT_FRAME_STRIDE)

    total_people = 0
    sampled_frames = 0
    processed_frames = 0
    peak_people = 0
    confidence_samples: list[float] = []
    start = time.time()

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        processed_frames += 1
        if (processed_frames - 1) % frame_stride != 0:
            continue

        results = model(frame, verbose=False)
        boxes = results[0].boxes
        classes = boxes.cls.cpu().numpy() if boxes is not None and boxes.cls is not None else []
        confidences = boxes.conf.cpu().numpy() if boxes is not None and boxes.conf is not None else []

        frame_people = 0
        frame_confidences: list[float] = []
        for idx, cls in enumerate(classes):
            if int(cls) != 0:
                continue
            frame_people += 1
            if idx < len(confidences):
                frame_confidences.append(float(confidences[idx]))

        total_people += frame_people
        peak_people = max(peak_people, frame_people)
        confidence_samples.extend(frame_confidences)
        sampled_frames += 1
        if sampled_frames >= max_frames:
            break

    cap.release()

    avg_count = int(round(total_people / sampled_frames)) if sampled_frames else 0
    avg_confidence = (
        round(sum(confidence_samples) / len(confidence_samples), 4)
        if confidence_samples
        else 0.0
    )
    latency = int((time.time() - start) * 1000)
    return {
        "count": avg_count,
        "peak_count": peak_people,
        "confidence": avg_confidence,
        "sampled_frames": sampled_frames,
        "processed_frames": processed_frames,
        "frame_stride": frame_stride,
        "model": model_path().name,
        "latency_ms": latency,
        "timestamp": time.time(),
    }
