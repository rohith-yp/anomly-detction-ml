from __future__ import annotations

from pathlib import Path

from flask import Blueprint, jsonify, request, send_from_directory

from backend.api.common import get_bool, get_string, require_json_object, raise_api_error
from backend.api.logging_context import bind_log_context
from backend.api.security import require_auth
from backend.api.state import camera_service, flag, process_video_fn
from backend.config import ACCIDENT_THRESHOLD, FIRE_THRESHOLD, VIOLENCE_THRESHOLD
from backend.services.incident_storage import add_incident

stream_bp = Blueprint("stream_api", __name__)


def _normalized_event(event: str | None) -> str:
    value = (event or "").strip().lower()
    if value in {"traffic", "car_crash"}:
        return "crash"
    return value


def _threshold_for_event(event: str) -> float:
    if event == "violence":
        return float(VIOLENCE_THRESHOLD)
    if event == "crash":
        return float(ACCIDENT_THRESHOLD)
    if event == "fire":
        return float(FIRE_THRESHOLD)
    return 1.1


def _incident_candidates(result: dict) -> list[dict]:
    candidates = result.get("incident_candidates")
    if isinstance(candidates, list) and candidates:
        return [item for item in candidates if isinstance(item, dict)]
    return [result] if isinstance(result, dict) else []


def _build_upload_incidents(camera_id: str, source_id: str | None, video_path: str, result: dict) -> list[dict]:
    incidents: list[dict] = []
    seen: set[tuple[str, str | None]] = set()

    for candidate in _incident_candidates(result):
        event = _normalized_event(candidate.get("event") or candidate.get("task"))
        confidence = float(candidate.get("confidence") or 0.0)
        threshold = candidate.get("threshold")
        try:
            threshold_value = float(threshold) if threshold is not None else _threshold_for_event(event)
        except (TypeError, ValueError):
            threshold_value = _threshold_for_event(event)

        if event not in {"violence", "crash", "fire"}:
            continue
        if not candidate.get("is_incident") and confidence < threshold_value:
            continue

        incident_key = (event, str(candidate.get("model_id") or candidate.get("model") or ""))
        if incident_key in seen:
            continue

        incidents.append(
            add_incident(
                camera_id=camera_id,
                event_type=event,
                confidence=confidence,
                video_path=video_path,
                model=candidate.get("model_name") or candidate.get("model") or result.get("model", "unknown"),
                extra={
                    "origin": "upload_process",
                    "task": candidate.get("task") or event,
                    "runtime": candidate.get("runtime"),
                    "model_id": candidate.get("model_id"),
                    "health_state": candidate.get("health_state"),
                },
                source_id=source_id,
                create_evidence=True,
            )
        )
        seen.add(incident_key)

    return incidents


@stream_bp.route("/api/process-demo", methods=["POST"])
@require_auth
def process_demo():
    if not flag("demo_features_enabled"):
        raise_api_error(410, "demo_features_disabled", "Demo endpoints are disabled")

    data = require_json_object(required=False)
    camera_id = get_string(data, "camera_id", default="CAM-042", allow_blank=False)
    simulator_expr = get_string(data, "simulator_uri", default="lavfi:testsrc2=size=1280x720:rate=15", allow_blank=False)
    bind_log_context(camera_id=camera_id)

    payload = camera_service().create_source(
        camera_id=camera_id,
        label=f"{camera_id} Demo Simulator",
        kind="simulator",
        uri=simulator_expr,
        enabled=True,
        is_primary=True,
    )
    camera_service().start_source(payload["id"])
    return jsonify({"status": "started", "source": camera_service().get_source(payload["id"])})


@stream_bp.route("/api/process-batch", methods=["POST"])
@require_auth
def process_batch():
    if not flag("demo_features_enabled"):
        raise_api_error(410, "demo_features_disabled", "Demo endpoints are disabled")

    require_json_object(required=False)
    started = []
    for camera in camera_service().list_cameras():
        source_id = camera.get("active_source_id")
        if not source_id:
            continue
        try:
            started.append(camera_service().restart_source(source_id))
        except Exception as exc:
            started.append({"id": source_id, "camera_id": camera["id"], "error": str(exc)})
    return jsonify({"status": "restarted", "sources": started})


