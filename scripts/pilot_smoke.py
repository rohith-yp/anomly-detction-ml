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
    ApiResponse,
    RequestsClientAdapter,
    bootstrap_in_process,
    generate_test_video,
    login,
    managed_temp_dir,
    teardown_in_process,
    wait_for,
    write_json_report,
)


def _print_step(message: str) -> None:
    print(f"[phase9-smoke] {message}")


def _error_text(response: ApiResponse) -> str:
    payload = response.payload
    if isinstance(payload, dict):
        message = payload.get("message") or payload.get("error")
        if message:
            return str(message)
    return response.text.strip()


def _require_status(
    response: ApiResponse,
    *,
    label: str,
    expected: int | None = None,
) -> Any:
    if expected is not None:
        if response.status_code != expected:
            raise RuntimeError(
                f"{label} failed with HTTP {response.status_code}: {_error_text(response)}"
            )
    elif not response.ok:
        raise RuntimeError(
            f"{label} failed with HTTP {response.status_code}: {_error_text(response)}"
        )

    try:
        return response.json()
    except Exception:
        return response.text


def _normalize_role(value: str | None) -> str:
    return str(value or "").strip().lower()


def _find_responder(users: list[dict[str, Any]]) -> dict[str, Any] | None:
    for user in users:
        role = _normalize_role(user.get("role"))
        status = _normalize_role(user.get("status"))
        if role in {"security", "officer"} and status == "active":
            return user
    return None


def _ensure_responder(adapter, headers: dict[str, str], *, strong_password: str) -> dict[str, Any]:
    users = _require_status(
        adapter.request("GET", "/api/users", headers=headers),
        label="list users",
        expected=200,
    )
    responder = _find_responder(users if isinstance(users, list) else [])
    if responder:
        return responder

    created = _require_status(
        adapter.request(
            "POST",
            "/api/users",
            headers=headers,
            json_body={
                "email": "phase9.responder@vigil.local",
                "password": strong_password,
                "role": "security",
                "name": "Phase 9 Responder",
                "phone": "",
            },
        ),
        label="create responder user",
        expected=201,
    )
    return created


def _install_deterministic_upload_detector(module: Any) -> None:
    module.app.extensions["vigil"]["process_video"] = lambda camera_id, video_path: {
        "success": True,
        "event": "violence",
        "confidence": 0.96,
        "model": "Phase 9 Smoke Violence Detector",
        "model_id": "MODEL-VIOLENCE-V6",
        "task": "violence",
        "runtime": "torchscript",
        "health_state": "active",
        "threshold": 0.315,
        "latency_ms": 14,
        "timestamp": time.time(),
        "incident_candidates": [
            {
                "success": True,
                "event": "violence",
                "confidence": 0.96,
                "task": "violence",
                "model_name": "Phase 9 Smoke Violence Detector",
                "model_id": "MODEL-VIOLENCE-V6",
                "runtime": "torchscript",
                "health_state": "active",
                "threshold": 0.315,
                "is_incident": True,
            }
        ],
    }


def _get_source(adapter, headers: dict[str, str], source_id: str) -> dict[str, Any]:
    payload = _require_status(
        adapter.request("GET", f"/api/sources/{source_id}", headers=headers),
        label="get source",
        expected=200,
    )
    if not isinstance(payload, dict):
        raise RuntimeError("Source lookup returned an unexpected payload.")
    return payload


def _create_camera(adapter, headers: dict[str, str], camera_id: str) -> dict[str, Any]:
    payload = _require_status(
        adapter.request(
            "POST",
            "/api/cameras",
            headers=headers,
            json_body={
                "id": camera_id,
                "name": "Phase 9 Smoke Camera",
                "location": "Phase 9 Validation",
                "enabled": True,
            },
        ),
        label="create camera",
        expected=201,
    )
    if not isinstance(payload, dict):
        raise RuntimeError("Camera creation returned an unexpected payload.")
    return payload


