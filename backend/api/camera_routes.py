from __future__ import annotations

from flask import Blueprint, jsonify, request

from backend.api.common import get_bool, get_string, require_json_object, raise_api_error
from backend.api.logging_context import bind_log_context
from backend.api.security import current_user_id, current_user_role, require_auth, require_role
from backend.api.state import camera_service

camera_bp = Blueprint("camera_api", __name__)


def _enforce_camera_scope(camera_id: str) -> None:
    visible = camera_service().visible_camera_ids(
        user_id=current_user_id(),
        role=current_user_role(),
    )
    if visible is None:
        return
    if camera_id not in visible:
        raise_api_error(404, "camera_not_found", "Camera not found")


@camera_bp.route("/api/live-status", methods=["GET"])
@require_auth
def live_status():
    return jsonify(
        camera_service().live_status(user_id=current_user_id(), role=current_user_role())
    )


@camera_bp.route("/api/cameras", methods=["GET"])
@require_auth
def list_cameras():
    return jsonify(
        camera_service().list_cameras(user_id=current_user_id(), role=current_user_role())
    )


@camera_bp.route("/api/cameras/<camera_id>", methods=["GET"])
@require_auth
def get_camera(camera_id: str):
    bind_log_context(camera_id=camera_id)
    _enforce_camera_scope(camera_id)
    camera = camera_service().get_camera(camera_id)
    if not camera:
        raise_api_error(404, "camera_not_found", "Camera not found")
    return jsonify(camera)


@camera_bp.route("/api/cameras", methods=["POST"])
@require_role("admin")
def create_camera():
    data = require_json_object()
    camera_id = get_string(data, "id", required=True, allow_blank=False)
    name = get_string(data, "name", default=camera_id, allow_blank=False)
    location = get_string(data, "location", default=f"Camera {camera_id}", allow_blank=False)
    enabled = get_bool(data, "enabled", default=True)
    bind_log_context(camera_id=camera_id)
    try:
        payload = camera_service().create_camera(
            camera_id=camera_id,
            name=name,
            location=location,
            enabled=bool(enabled),
        )
    except ValueError as exc:
        raise_api_error(409, "camera_exists", str(exc))
    return jsonify(payload), 201


@camera_bp.route("/api/cameras/<camera_id>", methods=["PATCH", "PUT"])
@require_auth
def update_camera(camera_id: str):
    data = require_json_object(required=False)
    bind_log_context(camera_id=camera_id, source_id=data.get("active_source_id"))

    actor_role = current_user_role()
    if actor_role != "admin":
        existing = camera_service().get_camera(camera_id)
        if not existing:
            raise_api_error(404, "camera_not_found", "Camera not found")
        if actor_role != "officer" or existing.get("owner_user_id") != current_user_id():
            raise_api_error(403, "forbidden", "Forbidden")
        admin_only_fields = {"owner_user_id", "site_id", "enabled", "active_source_id"}
        forbidden_fields = admin_only_fields & set(data.keys())
        if forbidden_fields:
            raise_api_error(
                403,
                "forbidden_camera_field",
                "Officers cannot modify these fields.",
                {"fields": sorted(forbidden_fields)},
            )

    name = get_string(data, "name", default="", allow_blank=True) if "name" in data else None
    location = get_string(data, "location", default="", allow_blank=True) if "location" in data else None
    active_source_id = (
        get_string(data, "active_source_id", default="", allow_blank=True)
        if "active_source_id" in data
        else None
    )
    detection_profile = (
        get_string(
            data,
            "detection_profile",
            default="",
            allow_blank=True,
            lowercase=True,
            allowed={"violence", "crash", "fire", "all"},
        )
        if "detection_profile" in data
        else None
    )
    site_id = get_string(data, "site_id", default="", allow_blank=True) if "site_id" in data else None
    owner_user_id = (
        get_string(data, "owner_user_id", default="", allow_blank=True)
        if "owner_user_id" in data
        else None
    )
    try:
        payload = camera_service().update_camera(
            camera_id,
            name=name or None,
            location=location or None,
            enabled=get_bool(data, "enabled", default=None),
            active_source_id=active_source_id or None,
            detection_profile=detection_profile or None,
            site_id=site_id,
            owner_user_id=owner_user_id,
        )
    except KeyError:
        raise_api_error(404, "camera_not_found", "Camera not found")
    except ValueError as exc:
        raise_api_error(400, "invalid_camera_update", str(exc))
    return jsonify(payload)


@camera_bp.route("/api/cameras/<camera_id>", methods=["DELETE"])
@require_role("admin")
def delete_camera(camera_id: str):
    bind_log_context(camera_id=camera_id)
    deleted = camera_service().delete_camera(camera_id)
    if not deleted:
        raise_api_error(404, "camera_not_found", "Camera not found")
    return jsonify({"ok": True, "id": camera_id})


