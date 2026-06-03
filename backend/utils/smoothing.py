from collections import deque
from threading import RLock

from backend.config import SMOOTHING_WINDOW

# IMPORTANT: this module keeps smoothing history as **process-local** state.
# That is intentional and matches the supported deployment topology: one
# Gunicorn worker (see backend/Dockerfile CMD --workers 1). Running with
# multiple workers will silently partition the smoothing decisions per
# worker and produce inconsistent (camera, task) verdicts. If you need to
# horizontally scale, replace `_history` with a Redis sliding window keyed
# by `(camera_id, task)` and re-implement smooth_decision over it.
_history: dict[tuple[str, str], deque] = {}
_lock = RLock()


def _key(camera_id: str, task: str) -> tuple[str, str]:
    return (str(camera_id or ""), str(task or "default").lower())


def smooth_decision(
    camera_id: str,
    confidence: float,
    threshold: float,
    *,
    task: str = "default",
) -> tuple[bool, float]:
    """Apply temporal smoothing over recent confidences for (camera, task).

    The threshold is required and applied to the per-task moving average.
    History is keyed by (camera_id, task) so violence/crash/fire decisions
    do not leak into each other.
    """
    if threshold is None:
        raise ValueError("smooth_decision requires an explicit threshold")

    key = _key(camera_id, task)
    with _lock:
        history = _history.get(key)
        if history is None:
            history = deque(maxlen=SMOOTHING_WINDOW)
            _history[key] = history
        history.append(float(confidence))
        avg_conf = sum(history) / len(history)

    return avg_conf >= float(threshold), round(avg_conf, 3)


def reset_smoothing(camera_id: str | None = None, task: str | None = None) -> None:
    with _lock:
        if camera_id is None and task is None:
            _history.clear()
            return
        for key in list(_history.keys()):
            cam, tsk = key
            if camera_id and cam != camera_id:
                continue
            if task and tsk != str(task).lower():
                continue
            _history.pop(key, None)
