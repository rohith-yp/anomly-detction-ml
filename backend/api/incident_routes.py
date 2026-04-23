from __future__ import annotations

from flask import Blueprint, jsonify, request

from backend.api.common import ValidationError, get_int, get_string, require_json_object, raise_api_error
from backend.api.logging_context import bind_log_context
from backend.api.security import current_user_id, require_auth, require_role
from backend.api.state import camera_service, report_service, socketio_instance
from backend.services.incident_storage import (
    add_incident_comment,
    ack_all_incidents,
    acknowledge_incident,
    clear_incidents,
    dispatch_incident,
    get_incident_actions,
    get_incident_by_id,
    get_incident_stats,
    get_incidents,
    list_security_roster,
    mark_incident_resolved,
    save_incident_feedback,
)

incident_bp = Blueprint("incident_api", __name__)


def _emit_incident_update(incident: dict) -> None:
    socketio_instance().emit("incident_update", incident)


@incident_bp.route("/api/incidents/<incident_id>", methods=["GET"])
@require_auth
def api_get_incident(incident_id: str):
    bind_log_context(incident_id=incident_id)
    incident = get_incident_by_id(incident_id)
    if not incident:
        raise_api_error(404, "incident_not_found", "Incident not found")
    bind_log_context(camera_id=incident.get("cameraId"), source_id=incident.get("source_id"), model_id=incident.get("model_registry_id") or incident.get("model"))
    return jsonify(incident)


@incident_bp.route("/api/incidents/<incident_id>/actions", methods=["GET"])
@require_auth
def api_get_incident_actions(incident_id: str):
    bind_log_context(incident_id=incident_id)
    incident = get_incident_by_id(incident_id)
    if not incident:
        raise_api_error(404, "incident_not_found", "Incident not found")
    return jsonify(get_incident_actions(incident_id))


@incident_bp.route("/api/incidents/<incident_id>/resolve", methods=["POST"])
@require_role("admin", "security", "officer")
def api_resolve_incident(incident_id: str):
    bind_log_context(incident_id=incident_id)
    data = require_json_object(required=False)
    resolution_type = get_string(
        data,
        "resolution_type",
        default="resolved",
        lowercase=True,
        allowed={"resolved", "rejected", "not_resolved", "dismissed"},
    )
    note = get_string(data, "note", default="", allow_blank=True) or None

    try:
        success = mark_incident_resolved(incident_id, resolution_type, actor_id=current_user_id(), note=note)
    except ValueError as exc:
        raise_api_error(409, "invalid_incident_transition", str(exc))
    if not success:
        raise_api_error(404, "incident_not_found", "Incident not found")

    updated_incident = get_incident_by_id(incident_id)
    if updated_incident:
        bind_log_context(camera_id=updated_incident.get("cameraId"), source_id=updated_incident.get("source_id"))
        _emit_incident_update(updated_incident)
    return jsonify(
        {
            "success": True,
            "id": incident_id,
            "resolution_type": updated_incident.get("resolution_type") if updated_incident else resolution_type,
            "note": note,
            "incident": updated_incident,
        }
    )


@incident_bp.route("/api/incidents/<incident_id>/ack", methods=["POST"])
@require_role("admin", "security", "officer")
def api_ack_incident(incident_id: str):
    bind_log_context(incident_id=incident_id)
    require_json_object(required=False)
    user_id = current_user_id() or "unknown"
    try:
        success = acknowledge_incident(incident_id, user_id)
    except ValueError as exc:
        raise_api_error(409, "invalid_incident_transition", str(exc))
    if not success:
        raise_api_error(404, "incident_not_found", "Incident not found")

    updated_incident = get_incident_by_id(incident_id)
    if updated_incident:
        bind_log_context(camera_id=updated_incident.get("cameraId"), source_id=updated_incident.get("source_id"))
        _emit_incident_update(updated_incident)
    return jsonify({"success": True, "id": incident_id, "ack_by": user_id, "incident": updated_incident})


@incident_bp.route("/api/incidents/<incident_id>/feedback", methods=["POST"])
@require_role("admin", "security", "officer")
def api_incident_feedback(incident_id: str):
    bind_log_context(incident_id=incident_id)
    data = require_json_object()
    feedback_type = get_string(data, "feedback_type", required=True, lowercase=True, allowed={"confirm", "reject"})

    try:
        success = save_incident_feedback(incident_id, feedback_type, actor_id=current_user_id())
    except ValueError as exc:
        raise_api_error(409, "invalid_incident_transition", str(exc))
    if not success:
        raise_api_error(404, "incident_not_found", "Incident not found")

    updated_incident = get_incident_by_id(incident_id)
    if updated_incident:
        bind_log_context(camera_id=updated_incident.get("cameraId"), source_id=updated_incident.get("source_id"))
        _emit_incident_update(updated_incident)
    return jsonify({"success": True, "id": incident_id, "feedback": feedback_type, "incident": updated_incident})


