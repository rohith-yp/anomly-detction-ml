"""Minimal in-process sliding-window rate limiter.

Used by `/auth/login` to throttle brute-force attempts without taking on a
Redis dependency. State is module-level — same constraint as
`backend.utils.smoothing`: requires the deployment to run a single Gunicorn
worker. If/when you scale horizontally, swap this for a Redis ZSET keyed
on the same hit_key (e.g. `vigil:rl:login:ip:1.2.3.4`).
"""

from __future__ import annotations

import time
from collections import deque
from threading import RLock
from typing import Deque, Dict

_WINDOWS: Dict[str, Deque[float]] = {}
_LOCK = RLock()


def check_and_record(hit_key: str, *, limit: int, window_seconds: int) -> bool:
    """Record a hit and return True iff it was permitted.

    A False return means the caller has exceeded ``limit`` hits within the
    last ``window_seconds`` seconds and should be rejected (typically with
    HTTP 429). The current hit is *not* recorded when the limit has already
    been exceeded — so retrying repeatedly does not extend the lockout
    indefinitely.
    """
    if limit <= 0:
        return True
    now = time.monotonic()
    cutoff = now - max(1, int(window_seconds))
    with _LOCK:
        history = _WINDOWS.get(hit_key)
        if history is None:
            history = deque()
            _WINDOWS[hit_key] = history
        while history and history[0] < cutoff:
            history.popleft()
        if len(history) >= limit:
            return False
        history.append(now)
    return True


def retry_after_seconds(hit_key: str, *, window_seconds: int) -> int:
    """Return the seconds until the oldest hit in the window expires.

    Useful for `Retry-After` headers on a 429 response.
    """
    with _LOCK:
        history = _WINDOWS.get(hit_key)
        if not history:
            return 0
        oldest = history[0]
    elapsed = time.monotonic() - oldest
    remaining = max(0, int(window_seconds - elapsed))
    return remaining


def reset_rate_limits() -> None:
    """Drop all rate-limit state. Test helper; do not call from production code."""
    with _LOCK:
        _WINDOWS.clear()
