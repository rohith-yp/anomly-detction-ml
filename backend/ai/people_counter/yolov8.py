"""
YOLOv8 Object Counter

Counts a configurable set of COCO classes (people for violence,
vehicles for crashes) using one shared YOLOv8n weight file.

Requires the ultralytics package: pip install ultralytics
"""
import os
import time
from pathlib import Path

import cv2
import torch
from torch.nn.modules.container import Sequential
from ultralytics import YOLO
from ultralytics.nn.tasks import DetectionModel

try:
    from torch.serialization import add_safe_globals
except ImportError:  # mixed/older torch without the safe-unpickler API
    add_safe_globals = None

# PyTorch 2.7+ defaults to weights_only=True in torch.load which breaks legacy YOLOv8 weights.
# add_safe_globals only exists on newer torch builds; older ones default to
# weights_only=False (enforced by _safe_load below), so we skip it when absent.
if add_safe_globals is not None:
    add_safe_globals([DetectionModel, Sequential])
_torch_load = torch.load


def _safe_load(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _torch_load(*args, **kwargs)


torch.load = _safe_load

_DEFAULT_YOLO_PATH = Path(__file__).parent.parent.parent / "models" / "yolov8n.pt"

PERSON_CLASS_IDS = (0,)
# COCO IDs: car=2, motorcycle=3, bus=5, truck=7
VEHICLE_CLASS_IDS = (2, 3, 5, 7)
COCO_LABELS = {0: "person", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


def model_path() -> Path:
    configured = Path(os.getenv("YOLO_WEIGHTS", str(_DEFAULT_YOLO_PATH))).resolve()
    if configured.exists():
        return configured
    fallback = (_DEFAULT_YOLO_PATH.parent / "people_detector_yolov8n.pt").resolve()
    if fallback.exists():
        return fallback
    return configured


_yolo_model = None


def load_yolo_model():
    global _yolo_model
    if _yolo_model is None:
        _yolo_model = YOLO(str(model_path()))
    return _yolo_model


def _iou(box_a, box_b) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    inter_w = max(0.0, inter_x2 - inter_x1)
    inter_h = max(0.0, inter_y2 - inter_y1)
    inter = inter_w * inter_h
    if inter <= 0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    if union <= 0:
        return 0.0
    return inter / union


def _detect_objects(
    video_path: str,
    *,
    class_ids: tuple[int, ...],
    label_for_payload: str,
    max_frames: int | None,
    frame_stride: int | None,
    iou_match: float = 0.4,
) -> dict:
    from backend.config import PEOPLE_COUNT_FRAME_STRIDE, PEOPLE_COUNT_MAX_FRAMES

    model = load_yolo_model()
    cap = cv2.VideoCapture(video_path)
    max_frames = int(max_frames or PEOPLE_COUNT_MAX_FRAMES)
    frame_stride = int(frame_stride or PEOPLE_COUNT_FRAME_STRIDE)
    target_classes = set(int(cid) for cid in class_ids)

    sampled_frames = 0
    processed_frames = 0
    peak_count = 0
    total_frame_count = 0
    confidence_samples: list[float] = []

    # Per-class peaks (so the caller can break down e.g. cars vs trucks).
    per_class_peak: dict[int, int] = {cid: 0 for cid in target_classes}
    # Cross-frame tracking: keep box history per class to estimate unique objects.
    track_state: dict[int, list[dict]] = {cid: [] for cid in target_classes}
    unique_per_class: dict[int, int] = {cid: 0 for cid in target_classes}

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
        xyxy = boxes.xyxy.cpu().numpy() if boxes is not None and boxes.xyxy is not None else []

        per_class_in_frame: dict[int, int] = {cid: 0 for cid in target_classes}
        frame_total = 0
        frame_confidences: list[float] = []

        for idx, cls in enumerate(classes):
            cid = int(cls)
            if cid not in target_classes:
                continue
            confidence = float(confidences[idx]) if idx < len(confidences) else 0.0
            box = tuple(float(v) for v in xyxy[idx]) if idx < len(xyxy) else None
            per_class_in_frame[cid] += 1
            frame_total += 1
            frame_confidences.append(confidence)

            if box is not None:
                history = track_state.setdefault(cid, [])
                matched = False
                for entry in history:
                    if _iou(entry["box"], box) >= iou_match:
                        entry["box"] = box
                        entry["last_seen"] = sampled_frames
                        matched = True
                        break
                if not matched:
                    history.append({"box": box, "last_seen": sampled_frames})
                    unique_per_class[cid] = unique_per_class.get(cid, 0) + 1

        for cid, count in per_class_in_frame.items():
            if count > per_class_peak.get(cid, 0):
                per_class_peak[cid] = count

        peak_count = max(peak_count, frame_total)
        total_frame_count += frame_total
        confidence_samples.extend(frame_confidences)
        sampled_frames += 1
        if sampled_frames >= max_frames:
            break

    cap.release()

    avg_count = int(round(total_frame_count / sampled_frames)) if sampled_frames else 0
    avg_confidence = (
        round(sum(confidence_samples) / len(confidence_samples), 4)
        if confidence_samples
        else 0.0
    )
    latency = int((time.time() - start) * 1000)
    unique_total = sum(unique_per_class.values())

    breakdown = {
        COCO_LABELS.get(cid, str(cid)): {
            "peak": int(per_class_peak.get(cid, 0)),
            "unique": int(unique_per_class.get(cid, 0)),
        }
        for cid in target_classes
    }

    return {
        "label": label_for_payload,
        "count": avg_count,
        "peak_count": peak_count,
        "unique_count": unique_total,
        "confidence": avg_confidence,
        "sampled_frames": sampled_frames,
        "processed_frames": processed_frames,
        "frame_stride": frame_stride,
        "model": model_path().name,
        "latency_ms": latency,
        "timestamp": time.time(),
        "breakdown": breakdown,
    }


def detect_people_count(
    video_path: str,
    *,
    max_frames: int | None = None,
    frame_stride: int | None = None,
) -> dict:
    return _detect_objects(
        video_path,
        class_ids=PERSON_CLASS_IDS,
        label_for_payload="person",
        max_frames=max_frames,
        frame_stride=frame_stride,
    )


def detect_vehicle_count(
    video_path: str,
    *,
    max_frames: int | None = None,
    frame_stride: int | None = None,
) -> dict:
    return _detect_objects(
        video_path,
        class_ids=VEHICLE_CLASS_IDS,
        label_for_payload="vehicle",
        max_frames=max_frames,
        frame_stride=frame_stride,
    )
