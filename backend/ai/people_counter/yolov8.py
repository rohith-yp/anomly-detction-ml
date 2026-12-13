"""
YOLOv8 Object Counter

Counts a configurable set of COCO classes (people for violence,
vehicles for crashes) using one shared YOLOv8n weight file.

Requires the ultralytics package: pip install ultralytics
"""
import os
import threading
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
_track_timeline_cache: dict[tuple, dict] = {}
_track_cache_lock = threading.Lock()
_MAX_TRACK_CACHE_ENTRIES = 32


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


def _match_track_id(
    track_state: dict[int, list[dict]],
    cid: int,
    box: tuple[float, float, float, float],
    sampled_idx: int,
    iou_match: float,
    next_track_id: list[int],
) -> tuple[int, bool]:
    """Match box against per-class history via IoU; return (track_id, is_new)."""
    history = track_state.setdefault(cid, [])
    for entry in history:
        if _iou(entry["box"], box) >= iou_match:
            entry["box"] = box
            entry["last_seen"] = sampled_idx
            return int(entry["track_id"]), False

    track_id = next_track_id[0]
    next_track_id[0] += 1
    history.append({"track_id": track_id, "box": box, "last_seen": sampled_idx})
    return track_id, True


def _build_tracked_object(
    *,
    track_id: int,
    cid: int,
    confidence: float,
    box: tuple[float, float, float, float],
    frame_w: int,
    frame_h: int,
) -> dict:
    x1, y1, x2, y2 = box
    w = max(float(frame_w), 1.0)
    h = max(float(frame_h), 1.0)
    return {
        "track_id": track_id,
        "class_id": cid,
        "label": COCO_LABELS.get(cid, str(cid)),
        "confidence": round(confidence, 4),
        "severity": "normal",
        "bbox": [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
        "bbox_norm": [
            round(max(0.0, min(1.0, x1 / w)), 4),
            round(max(0.0, min(1.0, y1 / h)), 4),
            round(max(0.0, min(1.0, x2 / w)), 4),
            round(max(0.0, min(1.0, y2 / h)), 4),
        ],
    }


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
    raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    fps = raw_fps if raw_fps > 0.1 else 25.0

    sampled_frames = 0
    processed_frames = 0
    peak_count = 0
    total_frame_count = 0
    confidence_samples: list[float] = []
    frame_width = 0
    frame_height = 0
    tracked_frames: list[dict] = []

    # Per-class peaks (so the caller can break down e.g. cars vs trucks).
    per_class_peak: dict[int, int] = {cid: 0 for cid in target_classes}
    # Cross-frame tracking: keep box history per class to estimate unique objects.
    track_state: dict[int, list[dict]] = {cid: [] for cid in target_classes}
    unique_per_class: dict[int, int] = {cid: 0 for cid in target_classes}
    next_track_id = [101]

    start = time.time()

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        processed_frames += 1
        if (processed_frames - 1) % frame_stride != 0:
            continue

        h, w = frame.shape[:2]
        frame_width = int(w)
        frame_height = int(h)
        pos_ms = float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0)
        time_s = round(pos_ms / 1000.0, 3) if pos_ms > 0 else round((processed_frames - 1) / fps, 3)

        results = model(frame, verbose=False)
        boxes = results[0].boxes
        classes = boxes.cls.cpu().numpy() if boxes is not None and boxes.cls is not None else []
        confidences = boxes.conf.cpu().numpy() if boxes is not None and boxes.conf is not None else []
        xyxy = boxes.xyxy.cpu().numpy() if boxes is not None and boxes.xyxy is not None else []

        per_class_in_frame: dict[int, int] = {cid: 0 for cid in target_classes}
        frame_total = 0
        frame_confidences: list[float] = []
        frame_objects: list[dict] = []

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
                track_id, is_new = _match_track_id(
                    track_state, cid, box, sampled_frames, iou_match, next_track_id
                )
                if is_new:
                    unique_per_class[cid] = unique_per_class.get(cid, 0) + 1
                frame_objects.append(
                    _build_tracked_object(
                        track_id=track_id,
                        cid=cid,
                        confidence=confidence,
                        box=box,
                        frame_w=frame_width,
                        frame_h=frame_height,
                    )
                )

        tracked_frames.append(
            {
                "frame_index": processed_frames - 1,
                "time_s": time_s,
                "width": frame_width,
                "height": frame_height,
                "objects": frame_objects,
            }
        )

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
        "frame_width": frame_width,
        "frame_height": frame_height,
        "frames": tracked_frames,
        "latest_objects": tracked_frames[-1]["objects"] if tracked_frames else [],
    }