@camera_bp.route("/api/cameras/<camera_id>/access", methods=["GET"])
@require_role("admin")
def list_camera_access(camera_id: str):
    bind_log_context(camera_id=camera_id)
    from sqlalchemy import select as _select

    from backend.db import OfficerCameraAccess, get_session

    Session = get_session()
    with Session() as session:
        rows = session.scalars(
            _select(OfficerCameraAccess).where(OfficerCameraAccess.camera_id == camera_id)
        ).all()
        return jsonify([row.to_dict() for row in rows])


@camera_bp.route("/api/cameras/<camera_id>/access", methods=["POST"])
@require_role("admin")
def grant_camera_access(camera_id: str):
    import uuid as _uuid

    from sqlalchemy import select as _select

    from backend.db import Camera, OfficerCameraAccess, User, get_session

    data = require_json_object()
    user_id = get_string(data, "user_id", required=True, allow_blank=False)
    scope = get_string(
        data,
        "scope",
        default="view",
        lowercase=True,
        allowed={"view", "operate"},
    )
    bind_log_context(camera_id=camera_id, user_id=user_id)

    Session = get_session()
    with Session() as session:
        if not session.get(Camera, camera_id):
            raise_api_error(404, "camera_not_found", "Camera not found")
        if not session.get(User, user_id):
            raise_api_error(404, "user_not_found", "User not found")
        existing = session.scalars(
            _select(OfficerCameraAccess)
            .where(OfficerCameraAccess.camera_id == camera_id)
            .where(OfficerCameraAccess.user_id == user_id)
        ).first()
        if existing:
            existing.scope = scope
            row = existing
        else:
            row = OfficerCameraAccess(
                id=f"OCA-{_uuid.uuid4().hex[:16].upper()}",
                user_id=user_id,
                camera_id=camera_id,
                scope=scope,
                granted_by_id=current_user_id() or None,
            )
            session.add(row)
        session.commit()
        session.refresh(row)
        return jsonify(row.to_dict()), 201


@camera_bp.route("/api/cameras/<camera_id>/access/<user_id>", methods=["DELETE"])
@require_role("admin")
def revoke_camera_access(camera_id: str, user_id: str):
    from sqlalchemy import select as _select

    from backend.db import OfficerCameraAccess, get_session

    bind_log_context(camera_id=camera_id, user_id=user_id)
    Session = get_session()
    with Session() as session:
        row = session.scalars(
            _select(OfficerCameraAccess)
            .where(OfficerCameraAccess.camera_id == camera_id)
            .where(OfficerCameraAccess.user_id == user_id)
        ).first()
        if not row:
            raise_api_error(404, "access_not_found", "Access grant not found")
        session.delete(row)
        session.commit()
        return jsonify({"ok": True})


@camera_bp.route("/api/sources", methods=["GET"])
@require_auth
def list_sources():
    camera_id = (request.args.get("camera_id") or "").strip() or None
    if camera_id:
        bind_log_context(camera_id=camera_id)
        _enforce_camera_scope(camera_id)
    sources = camera_service().list_sources(camera_id=camera_id)
    visible = camera_service().visible_camera_ids(
        user_id=current_user_id(),
        role=current_user_role(),
    )
    if visible is not None:
        sources = [source for source in sources if source.get("camera_id") in visible]
    return jsonify(sources)


@camera_bp.route("/api/sources/<source_id>", methods=["GET"])
@require_auth
def get_source(source_id: str):
    bind_log_context(source_id=source_id)
    source = camera_service().get_source(source_id)
    if not source:
        raise_api_error(404, "source_not_found", "Source not found")
    bind_log_context(camera_id=source.get("camera_id"))
    _enforce_camera_scope(str(source.get("camera_id") or ""))
    return jsonify(source)


@camera_bp.route("/api/sources", methods=["POST"])
@require_role("admin")
def create_source():
    data = require_json_object()
    camera_id = get_string(data, "camera_id", required=True, allow_blank=False)
    kind = get_string(
        data,
        "kind",
        required=True,
        lowercase=True,
        allowed={"simulator", "upload_mp4", "webcam", "rtsp"},
    )
    label = get_string(data, "label", default=f"{camera_id} {kind}", allow_blank=False)
    uri = get_string(data, "uri", default="", allow_blank=True) or None
    device_name = get_string(data, "device_name", default="", allow_blank=True) or None
    enabled = get_bool(data, "enabled", default=True)
    is_primary = get_bool(data, "is_primary", default=False)
    bind_log_context(camera_id=camera_id)
    try:
        payload = camera_service().create_source(
            camera_id=camera_id,
            label=label,
            kind=kind,
            uri=uri,
            device_name=device_name,
            enabled=bool(enabled),
            is_primary=bool(is_primary),
        )
    except ValueError as exc:
        raise_api_error(400, "invalid_source", str(exc))
    return jsonify(payload), 201


