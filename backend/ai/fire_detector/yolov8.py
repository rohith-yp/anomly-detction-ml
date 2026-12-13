"""YOLOv8-based fire detector.

Wraps a single-class (label=fire) Ultralytics YOLO detector and produces the
event-shaped payload the rest of the model registry consumes. The detector
samples a handful of frames per clip; if any frame yields a detection with
confidence at or above the threshold, the clip is reported as a fire incident
with the peak confidence as the score.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import cv2
import torch
from torch.nn.modules.container import Sequential
from ultralytics import YOLO
from ultralytics.nn.tasks import DetectionModel

try:
    from torch.serialization import add_safe_globals
except ImportError:  # mixed/older torch without the safe-unpickler API
    add_safe_globals = None

# Newer YOLO checkpoints (>= 8.4) embed DetectionModel objects that PyTorch
# 2.6+'s weights_only=True refuses to deserialize. The people_counter does the
# same dance; we mirror it here so the fire weights load on the same runtime.
# add_safe_globals is absent on older torch builds; _safe_load below forces
# weights_only=False there, so skipping the allowlist is safe.
if add_safe_globals is not None:
    add_safe_globals([DetectionModel, Sequential])
_torch_load = torch.load


def _safe_load(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _torch_load(*args, **kwargs)


torch.load = _safe_load

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_FIRE_PATH = _PROJECT_ROOT / "backend" / "models" / "fire_detector_yolo.pt"

DEFAULT_THRESHOLD = 0.40
DEFAULT_IMG_SIZE = 640
DEFAULT_MAX_FRAMES = 6
DEFAULT_FRAME_STRIDE = 4
FIRE_CLASS_IDS = (0,)


def model_path() -> Path:
    configured = Path(os.getenv("FIRE_MODEL_PATH", str(_DEFAULT_FIRE_PATH)))
    return configured.resolve()


_yolo_model: YOLO | None = None


def load_fire_model() -> YOLO:
    global _yolo_model
    if _yolo_model is None:
        path = model_path()
        if not path.exists():
            raise FileNotFoundError(f"Fire model not found: {path}")
        _yolo_model = YOLO(str(path))
    return _yolo_model


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return max(1, int(raw.strip()))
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


def detect_fire(video_path: str) -> dict[str, Any]:
    started = time.time()
    threshold = _env_float("FIRE_THRESHOLD", DEFAULT_THRESHOLD)
    img_size = _env_int("FIRE_IMG_SIZE", DEFAULT_IMG_SIZE)
    max_frames = _env_int("FIRE_MAX_FRAMES", DEFAULT_MAX_FRAMES)
    frame_stride = _env_int("FIRE_FRAME_STRIDE", DEFAULT_FRAME_STRIDE)

    try:
        model = load_fire_model()
    except Exception as exc:
        return {
            "event": "error",
            "confidence": 0.0,
            "score": 0.0,
            "threshold": round(threshold, 3),
            "model": "fire_yolo:unavailable",
            "latency_ms": int((time.time() - started) * 1000),
            "timestamp": time.time(),
            "error": str(exc),
        }

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return {
            "event": "error",
            "confidence": 0.0,
            "score": 0.0,
            "threshold": round(threshold, 3),
            "model": f"fire_yolo:{model_path().name}",
            "latency_ms": int((time.time() - started) * 1000),
            "timestamp": time.time(),
            "error": f"Cannot open video: {video_path}",
        }

    sampled = 0
    peak_conf = 0.0
    peak_box_count = 0
    frame_index = 0
    raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    fps = raw_fps if 0.1 < raw_fps <= 240.0 else 25.0
    frame_width = 0
    frame_height = 0
    tracked_frames: list[dict[str, Any]] = []
    suspicious_floor = max(0.25, threshold * 0.65)
    try:
        while sampled < max_frames:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if frame_index % frame_stride == 0:
                h, w = frame.shape[:2]
                frame_height = int(h)
                frame_width = int(w)
                pos_ms = float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0)
                time_s = round(pos_ms / 1000.0, 3) if pos_ms > 0 else round(frame_index / fps, 3)
                results = model.predict(
                    frame,
                    verbose=False,
                    imgsz=img_size,
                    conf=max(0.05, threshold * 0.5),
                    classes=list(FIRE_CLASS_IDS),
                )
                frame_objects: list[dict[str, Any]] = []
                if results:
                    boxes = results[0].boxes
                    if boxes is not None and len(boxes) > 0:
                        confs = boxes.conf.detach().cpu().tolist()
                        xyxy = boxes.xyxy.detach().cpu().tolist() if boxes.xyxy is not None else []
                        frame_peak = max(confs) if confs else 0.0
                        if frame_peak > peak_conf:
                            peak_conf = frame_peak
                            peak_box_count = len(confs)
                        fw = max(float(frame_width), 1.0)
                        fh = max(float(frame_height), 1.0)
                        for idx, conf in enumerate(confs):
                            c = float(conf)
                            if c < suspicious_floor or idx >= len(xyxy):
                                continue
                            x1, y1, x2, y2 = [float(v) for v in xyxy[idx]]
                            frame_objects.append(
                                {
                                    "track_id": 900 + idx + 1,
                                    "class_id": int(FIRE_CLASS_IDS[0]),
                                    "label": "fire",
                                    "confidence": round(c, 4),
                                    "severity": "high" if c >= threshold else "suspicious",
                                    "bbox": [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
                                    "bbox_norm": [
                                        round(max(0.0, min(1.0, x1 / fw)), 4),
                                        round(max(0.0, min(1.0, y1 / fh)), 4),
                                        round(max(0.0, min(1.0, x2 / fw)), 4),
                                        round(max(0.0, min(1.0, y2 / fh)), 4),
                                    ],
                                }
                            )
                tracked_frames.append(
                    {
                        "frame_index": frame_index,
                        "time_s": time_s,
                        "width": frame_width,
                        "height": frame_height,
                        "objects": frame_objects,
                    }
                )
                sampled += 1
            frame_index += 1
    finally:
        cap.release()

    event = "fire" if peak_conf >= threshold else "normal"
    confidence = peak_conf if event == "fire" else (1.0 - peak_conf)

    return {
        "event": event,
        "confidence": round(float(confidence), 3),
        "score": round(float(peak_conf), 3),
        "threshold": round(float(threshold), 3),
        "model": f"fire_yolo:{model_path().name}",
        "latency_ms": int((time.time() - started) * 1000),
        "timestamp": time.time(),
        "sampled_frames": sampled,
        "peak_box_count": int(peak_box_count),
        "frame_width": frame_width,
        "frame_height": frame_height,
        "frames": tracked_frames,
        "latest_objects": tracked_frames[-1]["objects"] if tracked_frames else [],
    }
