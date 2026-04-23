from __future__ import annotations

import argparse
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.runtime_profiles import valid_runtime_modes
from scripts.phase9_runtime import (
    RequestsClientAdapter,
    bootstrap_in_process,
    login,
    managed_temp_dir,
    teardown_in_process,
    wait_for,
    write_json_report,
)


PROFILE_DEFAULTS = {
    "laptop": {
        "source_count": 4,
        "duration_seconds": 60 * 60,
        "poll_seconds": 5.0,
    },
    "pi_lite": {
        "source_count": 2,
        "duration_seconds": 30 * 60,
        "poll_seconds": 5.0,
    },
}


def _print_step(message: str) -> None:
    print(f"[phase9-soak] {message}")


def _normalize_role(value: str | None) -> str:
    return str(value or "").strip().lower()


def _error_text(response) -> str:
    payload = response.payload
    if isinstance(payload, dict):
        message = payload.get("message") or payload.get("error")
        if message:
            return str(message)
    return response.text.strip()


def _require_status(response, *, label: str, expected: int | None = None) -> Any:
    if expected is not None:
        if response.status_code != expected:
            raise RuntimeError(f"{label} failed with HTTP {response.status_code}: {_error_text(response)}")
    elif not response.ok:
        raise RuntimeError(f"{label} failed with HTTP {response.status_code}: {_error_text(response)}")

    try:
        return response.json()
    except Exception:
        return response.text


def _get_source(adapter, headers: dict[str, str], source_id: str) -> dict[str, Any]:
    payload = _require_status(
        adapter.request("GET", f"/api/sources/{source_id}", headers=headers),
        label=f"get source {source_id}",
        expected=200,
    )
    if not isinstance(payload, dict):
        raise RuntimeError("Source lookup returned an unexpected payload.")
    return payload


def _create_source_stack(adapter, headers: dict[str, str], *, camera_id: str, label: str) -> dict[str, Any]:
    _require_status(
        adapter.request(
            "POST",
            "/api/cameras",
            headers=headers,
            json_body={
                "id": camera_id,
                "name": label,
                "location": f"Phase 9 Soak / {label}",
                "enabled": True,
            },
        ),
        label=f"create camera {camera_id}",
        expected=201,
    )

    source = _require_status(
        adapter.request(
            "POST",
            "/api/sources",
            headers=headers,
            json_body={
                "camera_id": camera_id,
                "label": f"{label} Webcam",
                "kind": "webcam",
                "uri": "lavfi:testsrc2=size=640x360:rate=15",
                "enabled": True,
                "is_primary": True,
            },
        ),
        label=f"create source for {camera_id}",
        expected=201,
    )

    source_id = str(source["id"])
    _require_status(
        adapter.request(
            "POST",
            f"/api/sources/{source_id}/start",
            headers=headers,
            json_body={},
        ),
        label=f"start source {source_id}",
        expected=200,
    )

    running = wait_for(
        lambda: _get_source(adapter, headers, source_id)
        if _get_source(adapter, headers, source_id).get("state") == "running"
        else None,
        timeout_seconds=25.0,
        poll_seconds=0.5,
    )
    if running is None:
        raise RuntimeError(f"Source {source_id} for camera {camera_id} did not reach the running state.")
    return running


def _track_snapshot(
    *,
    samples: list[dict[str, Any]],
    stats_payload: dict[str, Any],
    tracked_sources: list[dict[str, Any]],
    elapsed_seconds: float,
) -> None:
    source_states = {
        source["id"]: {
            "state": source.get("state"),
            "degraded": bool(source.get("degraded")),
            "restart_count": int(source.get("restart_count") or 0),
            "error_count": int(source.get("error_count") or 0),
            "last_error": source.get("last_error"),
        }
        for source in tracked_sources
    }
    samples.append(
        {
            "elapsed_seconds": round(elapsed_seconds, 1),
            "active_streams": int(stats_payload.get("counts", {}).get("activeStreams") or 0),
            "active_incidents": int(stats_payload.get("counts", {}).get("activeIncidents") or 0),
            "degraded_sources": int(stats_payload.get("counts", {}).get("degradedSources") or 0),
            "restart_count_total": int(stats_payload.get("sources", {}).get("restartCountTotal") or 0),
            "error_count_total": int(stats_payload.get("sources", {}).get("errorCountTotal") or 0),
            "inference_average_latency_ms": float(stats_payload.get("inference", {}).get("averageLatencyMs") or 0.0),
            "source_states": source_states,
        }
    )