@camera_bp.route("/api/sources/<source_id>", methods=["PATCH", "PUT"])
@require_role("admin")
def update_source(source_id: str):
    data = require_json_object(required=False)
    bind_log_context(source_id=source_id)
    label = get_string(data, "label", default="", allow_blank=True) if "label" in data else None
    kind = (
        get_string(
            data,
            "kind",
            default="",
            allow_blank=True,
            lowercase=True,
            allowed={"simulator", "upload_mp4", "webcam", "rtsp"},
        )
        if "kind" in data
        else None
    )
    uri = get_string(data, "uri", default="", allow_blank=True) if "uri" in data else None
    device_name = get_string(data, "device_name", default="", allow_blank=True) if "device_name" in data else None
    try:
        payload = camera_service().update_source(
            source_id,
            label=label or None,
            kind=kind or None,
            uri=uri or None,
            device_name=device_name or None,
            enabled=get_bool(data, "enabled", default=None),
            is_primary=get_bool(data, "is_primary", default=None),
        )
    except KeyError:
        raise_api_error(404, "source_not_found", "Source not found")
    except ValueError as exc:
        raise_api_error(400, "invalid_source_update", str(exc))
    bind_log_context(camera_id=payload.get("camera_id"))
    return jsonify(payload)


@camera_bp.route("/api/sources/<source_id>", methods=["DELETE"])
@require_role("admin")
def delete_source(source_id: str):
    bind_log_context(source_id=source_id)
    deleted = camera_service().delete_source(source_id)
    if not deleted:
        raise_api_error(404, "source_not_found", "Source not found")
    return jsonify({"ok": True, "id": source_id})


@camera_bp.route("/api/sources/<source_id>/start", methods=["POST"])
@require_role("admin")
def start_source(source_id: str):
    require_json_object(required=False)
    bind_log_context(source_id=source_id)
    try:
        payload = camera_service().start_source(source_id)
    except KeyError:
        raise_api_error(404, "source_not_found", "Source not found")
    except ValueError as exc:
        raise_api_error(400, "source_start_failed", str(exc))
    bind_log_context(camera_id=payload.get("camera_id"))
    return jsonify(payload)


@camera_bp.route("/api/sources/<source_id>/stop", methods=["POST"])
@require_role("admin")
def stop_source(source_id: str):
    require_json_object(required=False)
    bind_log_context(source_id=source_id)
    payload = camera_service().stop_source(source_id)
    return jsonify(payload)


@camera_bp.route("/api/sources/<source_id>/restart", methods=["POST"])
@require_role("admin")
def restart_source(source_id: str):
    require_json_object(required=False)
    bind_log_context(source_id=source_id)
    try:
        payload = camera_service().restart_source(source_id)
    except KeyError:
        raise_api_error(404, "source_not_found", "Source not found")
    except ValueError as exc:
        raise_api_error(400, "source_restart_failed", str(exc))
    return jsonify(payload)


@camera_bp.route("/api/sources/<source_id>/disable", methods=["POST"])
@require_role("admin")
def disable_source(source_id: str):
    require_json_object(required=False)
    bind_log_context(source_id=source_id)
    try:
        payload = camera_service().set_source_enabled(source_id, False)
    except KeyError:
        raise_api_error(404, "source_not_found", "Source not found")
    return jsonify(payload)


@camera_bp.route("/api/sources/<source_id>/enable", methods=["POST"])
@require_role("admin")
def enable_source(source_id: str):
    require_json_object(required=False)
    bind_log_context(source_id=source_id)
    try:
        payload = camera_service().set_source_enabled(source_id, True)
    except KeyError:
        raise_api_error(404, "source_not_found", "Source not found")
    return jsonify(payload)


@camera_bp.route("/api/stream/<camera_id>", methods=["GET"])
@camera_bp.route("/api/streams/<camera_id>/live", methods=["GET"])
@require_auth
def get_camera_stream(camera_id: str):
    bind_log_context(camera_id=camera_id)
    _enforce_camera_scope(camera_id)
    payload = camera_service().get_stream_payload(camera_id)
    if payload.get("status") == "unavailable" and payload.get("message") == "Camera not found.":
        raise_api_error(404, "camera_not_found", "Camera not found")
    return jsonify(payload)