@stream_bp.route("/api/process-video", methods=["POST"])
@stream_bp.route("/api/uploads/process", methods=["POST"])
@require_auth
def process_custom_video():
    camera_id = (request.form.get("camera_id") or "").strip()
    if not camera_id:
        data = require_json_object(required=False)
        camera_id = get_string(data, "camera_id", default="CAM-042", allow_blank=False)
    bind_log_context(camera_id=camera_id)

    upload_source = None
    saved_upload = None
    requested_video = ""
    persist_incident = True

    if "file" in request.files:
        upload = request.files["file"]
        if not upload.filename:
            raise_api_error(400, "missing_upload_file", "No file selected")
        saved_upload = camera_service().store_upload(camera_id=camera_id, file_storage=upload)
        requested_video = saved_upload["absolute_path"]
        upload_source = camera_service().create_upload_source(
            camera_id=camera_id,
            upload_relative_path=saved_upload["relative_path"],
            label=Path(saved_upload["filename"]).stem,
        )
        persist_incident = (request.form.get("persist_incident") or "true").strip().lower() not in {"0", "false", "no"}
    else:
        data = require_json_object(required=False)
        requested_video = get_string(data, "video_path", default="", allow_blank=True)
        persist_incident = bool(get_bool(data, "persist_incident", default=True))
        if requested_video:
            resolved = camera_service().resolve_video_path(requested_video, camera_id)
            if not resolved:
                raise_api_error(400, "invalid_video_path", "Invalid or missing video_path")
            requested_video = resolved
            upload_source = camera_service().create_upload_source(
                camera_id=camera_id,
                upload_relative_path=camera_service().resolve_video_path(requested_video, camera_id) or requested_video,
                label=Path(requested_video).stem,
            )

    if not requested_video:
        raise_api_error(400, "missing_upload", "Provide a multipart file upload or a valid video_path")

    result = process_video_fn()(camera_id, requested_video)
    bind_log_context(model_id=result.get("model"), source_id=upload_source.get("id") if upload_source else None)
    if not result.get("success", False):
        raise_api_error(500, "video_processing_failed", result.get("error") or "Video processing failed", {"camera_id": camera_id})

    incidents = _build_upload_incidents(
        camera_id=camera_id,
        source_id=upload_source.get("id") if upload_source else None,
        video_path=requested_video,
        result=result,
    ) if persist_incident else []

    return jsonify(
        {
            "status": "processed",
            "camera_id": camera_id,
            "source": upload_source,
            "upload": saved_upload,
            "result": result,
            "incident": incidents[0] if incidents else None,
            "incidents": incidents,
        }
    )


@stream_bp.route("/api/sources/<source_id>/detect", methods=["POST"])
@require_auth
def detect_recorded_source(source_id: str):
    data = require_json_object(required=False)
    bind_log_context(source_id=source_id)

    source = camera_service().get_source(source_id)
    if not source:
        raise_api_error(404, "source_not_found", "Source not found")
    if source.get("kind") != "upload_mp4":
        raise_api_error(
            400,
            "unsupported_detection_source",
            "Recorded detection is currently supported only for upload_mp4 sources.",
        )

    camera_id = str(source.get("camera_id") or "").strip()
    if not camera_id:
        raise_api_error(400, "invalid_source_camera", "The source is missing its camera binding.")

    resolved_video = camera_service().resolve_video_path(str(source.get("uri") or ""), camera_id)
    if not resolved_video:
        raise_api_error(
            400,
            "source_video_missing",
            "The recorded video file for this source could not be resolved.",
        )

    persist_incident = bool(get_bool(data, "persist_incident", default=True))
    bind_log_context(camera_id=camera_id)

    result = process_video_fn()(camera_id, resolved_video)
    bind_log_context(model_id=result.get("model"))
    if not result.get("success", False):
        raise_api_error(
            500,
            "video_processing_failed",
            result.get("error") or "Video processing failed",
            {"camera_id": camera_id, "source_id": source_id},
        )

    incidents = _build_upload_incidents(
        camera_id=camera_id,
        source_id=source_id,
        video_path=resolved_video,
        result=result,
    ) if persist_incident else []

    return jsonify(
        {
            "status": "processed",
            "camera_id": camera_id,
            "source": source,
            "result": result,
            "incident": incidents[0] if incidents else None,
            "incidents": incidents,
            "video_path": resolved_video,
        }
    )


@stream_bp.route("/api/media/<path:filename>", methods=["GET"])
@stream_bp.route("/videos/<path:filename>", methods=["GET"])
def serve_video(filename: str):
    resolved = camera_service().resolve_served_media(filename)
    if not resolved:
        raise_api_error(404, "video_not_found", "Video file not found")
    return send_from_directory(str(resolved.parent), resolved.name)
