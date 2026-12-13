import time

from backend.ai.inference import run_inference
from backend.config import ACCIDENT_THRESHOLD, FIRE_THRESHOLD, VIOLENCE_THRESHOLD
from backend.services.camera_manager import update_camera_inference
from backend.utils.smoothing import smooth_decision

ALERT_EVENTS = {"violence", "crash", "fire"}

_DEFAULT_TASK_THRESHOLDS = {
    "violence": float(VIOLENCE_THRESHOLD),
    "crash": float(ACCIDENT_THRESHOLD),
    "fire": float(FIRE_THRESHOLD),
}


def _default_threshold(task: str) -> float:
    return _DEFAULT_TASK_THRESHOLDS.get(task, float(VIOLENCE_THRESHOLD))


def _normalized_event(event: object) -> str:
    value = str(event or "").strip().lower()
    if value in {"car_crash", "traffic"}:
        return "crash"
    return value


def _incident_candidates(inference: dict) -> list[dict]:
    candidates = inference.get("incident_candidates")
    if isinstance(candidates, list):
        return [item for item in candidates if isinstance(item, dict)]
    return []


def _event_threshold(inference: dict, candidates: list[dict], event: str) -> float | None:
    for candidate in candidates:
        if _normalized_event(candidate.get("event") or candidate.get("task")) == event:
            threshold = candidate.get("threshold")
            if threshold is not None:
                try:
                    return float(threshold)
                except (TypeError, ValueError):
                    pass

    raw_threshold = inference.get("threshold")
    try:
        return float(raw_threshold) if raw_threshold is not None else None
    except (TypeError, ValueError):
        return None


def _risk_score(inference: dict, event: str, candidates: list[dict]) -> float:
    for candidate in candidates:
        if _normalized_event(candidate.get("event") or candidate.get("task")) == event:
            return float(candidate.get("confidence", 0.0) or 0.0)

    metadata = inference.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}

    score_key = {
        "violence": "score",
        "crash": "accident_prob",
        "fire": "fire_prob",
    }.get(event)
    if score_key and score_key in metadata:
        try:
            return float(metadata.get(score_key) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    if event in ALERT_EVENTS:
        return float(inference.get("confidence", 0.0) or 0.0)
    return 0.0


def _top_incident_candidate(candidates: list[dict]) -> dict | None:
    incident_candidates = [
        candidate
        for candidate in candidates
        if candidate.get("is_incident")
        and _normalized_event(candidate.get("event") or candidate.get("task")) in ALERT_EVENTS
    ]
    if not incident_candidates:
        return None
    return max(incident_candidates, key=lambda item: float(item.get("confidence", 0.0) or 0.0))


def process_video(
    camera_id: str,
    video_path: str,
    model_name: str = "mobilenet",
    update_state: bool = True,
    enable_crash: bool = False,
    crash_threshold: float = 0.70,
    *,
    skip_auxiliary: bool = False,
    only_task: str | None = None,
) -> dict:
    """Run AI inference for a camera video and return a normalized result.

    The function delegates to the phase-4 model registry/orchestrator while
    preserving the historical response shape used by routes and tests.

    ``skip_auxiliary=True`` tells the orchestrator not to run people/vehicle
    counters inline. The live webcam demo path uses this so the primary
    verdict comes back in <1s; counters can be emitted as a follow-up event.
    """
    try:
        # Backward-compatible arg retained intentionally.
        _ = model_name
        _ = enable_crash
        _ = crash_threshold

        inference = run_inference(
            video_path,
            camera_id=camera_id,
            skip_auxiliary=skip_auxiliary,
            only_task=only_task,
        )
        candidates = _incident_candidates(inference)
        incident_candidate = _top_incident_candidate(candidates)
        event = _normalized_event(
            incident_candidate.get("event") if incident_candidate else inference.get("event", "normal")
        )
        confidence = float(inference.get("confidence", 0.0) or 0.0)
        model = inference.get("model") or inference.get("model_id") or "unknown"
        error_message = inference.get("error")
        # Decision/smoothing event. The orchestrator already applied per-task
        # thresholds and the hard crash gate; smoothing here only adds temporal
        # hysteresis. Restrict the "below-threshold but sustained" resurrection
        # to violence (the one calibrated detector). For crash/fire we trust the
        # orchestrator's accept/reject so a gated crash score can't be smoothed
        # back into an incident.
        if event in ALERT_EVENTS:
            decision_event = event
        elif _normalized_event(inference.get("task")) == "violence":
            decision_event = "violence"
        else:
            decision_event = event
        decision_threshold = _event_threshold(inference, candidates, decision_event)
        if decision_threshold is None:
            decision_threshold = _default_threshold(decision_event)
        decision_score = _risk_score(inference, decision_event, candidates)
        smoothing_task = decision_event if decision_event in ALERT_EVENTS else "default"
        smoothed_is_incident, smoothed_conf = smooth_decision(
            camera_id,
            decision_score,
            threshold=decision_threshold,
            task=smoothing_task,
        )
        is_incident = bool(
            inference.get("is_incident")
            or incident_candidate
            or (decision_event == "violence" and smoothed_is_incident)
        )
        state_event = event if is_incident and event in ALERT_EVENTS else "none"
        state_confidence = smoothed_conf if is_incident else 0.0

        if update_state:
            update_camera_inference(
                camera_id,
                {
                    "camera_id": camera_id,
                    "status": "incident" if is_incident else "online",
                    "event": state_event,
                    "confidence": state_confidence,
                    "smoothed_confidence": smoothed_conf,
                    "model": model,
                    "latency_ms": inference.get("latency_ms", 0),
                    "timestamp": inference.get("timestamp", 0),
                    "tracking": inference.get("tracking"),
                    "last_update": time.time(),
                },
            )

        return {
            "event": event,
            "confidence": confidence,
            # Raw per-clip threat likelihood (e.g. violence probability in
            # [0,1]) before smoothing. The live webcam overlay shows this as a
            # "threat score" meter so it reacts instantly, clip by clip.
            "score": round(float(decision_score), 3) if decision_score is not None else None,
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
            "incident_candidates": candidates,
            "detections": inference.get("detections", []),
            "people_count": inference.get("people_count"),
            "people_confidence": inference.get("people_confidence"),
            "people_peak_count": inference.get("people_peak_count"),
            "people_unique_count": inference.get("people_unique_count"),
            "vehicle_count": inference.get("vehicle_count"),
            "vehicle_confidence": inference.get("vehicle_confidence"),
            "vehicle_peak_count": inference.get("vehicle_peak_count"),
            "vehicle_unique_count": inference.get("vehicle_unique_count"),
            "tracking": inference.get("tracking"),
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
            "tracking": None,
            "error": str(exc),
        }
