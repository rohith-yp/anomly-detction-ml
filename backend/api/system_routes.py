from __future__ import annotations

import hmac
import os

from flask import Blueprint, Response, current_app, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from backend.api.common import get_bool, raise_api_error, require_json_object
from backend.api.security import authenticate_request, extract_bearer_token, require_auth, require_role
from backend.api.state import (
    camera_service,
    flag,
    health_service,
    metrics_registry,
    project_root,
    runtime_mode,
    simulator,
    socketio_instance,
)
from backend.services.camera_manager import camera_states, get_offline_mode_state, set_offline_mode_state

system_bp = Blueprint("system_api", __name__)


@system_bp.route("/api/health", methods=["GET"])
@system_bp.route("/api/system/health", methods=["GET"])
def api_health():
    payload, status = health_service().health_payload(
        runtime_mode=runtime_mode(),
        demo_auth_enabled=bool(flag("demo_auth_enabled")),
        allow_self_register=bool(flag("allow_self_register")),
    )
    payload["boot_id"] = str(current_app.config.get("VIGIL_BOOT_ID") or "")
    return jsonify(payload), status


@system_bp.route("/metrics", methods=["GET"])
def metrics():
    # Prometheus metrics leak operational detail (paths, volumes, error rates),
    # so the endpoint is no longer open. Preferred access is a dedicated scrape
    # token (METRICS_TOKEN) presented as a Bearer header or ?token=; if no token
    # is configured, fall back to requiring an authenticated admin session.
    # Network-level restriction at the ALB/security group is still recommended.
    expected = (os.getenv("METRICS_TOKEN") or "").strip()
    if expected:
        presented = (extract_bearer_token() or "").strip()
        if not presented or not hmac.compare_digest(presented, expected):
            raise_api_error(401, "metrics_unauthorized", "Metrics access requires a valid token")
    else:
        authenticate_request({"admin"})
    return Response(generate_latest(metrics_registry()), mimetype=CONTENT_TYPE_LATEST)


@system_bp.route("/api/system-stats", methods=["GET"])
@require_auth
def system_stats():
    camera_service().ensure_runtime_states()
    payload = health_service().system_stats(camera_states=camera_states.all())
    return jsonify(payload)


@system_bp.route("/api/simulator-stats", methods=["GET"])
@require_auth
def simulator_stats():
    sim = simulator()
    if sim is None:
        return jsonify({"running": False, "message": "simulator not initialized"}), 200
    return jsonify(sim.get_stats())


@system_bp.route("/api/offline-mode", methods=["GET"])
@require_auth
def get_offline_mode():
    offline = get_offline_mode_state()
    return jsonify({"offline_mode": offline, "status": "offline" if offline else "online"})


@system_bp.route("/api/offline-mode", methods=["POST"])
@require_role("admin")
def toggle_offline_mode():
    data = require_json_object(required=False)
    explicit = get_bool(data, "offline_mode", default=None)
    current = get_offline_mode_state()
    new_state = explicit if explicit is not None else (not current)

    if bool(flag("online_mode_locked")) and bool(new_state):
        set_offline_mode_state(False)
        return (
            jsonify(
                {
                    "success": False,
                    "offline_mode": False,
                    "status": "online",
                    "message": "ONLINE mode is locked by server configuration",
                }
            ),
            409,
        )

    set_offline_mode_state(bool(new_state))
    status_msg = "OFFLINE: AI incident detection PAUSED" if new_state else "ONLINE: AI incident detection ACTIVE"
    return jsonify(
        {
            "success": True,
            "offline_mode": bool(new_state),
            "status": "offline" if new_state else "online",
            "message": status_msg,
        }
    )


@system_bp.route("/api/feedback", methods=["GET"])
@require_role("admin")
def get_feedback_logs():
    return jsonify(health_service().list_feedback())


@system_bp.route("/api/demo/reset", methods=["POST"])
@require_role("admin")
def reset_demo():
    """Wipe transient demo state so a rehearsal can restart from zero.

    Clears incidents, dispatches, actions, artifacts, demo bookings and the
    smoothing window. Demo users are re-seeded so the standard
    admin/officer/security accounts are guaranteed present. Media + reports
    are kept by default so on-disk evidence from prior runs is not destroyed
    unintentionally — operators can opt in via the request body flags.

    Available only in demo_local runtime mode to keep production safe.
    """
    if runtime_mode() != "demo_local":
        raise_api_error(
            403,
            "demo_reset_not_allowed",
            "Demo reset is only available in demo_local runtime mode.",
        )

    data = require_json_object(required=False)
    include_media = bool(get_bool(data, "include_media", default=False))
    include_reports = bool(get_bool(data, "include_reports", default=False))

    from backend.services.demo_seed_service import reset_demo_state
    from backend.utils.smoothing import reset_smoothing

    summary = reset_demo_state(
        project_root=project_root(),
        include_media=include_media,
        include_reports=include_reports,
    )
    reset_smoothing()

    # Tell connected clients to drop their incident list so the dashboard
    # visibly clears the moment the reset returns.
    try:
        socketio_instance().emit("incidents_cleared", {"by": "demo_reset"})
    except Exception:  # pragma: no cover - socketio optional in unit tests
        pass

    return jsonify({"success": True, "summary": summary})
