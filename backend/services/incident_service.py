import time

from backend.ai.inference import run_inference
from backend.services.camera_manager import update_camera_inference
from backend.utils.smoothing import smooth_decision


def process_video(
    camera_id: str,
    video_path: str,
    model_name: str = "mobilenet",
    update_state: bool = True,
    enable_crash: bool = False,
    crash_threshold: float = 0.70,
) -> dict:
    """Run AI inference for a camera video and return a normalized result.

    The function delegates to the phase-4 model registry/orchestrator while
    preserving the historical response shape used by routes and tests.
    """
    try:
        # Backward-compatible arg retained intentionally.
        _ = model_name
        _ = enable_crash
        _ = crash_threshold

        inference = run_inference(video_path, camera_id=camera_id)
        event = inference.get("event", "normal")
        confidence = float(inference.get("confidence", 0.0) or 0.0)
        model = inference.get("model") or inference.get("model_id") or "unknown"
        error_message = inference.get("error")
        raw_threshold = inference.get("threshold")
        try:
            decision_threshold = float(raw_threshold) if raw_threshold is not None else None
        except (TypeError, ValueError):
            decision_threshold = None
        is_incident, smoothed_conf = smooth_decision(
            camera_id,
            confidence,
            threshold=decision_threshold,
        )

        if update_state:
            update_camera_inference(
                camera_id,
                {
                    "camera_id": camera_id,
                    "status": "incident" if is_incident else "online",
                    "event": event,
                    "confidence": smoothed_conf,
                    "smoothed_confidence": smoothed_conf,
                    "model": model,
                    "latency_ms": inference.get("latency_ms", 0),
                    "timestamp": inference.get("timestamp", 0),
                    "last_update": time.time(),
                },
            )

        return {
            "event": event,
            "confidence": confidence,
            "model": model,
            "model_id": inference.get("model_id"),
            "task": inference.get("task"),
            "runtime": inference.get("runtime"),
            "health_state": inference.get("health_state"),
            "threshold": inference.get("threshold"),
            "latency_ms": inference.get("latency_ms", 0),
            "timestamp": inference.get("timestamp", 0),
            "success": not bool(error_message),
            "smoothed_confidence": smoothed_conf,
            "is_incident": is_incident,
            "auxiliary": inference.get("auxiliary", []),
            "candidates": inference.get("candidates", []),
            "detections": inference.get("detections", []),
            "people_count": inference.get("people_count"),
            "people_confidence": inference.get("people_confidence"),
            "people_peak_count": inference.get("people_peak_count"),
            "error": error_message,
        }
    except Exception as exc:
        return {
            "event": "error",
            "confidence": 0.0,
            "model": model_name,
            "model_id": None,
            "task": None,
            "runtime": None,
            "health_state": "failed",
            "threshold": None,
            "latency_ms": 0,
            "timestamp": 0,
            "success": False,
            "smoothed_confidence": 0.0,
            "is_incident": False,
            "auxiliary": [],
            "candidates": [],
            "detections": [],
            "error": str(exc),
        }