def _create_source(adapter, headers: dict[str, str], camera_id: str) -> dict[str, Any]:
    payload = _require_status(
        adapter.request(
            "POST",
            "/api/sources",
            headers=headers,
            json_body={
                "camera_id": camera_id,
                "label": "Phase 9 Synthetic Webcam",
                "kind": "webcam",
                "uri": "lavfi:testsrc2=size=640x360:rate=15",
                "enabled": True,
                "is_primary": True,
            },
        ),
        label="create webcam source",
        expected=201,
    )
    if not isinstance(payload, dict):
        raise RuntimeError("Source creation returned an unexpected payload.")
    return payload


def _assert_model_registry_health(models: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(models, list) or not models:
        raise RuntimeError("Model registry response was empty.")

    fire_model = next((item for item in models if item.get("task") == "fire"), None)
    if fire_model is None:
        raise RuntimeError("Fire model entry is missing from the model registry.")

    for item in models:
        if item.get("enabled") and not item.get("loadable") and not item.get("validation_errors"):
            raise RuntimeError(
                f"Enabled model '{item.get('task')}' is not loadable and did not report validation_errors."
            )

    if not fire_model.get("supported"):
        errors = fire_model.get("validation_errors") or []
        if not errors:
            raise RuntimeError("Fire model is unsupported but did not explain the disabled/degraded state.")
    return fire_model


def run_smoke(
    *,
    mode: str = "demo_local",
    output_path: Path | None = None,
    base_url: str | None = None,
    credentials: dict[str, str] | None = None,
    camera_id: str | None = None,
) -> dict[str, Any]:
    execution_mode = "external"
    module = None
    adapter = None

    with managed_temp_dir(prefix="vigil-phase9-smoke-") as temp_dir:
        temp_root = Path(temp_dir)

        if base_url:
            execution_mode = "external"
            adapter = RequestsClientAdapter(base_url)
            if credentials is None:
                raise ValueError("External smoke mode requires explicit credentials.")
        else:
            execution_mode = "in_process"
            module, adapter, credentials = bootstrap_in_process(mode, temp_root=temp_root)
            module.app.extensions["vigil"]["report_service"].reports_dir.mkdir(parents=True, exist_ok=True)
            _install_deterministic_upload_detector(module)

        if adapter is None or credentials is None:
            raise RuntimeError("Smoke runtime bootstrap did not produce a usable client.")

        token, auth_headers, login_payload = login(adapter, credentials)
        del token

        summary: dict[str, Any] = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "mode": mode,
            "execution_mode": execution_mode,
            "success": False,
            "checks": [],
        }
        created_camera_id = camera_id or f"CAM-SMOKE-{uuid.uuid4().hex[:6].upper()}"
        created_source_id: str | None = None

        try:
            _print_step("Validating health and model surfaces.")
            health_payload = _require_status(
                adapter.request("GET", "/api/health"),
                label="health check",
                expected=200,
            )
            if not isinstance(health_payload, dict) or not bool(health_payload.get("ok")):
                raise RuntimeError("Health endpoint did not report an OK runtime state.")
            summary["checks"].append("health")

            models_payload = _require_status(
                adapter.request("GET", "/api/models", headers=auth_headers),
                label="model registry",
                expected=200,
            )
            fire_model = _assert_model_registry_health(models_payload)
            summary["checks"].append("models")
            summary["fire_model"] = {
                "id": fire_model.get("id"),
                "status": fire_model.get("status"),
                "enabled": bool(fire_model.get("enabled")),
                "supported": bool(fire_model.get("supported")),
                "validation_errors": fire_model.get("validation_errors") or [],
            }

            responder = _ensure_responder(
                adapter,
                auth_headers,
                strong_password="Phase9ResponderPass123!",
            )
            summary["checks"].append("users")
            summary["responder"] = {
                "id": responder.get("id"),
                "name": responder.get("name"),
                "role": responder.get("role"),
            }

            _print_step("Creating a validation camera and synthetic webcam source.")
            _create_camera(adapter, auth_headers, created_camera_id)
            source = _create_source(adapter, auth_headers, created_camera_id)
            created_source_id = str(source["id"])
            summary["checks"].append("camera_source_create")

            _require_status(
                adapter.request(
                    "POST",
                    f"/api/sources/{created_source_id}/start",
                    headers=auth_headers,
                    json_body={},
                ),
                label="start source",
                expected=200,
            )

            running_source = wait_for(
                lambda: _get_source(adapter, auth_headers, created_source_id)
                if _get_source(adapter, auth_headers, created_source_id).get("state") == "running"
                else None,
                timeout_seconds=25.0,
                poll_seconds=0.5,
            )
            if running_source is None:
                raise RuntimeError("Synthetic webcam source did not enter the running state.")
            summary["checks"].append("source_start")

            live_payload = _require_status(
                adapter.request(
                    "GET",
                    f"/api/streams/{created_camera_id}/live",
                    headers=auth_headers,
                ),
                label="live stream payload",
                expected=200,
            )
            if live_payload.get("status") != "ready" or not str(live_payload.get("stream_url") or "").endswith(".m3u8"):
                raise RuntimeError("Live stream endpoint did not return an HLS manifest.")

            manifest_response = adapter.request(
                "GET",
                str(live_payload["stream_url"]),
                headers=auth_headers,
            )
            manifest_text = _require_status(
                manifest_response,
                label="live manifest download",
                expected=200,
            )
            if "#EXTM3U" not in str(manifest_text):
                raise RuntimeError("HLS manifest download did not contain EXT playlist markers.")
            summary["checks"].append("live_hls")
            summary["live_stream"] = {
                "camera_id": created_camera_id,
                "source_id": created_source_id,
                "stream_url": live_payload["stream_url"],
            }

            _print_step("Uploading a deterministic sample video and validating incident flow.")
            sample_video = generate_test_video(temp_root / "smoke-upload.mp4")
            upload_payload = _require_status(
                adapter.request(
                    "POST",
                    "/api/uploads/process",
                    headers=auth_headers,
                    form_data={
                        "camera_id": created_camera_id,
                        "persist_incident": "true",
                    },
                    files={
                        "file": (
                            sample_video.name,
                            sample_video.read_bytes(),
                            "video/mp4",
                        )
                    },
                ),
                label="upload process",
                expected=200,
            )

            incident = upload_payload.get("incident")
            if not isinstance(incident, dict):
                raise RuntimeError("Upload processing did not create an incident.")
            if not incident.get("evidence_clip_url") or not incident.get("thumbnail_url"):
                raise RuntimeError("Upload incident did not produce evidence playback artifacts.")
            summary["checks"].append("upload_incident")

            _require_status(
                adapter.request("GET", incident["evidence_clip_url"], headers=auth_headers),
                label="evidence clip download",
                expected=200,
            )
            _require_status(
                adapter.request("GET", incident["thumbnail_url"], headers=auth_headers),
                label="evidence thumbnail download",
                expected=200,
            )
            summary["checks"].append("evidence_playback")

            incident_id = str(incident["id"])
            _require_status(
                adapter.request(
                    "POST",
                    f"/api/incidents/{incident_id}/feedback",
                    headers=auth_headers,
                    json_body={"feedback_type": "confirm"},
                ),
                label="incident feedback confirm",
                expected=200,
            )
            _require_status(
                adapter.request(
                    "POST",
                    f"/api/incidents/{incident_id}/ack",
                    headers=auth_headers,
                    json_body={},
                ),
                label="incident acknowledge",
                expected=200,
            )
            _require_status(
                adapter.request(
                    "POST",
                    f"/api/incidents/{incident_id}/dispatch",
                    headers=auth_headers,
                    json_body={"security_id": responder["id"]},
                ),
                label="incident dispatch",
                expected=200,
            )
            _require_status(
                adapter.request(
                    "POST",
                    f"/api/incidents/{incident_id}/comment",
                    headers=auth_headers,
                    json_body={"comment": "Phase 9 smoke workflow verified."},
                ),
                label="incident comment",
                expected=200,
            )
            resolve_payload = _require_status(
                adapter.request(
                    "POST",
                    f"/api/incidents/{incident_id}/resolve",
                    headers=auth_headers,
                    json_body={"resolution_type": "resolved", "note": "Smoke validation resolved."},
                ),
                label="incident resolve",
                expected=200,
            )
            if resolve_payload.get("incident", {}).get("status") != "resolved":
                raise RuntimeError("Incident lifecycle did not end in the resolved state.")

            actions_payload = _require_status(
                adapter.request(
                    "GET",
                    f"/api/incidents/{incident_id}/actions",
                    headers=auth_headers,
                ),
                label="incident actions",
                expected=200,
            )
            action_types = {item.get("action_type") for item in actions_payload if isinstance(item, dict)}
            required_actions = {"detect", "feedback-label", "acknowledge", "dispatch", "comment", "resolve"}
            if not required_actions.issubset(action_types):
                raise RuntimeError(
                    f"Incident action history is incomplete. Expected {sorted(required_actions)}, saw {sorted(action_types)}."
                )
            summary["checks"].append("incident_lifecycle")

            report_save = _require_status(
                adapter.request(
                    "POST",
                    "/api/reports/save",
                    headers=auth_headers,
                    json_body={
                        "name": "Phase 9 Pilot Smoke Report",
                        "type": "incidents",
                        "format": "json",
                        "data": {
                            "dateRange": "7days",
                            "includeCharts": True,
                            "includeRawData": True,
                        },
                    },
                ),
                label="save report",
                expected=201,
            )
            report_id = str(report_save["report_id"])
            _require_status(
                adapter.request("GET", "/api/reports", headers=auth_headers),
                label="list reports",
                expected=200,
            )
            report_detail = _require_status(
                adapter.request(f"GET", f"/api/reports/{report_id}", headers=auth_headers),
                label="report detail",
                expected=200,
            )
            if report_detail.get("data", {}).get("source") != "database":
                raise RuntimeError("Report content did not come from backend database truth.")
            report_download = adapter.request(
                "GET",
                f"/api/reports/{report_id}/download",
                headers=auth_headers,
            )
            _require_status(report_download, label="report download", expected=200)
            if not report_download.body:
                raise RuntimeError("Report download returned an empty file.")
            summary["checks"].append("reports")

            stats_payload = _require_status(
                adapter.request("GET", "/api/system-stats", headers=auth_headers),
                label="system stats",
                expected=200,
            )
            summary["checks"].append("system_stats")

            summary["login"] = {
                "user_id": login_payload.get("user_id"),
                "role": login_payload.get("role"),
            }
            summary["incident"] = {
                "id": incident_id,
                "status": "resolved",
                "type": incident.get("type"),
                "action_types": sorted(action_types),
                "evidence_clip_url": incident.get("evidence_clip_url"),
                "thumbnail_url": incident.get("thumbnail_url"),
            }
            summary["report"] = {
                "id": report_id,
                "format": report_save.get("format"),
                "file_path": report_save.get("file_path"),
            }
            summary["system_stats"] = {
                "active_streams": stats_payload.get("counts", {}).get("activeStreams"),
                "active_incidents": stats_payload.get("counts", {}).get("activeIncidents"),
                "degraded_sources": stats_payload.get("counts", {}).get("degradedSources"),
            }
            summary["success"] = True
        finally:
            if created_source_id:
                try:
                    adapter.request(
                        "POST",
                        f"/api/sources/{created_source_id}/stop",
                        headers=auth_headers,
                        json_body={},
                    )
                except Exception:
                    pass
            if execution_mode == "in_process":
                teardown_in_process(module)

        if output_path is not None:
            write_json_report(Path(output_path), summary)
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the deterministic Phase 9 pilot smoke flow.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Execute the scripted smoke validation flow.")
    run_parser.add_argument(
        "--mode",
        choices=list(valid_runtime_modes()),
        default="demo_local",
        help="Runtime profile for in-process smoke execution.",
    )
    run_parser.add_argument(
        "--base-url",
        help="Optional external base URL. When omitted, the smoke flow boots the app in-process.",
    )
    run_parser.add_argument("--email", help="Login email for external base-url mode.")
    run_parser.add_argument("--password", help="Login password for external base-url mode.")
    run_parser.add_argument("--role", default="admin", help="Login role for external base-url mode.")
    run_parser.add_argument(
        "--output",
        help="Optional path for the JSON smoke summary.",
    )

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

    summary = run_smoke(
        mode=args.mode,
        output_path=Path(args.output) if args.output else None,
        base_url=args.base_url,
        credentials=credentials,
    )
    print(json.dumps(summary, indent=2))
    return 0 if summary.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