@incident_bp.route("/api/incidents/<incident_id>/comment", methods=["POST"])
@require_role("admin", "security", "officer")
def api_comment_incident(incident_id: str):
    bind_log_context(incident_id=incident_id)
    data = require_json_object()
    comment = get_string(data, "comment", required=True, allow_blank=False)

    success = add_incident_comment(incident_id, comment, actor_id=current_user_id())
    if not success:
        raise_api_error(404, "incident_not_found", "Incident not found")

    updated_incident = get_incident_by_id(incident_id)
    if updated_incident:
        bind_log_context(camera_id=updated_incident.get("cameraId"), source_id=updated_incident.get("source_id"))
        _emit_incident_update(updated_incident)
    return jsonify({"success": True, "id": incident_id, "comment": comment, "incident": updated_incident})


@incident_bp.route("/api/incidents/<incident_id>/dispatch", methods=["POST"])
@require_role("admin", "officer")
def api_dispatch_incident(incident_id: str):
    bind_log_context(incident_id=incident_id)
    data = require_json_object()
    security_id = get_string(data, "security_id", required=True, allow_blank=False)

    try:
        success = dispatch_incident(incident_id, security_id, actor_id=current_user_id())
    except ValueError as exc:
        raise_api_error(400, "invalid_dispatch_target", str(exc))
    if not success:
        raise_api_error(404, "incident_not_found", "Incident not found")

    updated_incident = get_incident_by_id(incident_id)
    if updated_incident:
        bind_log_context(camera_id=updated_incident.get("cameraId"), source_id=updated_incident.get("source_id"))
        _emit_incident_update(updated_incident)
    return jsonify(
        {
            "success": True,
            "id": incident_id,
            "dispatched_to": updated_incident.get("dispatched_to", []) if updated_incident else [security_id],
            "incident": updated_incident,
        }
    )


@incident_bp.route("/api/incidents/ack-all", methods=["POST"])
@require_role("admin", "security", "officer")
def api_ack_all_incidents():
    require_json_object(required=False)
    user_id = current_user_id() or "unknown"
    count = ack_all_incidents(user_id)
    sim = socketio_instance()
    sim.emit("incidents_cleared", {"by": user_id})
    return jsonify({"success": True, "count": count, "ack_by": user_id})


@incident_bp.route("/api/incidents", methods=["GET"])
@incident_bp.route("/api/notifications", methods=["GET"])
@require_auth
def api_notifications():
    limit_raw = request.args.get("limit", "100")
    try:
        limit = max(1, min(int(limit_raw), 500))
    except ValueError as exc:
        raise ValidationError("Query parameter 'limit' must be an integer.", {"field": "limit"}) from exc
    return jsonify(get_incidents(limit=limit))


@incident_bp.route("/api/security", methods=["GET"])
@require_auth
def api_security_roster():
    return jsonify(list_security_roster())


@incident_bp.route("/api/incidents/stats", methods=["GET"])
@require_auth
def api_incident_stats():
    return jsonify(get_incident_stats())


@incident_bp.route("/api/incidents/clear", methods=["POST"])
@require_role("admin")
def api_clear_incidents():
    require_json_object(required=False)
    clear_incidents()
    socketio_instance().emit("incidents_cleared", {"by": "system"})
    return jsonify({"success": True, "message": "All incidents cleared and detection reset"})


@incident_bp.route("/api/search", methods=["GET"])
@require_auth
def global_search():
    query = (request.args.get("q") or "").lower()
    event_type = request.args.get("type")
    camera_id = request.args.get("camera")
    status = request.args.get("status")
    start = request.args.get("start")
    end = request.args.get("end")
    results = []

    def parse_time(ts):
        from datetime import datetime

        try:
            return datetime.fromisoformat(ts)
        except Exception:
            return None

    incidents = get_incidents(limit=500)
    for incident in incidents:
        if event_type and event_type not in (incident.get("type", "") or incident.get("event", "")):
            continue
        incident_camera = incident.get("cameraId") or incident.get("camera_id") or incident.get("camera") or ""
        if camera_id and camera_id != incident_camera:
            continue
        if status and status != incident.get("status", ""):
            continue
        if start or end:
            ts = incident.get("timestamp")
            if ts:
                parsed_ts = parse_time(ts) if isinstance(ts, str) else None
                if start:
                    t0 = parse_time(start)
                    if parsed_ts and t0 and parsed_ts < t0:
                        continue
                if end:
                    t1 = parse_time(end)
                    if parsed_ts and t1 and parsed_ts > t1:
                        continue
        if query and not (
            query in str(incident.get("type", "")).lower()
            or query in str(incident.get("location", "")).lower()
            or query in str(incident_camera).lower()
        ):
            continue
        results.append(
            {
                "id": incident.get("id", ""),
                "type": "incident",
                "title": incident.get("type", "Unknown Incident"),
                "subtitle": f"{incident.get('location', 'Unknown')} | {incident_camera or 'Unknown'}",
                "timestamp": incident.get("timestamp", ""),
                "severity": incident.get("severity", ""),
            }
        )

    results.extend(report_service().search_reports(query=query, report_type=event_type))

    for camera in camera_service().list_cameras():
        cam_id = camera.get("id", "")
        if camera_id and camera_id != cam_id:
            continue
        if event_type and event_type != camera.get("event", ""):
            continue
        if query and query not in cam_id.lower():
            continue
        results.append(
            {
                "id": cam_id,
                "type": "camera",
                "title": cam_id,
                "subtitle": f"Status: {camera.get('event', 'normal').title()} | {camera.get('last_update', '')}",
                "status": camera.get("event", "normal"),
            }
        )

    return jsonify({"results": results[:50], "count": len(results[:50])})