def track_video_objects(
    video_path: str,
    *,
    class_ids: tuple[int, ...] = PERSON_CLASS_IDS + VEHICLE_CLASS_IDS,
    max_frames: int = 18,
    iou_match: float = 0.4,
    min_confidence: float = 0.25,
) -> dict:
    """Sample evenly across a clip in one batched YOLO pass and return tracked boxes."""
    path_obj = Path(video_path)
    if not path_obj.exists() or not path_obj.is_file():
        return {
            "available": False,
            "width": 0,
            "height": 0,
            "fps": 0.0,
            "duration_s": 0.0,
            "sampled_frames": 0,
            "frames": [],
            "latest_objects": [],
        }

    stat = path_obj.stat()
    cache_key = (
        str(path_obj.resolve()),
        stat.st_mtime_ns,
        stat.st_size,
        tuple(int(c) for c in class_ids),
        int(max_frames),
        round(float(iou_match), 3),
        round(float(min_confidence), 3),
    )
    with _track_cache_lock:
        cached = _track_timeline_cache.get(cache_key)
        if cached is not None:
            return cached

    cap = cv2.VideoCapture(str(path_obj))
    if not cap.isOpened():
        return {
            "available": False,
            "width": 0,
            "height": 0,
            "fps": 0.0,
            "duration_s": 0.0,
            "sampled_frames": 0,
            "frames": [],
            "latest_objects": [],
        }

    target_classes = set(int(cid) for cid in class_ids)
    raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    fps = raw_fps if 0.1 < raw_fps <= 240.0 else 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

    sampled_images = []
    sampled_meta: list[tuple[int, float]] = []

    if total_frames > 0:
        sample_count = min(max(1, int(max_frames)), total_frames)
        if sample_count == 1:
            indices = [0]
        else:
            indices = sorted(
                {int(round(i * (total_frames - 1) / (sample_count - 1))) for i in range(sample_count)}
            )
        for frame_idx in indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            if width <= 0 or height <= 0:
                height, width = frame.shape[:2]
            sampled_images.append(frame)
            sampled_meta.append((frame_idx, round(frame_idx / fps, 3)))
    else:
        # Stream segments (e.g. .ts) may report frame count 0; sample sequentially.
        all_frames = []
        while len(all_frames) < 120:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if width <= 0 or height <= 0:
                height, width = frame.shape[:2]
            all_frames.append(frame)
        if all_frames:
            step = max(1, len(all_frames) // max(1, int(max_frames)))
            for idx in range(0, len(all_frames), step):
                if len(sampled_images) >= max_frames:
                    break
                sampled_images.append(all_frames[idx])
                sampled_meta.append((idx, round(idx / fps, 3)))
        total_frames = len(all_frames)

    cap.release()

    if not sampled_images:
        return {
            "available": False,
            "width": int(width),
            "height": int(height),
            "fps": round(fps, 3),
            "duration_s": 0.0,
            "sampled_frames": 0,
            "frames": [],
            "latest_objects": [],
        }

    started = time.time()
    model = load_yolo_model()
    batch_results = model(sampled_images, verbose=False)

    track_state: dict[int, list[dict]] = {cid: [] for cid in target_classes}
    next_track_id = [101]
    tracked_frames: list[dict] = []

    for sample_idx, res in enumerate(batch_results):
        frame_idx, time_s = sampled_meta[sample_idx]
        boxes = res.boxes
        classes = boxes.cls.cpu().numpy() if boxes is not None and boxes.cls is not None else []
        confidences = boxes.conf.cpu().numpy() if boxes is not None and boxes.conf is not None else []
        xyxy = boxes.xyxy.cpu().numpy() if boxes is not None and boxes.xyxy is not None else []

        objects: list[dict] = []
        for idx, cls in enumerate(classes):
            cid = int(cls)
            if cid not in target_classes:
                continue
            conf = float(confidences[idx]) if idx < len(confidences) else 0.0
            if conf < min_confidence:
                continue
            box = tuple(float(v) for v in xyxy[idx]) if idx < len(xyxy) else None
            if box is None:
                continue
            track_id, _ = _match_track_id(
                track_state, cid, box, sample_idx, iou_match, next_track_id
            )
            objects.append(
                _build_tracked_object(
                    track_id=track_id,
                    cid=cid,
                    confidence=conf,
                    box=box,
                    frame_w=width,
                    frame_h=height,
                )
            )

        tracked_frames.append(
            {
                "frame_index": frame_idx,
                "time_s": time_s,
                "width": int(width),
                "height": int(height),
                "objects": objects,
            }
        )

    duration_s = round(total_frames / fps, 3) if total_frames > 0 else (
        tracked_frames[-1]["time_s"] if tracked_frames else 0.0
    )
    payload = {
        "available": True,
        "model": model_path().name,
        "width": int(width),
        "height": int(height),
        "fps": round(fps, 3),
        "duration_s": duration_s,
        "sampled_frames": len(tracked_frames),
        "latency_ms": int((time.time() - started) * 1000),
        "frames": tracked_frames,
        "latest_objects": tracked_frames[-1]["objects"] if tracked_frames else [],
    }

    with _track_cache_lock:
        if len(_track_timeline_cache) >= _MAX_TRACK_CACHE_ENTRIES:
            oldest_key = next(iter(_track_timeline_cache))
            _track_timeline_cache.pop(oldest_key, None)
        _track_timeline_cache[cache_key] = payload

    return payload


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