def run_soak(
    *,
    profile: str = "laptop",
    mode: str = "demo_local",
    duration_seconds: int | None = None,
    source_count: int | None = None,
    poll_seconds: float | None = None,
    output_path: Path | None = None,
    base_url: str | None = None,
    credentials: dict[str, str] | None = None,
) -> dict[str, Any]:
    if profile not in PROFILE_DEFAULTS:
        raise ValueError(f"Unsupported soak profile: {profile}")

    defaults = PROFILE_DEFAULTS[profile]
    duration_seconds = int(duration_seconds or defaults["duration_seconds"])
    source_count = int(source_count or defaults["source_count"])
    poll_seconds = float(poll_seconds or defaults["poll_seconds"])

    if source_count < 1:
        raise ValueError("source_count must be at least 1")
    if duration_seconds < 1:
        raise ValueError("duration_seconds must be at least 1")

    execution_mode = "external"
    adapter = None
    module = None

    with managed_temp_dir(prefix="vigil-phase9-soak-") as temp_dir:
        temp_root = Path(temp_dir)
        if base_url:
            execution_mode = "external"
            adapter = RequestsClientAdapter(base_url)
            if credentials is None:
                raise ValueError("External soak mode requires explicit credentials.")
        else:
            execution_mode = "in_process"
            module, adapter, credentials = bootstrap_in_process(mode, temp_root=temp_root)

        if adapter is None or credentials is None:
            raise RuntimeError("Soak bootstrap did not produce a usable client.")

        token, auth_headers, _login_payload = login(adapter, credentials)
        del token

        summary: dict[str, Any] = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "profile": profile,
            "mode": mode,
            "execution_mode": execution_mode,
            "requested_duration_seconds": duration_seconds,
            "requested_source_count": source_count,
            "success": False,
            "critical_failures": [],
            "samples": [],
        }

        created_cameras: list[str] = []
        created_sources: list[str] = []
        started_at = time.monotonic()
        max_running = 0
        min_running = source_count
        max_degraded = 0
        low_running_polls = 0

        try:
            _print_step(f"Starting soak profile '{profile}' with {source_count} synthetic webcam source(s).")
            for index in range(source_count):
                camera_id = f"CAM-SOAK-{profile.upper()}-{index + 1:02d}-{uuid.uuid4().hex[:4].upper()}"
                created_cameras.append(camera_id)
                source = _create_source_stack(
                    adapter,
                    auth_headers,
                    camera_id=camera_id,
                    label=f"Phase 9 {profile.title()} Source {index + 1}",
                )
                created_sources.append(str(source["id"]))

            initial_stats = _require_status(
                adapter.request("GET", "/api/system-stats", headers=auth_headers),
                label="initial system stats",
                expected=200,
            )
            initial_sources_payload = _require_status(
                adapter.request("GET", "/api/sources", headers=auth_headers),
                label="initial sources",
                expected=200,
            )
            initial_tracked_sources = [
                item
                for item in initial_sources_payload
                if isinstance(item, dict) and str(item.get("id")) in set(created_sources)
            ]
            initial_running = sum(1 for item in initial_tracked_sources if item.get("state") == "running")
            initial_degraded = sum(1 for item in initial_tracked_sources if bool(item.get("degraded")))
            max_running = max(max_running, initial_running)
            min_running = min(min_running, initial_running)
            max_degraded = max(max_degraded, initial_degraded)
            _track_snapshot(
                samples=summary["samples"],
                stats_payload=initial_stats,
                tracked_sources=initial_tracked_sources,
                elapsed_seconds=0.0,
            )

            while True:
                elapsed = time.monotonic() - started_at
                if elapsed >= duration_seconds:
                    break

                stats_payload = _require_status(
                    adapter.request("GET", "/api/system-stats", headers=auth_headers),
                    label="system stats",
                    expected=200,
                )
                sources_payload = _require_status(
                    adapter.request("GET", "/api/sources", headers=auth_headers),
                    label="list sources",
                    expected=200,
                )
                tracked_sources = [
                    item
                    for item in sources_payload
                    if isinstance(item, dict) and str(item.get("id")) in set(created_sources)
                ]
                running_count = sum(1 for item in tracked_sources if item.get("state") == "running")
                degraded_count = sum(1 for item in tracked_sources if bool(item.get("degraded")))

                max_running = max(max_running, running_count)
                min_running = min(min_running, running_count)
                max_degraded = max(max_degraded, degraded_count)

                if running_count == 0:
                    low_running_polls += 1
                else:
                    low_running_polls = 0
                if low_running_polls >= 2:
                    summary["critical_failures"].append("All validation sources stopped running for two consecutive polls.")

                _track_snapshot(
                    samples=summary["samples"],
                    stats_payload=stats_payload,
                    tracked_sources=tracked_sources,
                    elapsed_seconds=elapsed,
                )
                time.sleep(poll_seconds)

            final_stats = _require_status(
                adapter.request("GET", "/api/system-stats", headers=auth_headers),
                label="final system stats",
                expected=200,
            )
            final_sources_payload = _require_status(
                adapter.request("GET", "/api/sources", headers=auth_headers),
                label="final sources",
                expected=200,
            )
            final_sources = [
                item
                for item in final_sources_payload
                if isinstance(item, dict) and str(item.get("id")) in set(created_sources)
            ]

            summary["observed_duration_seconds"] = round(time.monotonic() - started_at, 1)
            summary["max_running_sources"] = max_running
            summary["min_running_sources"] = min_running
            summary["max_degraded_sources"] = max_degraded
            summary["restart_count_total"] = int(final_stats.get("sources", {}).get("restartCountTotal") or 0)
            summary["error_count_total"] = int(final_stats.get("sources", {}).get("errorCountTotal") or 0)
            summary["final_active_streams"] = int(final_stats.get("counts", {}).get("activeStreams") or 0)
            summary["final_degraded_sources"] = int(final_stats.get("counts", {}).get("degradedSources") or 0)
            summary["final_sources"] = final_sources
            summary["success"] = not summary["critical_failures"]
        finally:
            for source_id in created_sources:
                try:
                    adapter.request(
                        "POST",
                        f"/api/sources/{source_id}/stop",
                        headers=auth_headers,
                        json_body={},
                    )
                except Exception:
                    pass
            for camera_id in created_cameras:
                try:
                    adapter.request("DELETE", f"/api/cameras/{camera_id}", headers=auth_headers)
                except Exception:
                    pass
            if execution_mode == "in_process":
                teardown_in_process(module)

        if output_path is not None:
            write_json_report(Path(output_path), summary)
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phase 9 synthetic soak validation.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Execute the soak validation flow.")
    run_parser.add_argument("--profile", choices=sorted(PROFILE_DEFAULTS), default="laptop")
    run_parser.add_argument("--mode", choices=list(valid_runtime_modes()), default="demo_local")
    run_parser.add_argument("--duration-seconds", type=int, help="Override the profile default duration.")
    run_parser.add_argument("--source-count", type=int, help="Override the profile default source count.")
    run_parser.add_argument("--poll-seconds", type=float, help="Override the stats polling interval.")
    run_parser.add_argument("--base-url", help="Optional external base URL. Defaults to in-process validation.")
    run_parser.add_argument("--email", help="Login email for external base-url mode.")
    run_parser.add_argument("--password", help="Login password for external base-url mode.")
    run_parser.add_argument("--role", default="admin", help="Login role for external base-url mode.")
    run_parser.add_argument("--output", help="Optional path for the JSON soak summary.")

    args = parser.parse_args()
    if args.command != "run":
        parser.error(f"Unknown command: {args.command}")
        return 2

    credentials = None
    if args.base_url:
        if not args.email or not args.password:
            parser.error("--email and --password are required with --base-url")
        credentials = {
            "email": args.email,
            "password": args.password,
            "role": args.role,
        }

    summary = run_soak(
        profile=args.profile,
        mode=args.mode,
        duration_seconds=args.duration_seconds,
        source_count=args.source_count,
        poll_seconds=args.poll_seconds,
        output_path=Path(args.output) if args.output else None,
        base_url=args.base_url,
        credentials=credentials,
    )
    print(json.dumps(summary, indent=2))
    return 0 if summary.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
