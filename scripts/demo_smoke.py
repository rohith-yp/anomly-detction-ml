"""Pre-flight smoke test for the VIGIL live demo.

Run before every rehearsal or stage demo. It verifies the end-to-end happy path:

  1. Backend `/api/health` is up.
  2. Admin login succeeds.
  3. Bundled demo library has at least one clip.
  4. `/api/demo/trigger` produces an incident with non-zero confidence.

Exits with status 0 on success, non-zero on any failure. Prints a single-line
SUCCESS or FAIL summary with end-to-end latency for the demo trigger call.

Usage:

    python scripts/demo_smoke.py
    python scripts/demo_smoke.py --base-url http://127.0.0.1:5000
    python scripts/demo_smoke.py --email admin@vigil.com --password admin123

Designed for `demo_local` mode against the seeded admin account. Override the
credentials for any other deployment.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

import requests

DEFAULT_BASE_URL = "http://127.0.0.1:5000"
DEFAULT_EMAIL = "admin@vigil.com"
DEFAULT_PASSWORD = "admin123"
DEFAULT_CAMERA_ID = "CAM-042"
DEFAULT_EVENT_TYPE = "violence"
HTTP_TIMEOUT_SECONDS = 60


class SmokeFailed(Exception):
    """Raised when any smoke step fails. Carries the printable reason."""


def _short(payload: Any, max_len: int = 240) -> str:
    try:
        text = json.dumps(payload, default=str)
    except TypeError:
        text = str(payload)
    return text if len(text) <= max_len else f"{text[:max_len]}…"


def _step(label: str, message: str) -> None:
    print(f"[smoke] {label}: {message}")


def check_health(session: requests.Session, base_url: str) -> dict:
    response = session.get(f"{base_url}/api/health", timeout=HTTP_TIMEOUT_SECONDS)
    if not response.ok:
        raise SmokeFailed(f"/api/health returned HTTP {response.status_code}")
    payload = response.json()
    if not payload.get("ok", True):
        raise SmokeFailed(f"/api/health reports not-ok payload: {_short(payload)}")
    _step("health", f"runtime_mode={payload.get('runtime_mode')} boot_id={payload.get('boot_id')}")
    return payload


def login(session: requests.Session, base_url: str, email: str, password: str) -> str:
    response = session.post(
        f"{base_url}/auth/login",
        json={"email": email, "password": password},
        timeout=HTTP_TIMEOUT_SECONDS,
    )
    if not response.ok:
        raise SmokeFailed(
            f"/auth/login as {email} returned HTTP {response.status_code}: {_short(response.text)}"
        )
    payload = response.json()
    token = (
        payload.get("token")
        or payload.get("access_token")
        or (payload.get("data") or {}).get("token")
    )
    if not token:
        raise SmokeFailed(f"/auth/login succeeded but no token in payload: {_short(payload)}")
    session.headers["Authorization"] = f"Bearer {token}"
    _step("login", f"role={payload.get('role') or (payload.get('user') or {}).get('role')}")
    return str(token)


def list_demo_library(session: requests.Session, base_url: str) -> list[dict]:
    response = session.get(f"{base_url}/api/demo/library", timeout=HTTP_TIMEOUT_SECONDS)
    if not response.ok:
        raise SmokeFailed(
            f"/api/demo/library returned HTTP {response.status_code}: {_short(response.text)}"
        )
    payload = response.json()
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list) or not items:
        raise SmokeFailed(
            "Demo library is empty. Drop violence/crash/fire MP4s into "
            "backend/data/retraining/true_positives/."
        )
    _step("library", f"{len(items)} bundled clip(s) available")
    return items


def pick_clip(items: list[dict], event_type: str) -> dict:
    for item in items:
        if str(item.get("event_hint") or "").lower() == event_type:
            return item
    return items[0]


def trigger_demo(
    session: requests.Session,
    base_url: str,
    *,
    camera_id: str,
    event_type: str,
    media_relative_path: str | None,
) -> tuple[dict, float]:
    body: dict[str, Any] = {
        "camera_id": camera_id,
        "event_type": event_type,
        "force": True,
    }
    if media_relative_path:
        body["media_relative_path"] = media_relative_path

    started = time.time()
    response = session.post(
        f"{base_url}/api/demo/trigger",
        json=body,
        timeout=HTTP_TIMEOUT_SECONDS,
    )
    latency_ms = (time.time() - started) * 1000.0

    if not response.ok:
        raise SmokeFailed(
            f"/api/demo/trigger returned HTTP {response.status_code}: {_short(response.text)}"
        )
    payload = response.json()
    return payload, latency_ms


def assert_incident(payload: dict) -> dict:
    incident = payload.get("incident")
    if not isinstance(incident, dict) or not incident.get("id"):
        raise SmokeFailed(f"Demo trigger returned no incident: {_short(payload)}")
    confidence = float(incident.get("confidence") or 0.0)
    if confidence <= 0.0:
        raise SmokeFailed(
            f"Incident produced with zero confidence (model likely missing or degraded): {_short(incident)}"
        )
    return incident


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="VIGIL pre-demo smoke test")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    parser.add_argument("--camera-id", default=DEFAULT_CAMERA_ID)
    parser.add_argument(
        "--event-type",
        default=DEFAULT_EVENT_TYPE,
        choices=("violence", "crash", "fire"),
    )
    parser.add_argument(
        "--max-latency-ms",
        type=float,
        default=4000.0,
        help="Fail if /api/demo/trigger takes longer than this (default: 4000 ms).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    session = requests.Session()

    try:
        check_health(session, args.base_url)
        login(session, args.base_url, args.email, args.password)
        items = list_demo_library(session, args.base_url)
        chosen = pick_clip(items, args.event_type)
        _step("clip", f"using {chosen.get('display_name') or chosen.get('filename')}")

        payload, latency_ms = trigger_demo(
            session,
            args.base_url,
            camera_id=args.camera_id,
            event_type=args.event_type,
            media_relative_path=str(chosen.get("media_relative_path") or "") or None,
        )
        incident = assert_incident(payload)

        confidence = float(incident.get("confidence") or 0.0)
        if latency_ms > args.max_latency_ms:
            print(
                f"FAIL  /api/demo/trigger latency {latency_ms:.0f}ms exceeded "
                f"--max-latency-ms={args.max_latency_ms:.0f}"
            )
            return 2

        print(
            "SUCCESS  "
            f"latency={latency_ms:.0f}ms "
            f"event={incident.get('type') or args.event_type} "
            f"confidence={confidence:.3f} "
            f"incident_id={incident.get('id')}"
        )
        return 0
    except SmokeFailed as exc:
        print(f"FAIL  {exc}")
        return 1
    except requests.RequestException as exc:
        print(f"FAIL  network error: {exc}")
        return 3
    except Exception as exc:  # pragma: no cover - defensive guard
        print(f"FAIL  unexpected error: {exc}")
        return 4


if __name__ == "__main__":
    sys.exit(main())
