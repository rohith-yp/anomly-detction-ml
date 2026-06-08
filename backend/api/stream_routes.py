from __future__ import annotations

import logging
import subprocess
import time
from pathlib import Path

import cv2
from flask import Blueprint, jsonify, request, send_from_directory


from backend.api.common import get_bool, get_string, require_json_object, raise_api_error
from backend.api.logging_context import bind_log_context
from backend.api.security import require_auth, require_role
from backend.api.state import camera_service, flag, process_video_fn
from backend.config import (
    ACCIDENT_THRESHOLD,
    FIRE_THRESHOLD,
    LIVE_WEBCAM_INCIDENT_COOLDOWN_SECONDS,
    VIOLENCE_THRESHOLD,
)
from backend.services.incident_storage import add_incident

stream_bp = Blueprint("stream_api", __name__)

# Per-camera throttle for the browser-webcam live demo. Keyed by camera_id, the
# value is the epoch time before which no new incident should be persisted for
# that camera. The overlay/verdict still updates every clip; only the DB
# incident write is gated, mirroring the live-HLS `_live_incident_blocked_until`
# pattern in camera_source_service.py.
_webcam_incident_blocked_until: dict[str, float] = {}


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
    # The orchestrator always returns an "incident_candidates" list reflecting
    # its gating/arbitration decision (it may be empty when a detection was
    # gated out, e.g. a phantom crash). Trust it verbatim — do NOT fall back to
    # rebuilding an incident from the headline, or gated detections would be
    # re-persisted here. The [result] fallback is only for legacy callers that
    # never populate the key AND already flagged an incident.
    candidates = result.get("incident_candidates")
    if isinstance(candidates, list):
        return [item for item in candidates if isinstance(item, dict)]
    return [result] if isinstance(result, dict) and result.get("is_incident") else []


def _optional_int(value) -> int | None:
    try:
        parsed = int(value or 0)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _people_count_payload(result: dict) -> dict:
    metadata = result.get("metadata")
    people_metadata = metadata.get("people_count") if isinstance(metadata, dict) else None
    if not isinstance(people_metadata, dict):
        people_metadata = {}

    peak_count = _optional_int(result.get("people_peak_count") or people_metadata.get("peak_people_count"))
    avg_count = _optional_int(result.get("people_count") or people_metadata.get("people_count"))
    unique_count = _optional_int(result.get("people_unique_count") or people_metadata.get("unique_count"))
    headline = peak_count or unique_count or avg_count
    if not headline:
        return {}

    person_word = "person" if headline == 1 else "people"
    payload = {
        "people_count": headline,
        "label": f"Violence incident involving {headline} {person_word}",
    }
    if peak_count:
        payload["people_peak_count"] = peak_count
    if unique_count:
        payload["people_unique_count"] = unique_count
    people_confidence = result.get("people_confidence")
    if people_confidence is not None:
        payload["people_confidence"] = people_confidence
    return payload


def _vehicle_count_payload(result: dict) -> dict:
    metadata = result.get("metadata")
    vehicle_metadata = metadata.get("vehicle_count") if isinstance(metadata, dict) else None
    if not isinstance(vehicle_metadata, dict):
        vehicle_metadata = {}

    unique_count = _optional_int(result.get("vehicle_unique_count") or vehicle_metadata.get("unique_count"))
    peak_count = _optional_int(result.get("vehicle_peak_count") or vehicle_metadata.get("peak_vehicle_count"))
    avg_count = _optional_int(result.get("vehicle_count") or vehicle_metadata.get("vehicle_count"))
    headline = unique_count or peak_count or avg_count
    if not headline:
        return {}

    vehicle_word = "vehicle" if headline == 1 else "vehicles"
    payload = {
        "vehicle_count": headline,
        "label": f"Crash incident involving {headline} {vehicle_word}",
    }
    if unique_count:
        payload["vehicle_unique_count"] = unique_count
    if peak_count:
        payload["vehicle_peak_count"] = peak_count
    vehicle_confidence = result.get("vehicle_confidence")
    if vehicle_confidence is not None:
        payload["vehicle_confidence"] = vehicle_confidence
    return payload


def _build_upload_incidents(
    camera_id: str,
    source_id: str | None,
    video_path: str,
    result: dict,
    create_evidence: bool = True,
) -> list[dict]:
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

        extra = {
            "origin": "upload_process",
            "task": candidate.get("task") or event,
            "runtime": candidate.get("runtime"),
            "model_id": candidate.get("model_id"),
            "health_state": candidate.get("health_state"),
        }
        if event == "violence":
            extra.update(_people_count_payload(result))
        elif event == "crash":
            extra.update(_vehicle_count_payload(result))

        incidents.append(
            add_incident(
                camera_id=camera_id,
                event_type=event,
                confidence=confidence,
                video_path=video_path,
                model=candidate.get("model_name") or candidate.get("model") or result.get("model", "unknown"),
                extra=extra,
                source_id=source_id,
                create_evidence=create_evidence,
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


_logger = logging.getLogger(__name__)


def _opencv_can_read(path: Path) -> bool:
    """Probe whether OpenCV (the bundled ffmpeg libs) decodes the file directly.

    Returns True only when the first frame decodes — `cap.isOpened()` alone
    returns True for some unsupported containers and then fails on the first
    read, which is the latency tax we want to avoid.
    """
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            return False
        ok, frame = cap.read()
        return bool(ok and frame is not None)
    finally:
        cap.release()


def _transcode_to_mp4(source: Path) -> Path:
    """Transcode to H.264 MP4 only when the recording cannot be read in-place.

    Webcam clips arrive as WebM (VP8/VP9); OpenCV can usually decode them
    directly via the bundled ffmpeg libraries. Re-encoding on every clip costs
    1-3 seconds of latency on CPU, which dominates the demo's perceived speed.
    Returns the original path when no transcode is needed or it fails.
    """
    suffix = source.suffix.lower()
    if suffix in {".mp4", ".mov"}:
        return source

    if _opencv_can_read(source):
        return source

    target = source.with_suffix(".mp4")
    try:
        completed = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source.resolve()),
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(target.resolve()),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if target.exists() and completed.returncode == 0:
            return target
        if completed.returncode != 0:
            _logger.warning(
                "webcam clip transcode failed (rc=%s): %s",
                completed.returncode,
                (completed.stderr or "").strip()[:300],
            )
    except (subprocess.SubprocessError, OSError) as exc:
        _logger.warning("webcam clip transcode raised: %s", exc)
        return source
    return source


@stream_bp.route("/api/demo/webcam-clip", methods=["POST"])
@require_role("admin")
def demo_webcam_clip():
    """Real-time browser webcam loop: each clip is uploaded here and inferred.

    The client posts a short clip (typically 3-5 seconds) via multipart 'file'.
    Optional form fields:
      - camera_id (default: DEMO-WEBCAM)
      - event_type: 'auto' | 'violence' | 'crash' | 'fire' (default 'auto')
      - persist_incident: 'true'|'false' (default 'true' for non-auto, 'true' for auto only when threshold met)
      - force: when 'true', persist an incident even if the model didn't cross threshold (only with explicit event_type)
    """
    if "file" not in request.files:
        raise_api_error(400, "missing_upload_file", "Multipart 'file' field is required")

    upload = request.files["file"]
    if not upload.filename:
        raise_api_error(400, "missing_upload_file", "No file selected")

    camera_id = (request.form.get("camera_id") or "").strip() or "DEMO-WEBCAM"
    requested_event = (request.form.get("event_type") or "auto").strip().lower()
    persist = (request.form.get("persist_incident") or "true").strip().lower() not in {"0", "false", "no"}
    force = (request.form.get("force") or "false").strip().lower() in {"1", "true", "yes", "on"}

    if requested_event not in {"auto", "violence", "crash", "fire"}:
        raise_api_error(400, "invalid_event_type", "event_type must be auto, violence, crash or fire")

    bind_log_context(camera_id=camera_id)

    if not camera_service().get_camera(camera_id):
        camera_service().create_camera(
            camera_id=camera_id,
            name=camera_id,
            location="Browser Webcam (Live Demo)",
            enabled=True,
        )

    if requested_event in {"violence", "crash", "fire"}:
        try:
            camera_service().update_camera(camera_id, detection_profile=requested_event)
        except Exception:
            pass
    elif requested_event == "auto":
        try:
            camera_service().update_camera(camera_id, detection_profile="all")
        except Exception:
            pass

    saved = camera_service().store_upload(camera_id=camera_id, file_storage=upload)
    saved_path = Path(saved["absolute_path"])
    transcoded_path = _transcode_to_mp4(saved_path)
    if transcoded_path != saved_path and transcoded_path.exists():
        try:
            saved_path.unlink(missing_ok=True)
        except OSError:
            pass
        saved_path = transcoded_path

    # Skip auxiliary detectors (people / vehicle counters) on the live webcam
    # path. They re-decode the clip and add 300-1000 ms each on CPU — fine
    # for recorded analysis, brutal for a live demo where every clip is short
    # and the user is watching latency tick. The bundled-clip demo path keeps
    # the auxiliary models on.
    #
    # Inference runs inline on the request's worker thread. Under the threading
    # server model (dev: socketio.run async_mode="threading"; prod: gunicorn
    # gthread worker) each request already has its own OS thread, so the blocking
    # torch call doesn't stall SocketIO heartbeats, health checks, or dashboard
    # polls — torch releases the GIL inside its C extensions during inference.
    result = process_video_fn()(
        camera_id,
        str(saved_path),
        skip_auxiliary=True,
        # The live webcam demo is violence-only: pin every clip to the violence
        # detector so no crash/fire model runs (those added ~2-3s/clip and
        # produced false-positive crash incidents on ordinary motion).
        only_task="violence",
    )

    # Throttle incident *persistence* for the live webcam loop. A fresh 1s clip
    # arrives every second; without a cooldown we would spam an incident per
    # second AND synchronously build ffmpeg evidence on each one — the latter
    # can wedge the request so the HTTP response never returns and the browser
    # loop freezes. The verdict/overlay below still updates on every clip; only
    # the DB incident write is gated, mirroring live-HLS `_live_incident_blocked_until`.
    now_ts = time.time()
    incident_blocked = now_ts < _webcam_incident_blocked_until.get(camera_id, 0.0)

    incidents: list[dict] = []
    if persist and not incident_blocked and result.get("success", True):
        # Evidence clips are pointless on a 1s webcam blob and the ffmpeg call
        # is the most likely thing to hang the loop, so never build them here.
        incidents = _build_upload_incidents(
            camera_id=camera_id,
            source_id=None,
            video_path=str(saved_path),
            result=result,
            create_evidence=False,
        )
        if not incidents and force and requested_event in {"violence", "crash", "fire"}:
            confidence = float(result.get("confidence") or 0.0)
            extra = {
                "origin": "demo_webcam",
                "forced": True,
                "task": requested_event,
                "model_id": result.get("model_id"),
                "runtime": result.get("runtime"),
            }
            if requested_event == "violence":
                extra.update(_people_count_payload(result))
            elif requested_event == "crash":
                extra.update(_vehicle_count_payload(result))
            incidents.append(
                add_incident(
                    camera_id=camera_id,
                    event_type=requested_event,
                    confidence=max(confidence, 0.5),
                    video_path=str(saved_path),
                    model=result.get("model") or "demo-webcam",
                    extra=extra,
                    create_evidence=False,
                )
            )

        # Arm the cooldown only once an incident was actually persisted, so a
        # long calm stretch doesn't suppress the first real detection.
        if incidents:
            _webcam_incident_blocked_until[camera_id] = now_ts + LIVE_WEBCAM_INCIDENT_COOLDOWN_SECONDS

    # Raw likelihood of the detected event class (violence/crash/fire prob in
    # [0, 1]). The frontend shows this as a live "threat score" meter so the
    # operator can see the model reacting to motion, instead of the NORMAL
    # confidence (= 1 - score) which always pins near 100% on a calm scene.
    _meta = result.get("metadata") if isinstance(result.get("metadata"), dict) else {}
    try:
        _score = float(result.get("score") if result.get("score") is not None else _meta.get("score") or 0.0)
    except (TypeError, ValueError):
        _score = 0.0

    overlay = {
        "event": result.get("event") or "none",
        "confidence": float(result.get("confidence") or 0.0),
        "score": _score,
        "smoothed_confidence": result.get("smoothed_confidence"),
        "is_incident": bool(result.get("is_incident")),
        "task": result.get("task"),
        "people_count": result.get("people_count"),
        "people_peak_count": result.get("people_peak_count"),
        "people_unique_count": result.get("people_unique_count"),
        "vehicle_count": result.get("vehicle_count"),
        "vehicle_peak_count": result.get("vehicle_peak_count"),
        "vehicle_unique_count": result.get("vehicle_unique_count"),
        "latency_ms": result.get("latency_ms"),
    }

    return jsonify(
        {
            "status": "ok",
            "camera_id": camera_id,
            "event_type": requested_event,
            "result": result,
            "overlay": overlay,
            "incident": incidents[0] if incidents else None,
            "incidents": incidents,
            "saved_video_relative_path": saved.get("relative_path"),
            "saved_video_url": saved.get("public_url"),
        }
    )


@stream_bp.route("/api/demo/library", methods=["GET"])
@require_auth
def demo_library():
    videos = camera_service().list_bundled_videos()
    return jsonify(
        {
            "items": [
                {
                    "filename": item["filename"],
                    "media_relative_path": item["media_relative_path"],
                    "public_url": item["public_url"],
                    "event_hint": item["event_hint"],
                    "display_name": item["display_name"],
                    "byte_length": item["byte_length"],
                }
                for item in videos
            ]
        }
    )


@stream_bp.route("/api/demo/trigger", methods=["POST"])
@require_role("admin")
def demo_trigger():
    """One-click jury demo: run the chosen detector on a bundled clip and persist the incident."""
    data = require_json_object(required=False)
    camera_id = get_string(data, "camera_id", required=True, allow_blank=False)
    event_type = get_string(
        data,
        "event_type",
        default="violence",
        lowercase=True,
        allowed={"violence", "crash", "fire"},
    )
    force_event = bool(get_bool(data, "force", default=True))
    media_relative_path = get_string(data, "media_relative_path", default="", allow_blank=True) or None

    bind_log_context(camera_id=camera_id)

    bundled_videos = camera_service().list_bundled_videos()
    if not bundled_videos:
        raise_api_error(
            503,
            "demo_library_empty",
            "No bundled demo videos are available. Drop MP4s into backend/data/retraining/true_positives/.",
        )

    chosen = None
    if media_relative_path:
        for item in bundled_videos:
            if str(item.get("media_relative_path") or "").lower() == media_relative_path.lower():
                chosen = item
                break
        if chosen is None:
            raise_api_error(404, "demo_video_not_found", "Requested demo video is not in the library.")
    else:
        for item in bundled_videos:
            if str(item.get("event_hint") or "").lower() == event_type:
                chosen = item
                break
        if chosen is None:
            chosen = bundled_videos[0]

    resolved_video = camera_service().resolve_video_path(str(chosen["media_relative_path"]), camera_id)
    if not resolved_video:
        raise_api_error(404, "demo_video_unresolved", "Demo video file could not be resolved on disk.")

    # Make sure the camera exists; create on the fly if the admin chose a new id.
    camera = camera_service().get_camera(camera_id)
    if not camera:
        camera_service().create_camera(
            camera_id=camera_id,
            name=camera_id,
            location=f"Demo {camera_id}",
            enabled=True,
        )

    # Pin the camera's detection profile to the requested event so the chosen
    # detector is the primary one and the hard crash gate treats a crash demo as
    # a legitimate crash-profile source (otherwise the gate would drop it).
    try:
        camera_service().update_camera(camera_id, detection_profile=event_type)
    except Exception:
        pass

    result = process_video_fn()(camera_id, resolved_video)
    if not result.get("success", False) and not force_event:
        raise_api_error(
            500,
            "demo_inference_failed",
            result.get("error") or "Demo inference failed",
            {"camera_id": camera_id},
        )

    incidents = _build_upload_incidents(
        camera_id=camera_id,
        source_id=None,
        video_path=resolved_video,
        result=result,
    )

    # If the model didn't exceed threshold but the operator forced the event,
    # synthesize an incident with the chosen event and the model's confidence.
    if not incidents and force_event:
        confidence = float(result.get("confidence") or 0.0)
        extra = {
            "origin": "demo_trigger",
            "forced": True,
            "task": event_type,
            "model_id": result.get("model_id"),
            "runtime": result.get("runtime"),
        }
        if event_type == "violence":
            extra.update(_people_count_payload(result))
        elif event_type == "crash":
            extra.update(_vehicle_count_payload(result))
        incidents.append(
            add_incident(
                camera_id=camera_id,
                event_type=event_type,
                confidence=max(confidence, 0.5),
                video_path=resolved_video,
                model=result.get("model") or result.get("model_id") or "demo",
                extra=extra,
                create_evidence=True,
            )
        )

    return jsonify(
        {
            "status": "ok",
            "camera_id": camera_id,
            "event_type": event_type,
            "video": chosen,
            "result": result,
            "incident": incidents[0] if incidents else None,
            "incidents": incidents,
        }
    )


@stream_bp.route("/api/media/<path:filename>", methods=["GET"])
@stream_bp.route("/videos/<path:filename>", methods=["GET"])
@require_auth
def serve_video(filename: str):
    # Auth required: this serves surveillance evidence/footage. The token may be
    # supplied as a Bearer header (API/HLS.js xhr) or a ?token= query param,
    # since browser <video src>/<img> tags cannot set headers. The resolver is
    # allowlist-scoped to media dirs so it cannot leak source or other files.
    resolved = camera_service().resolve_served_media(filename)
    if not resolved:
        raise_api_error(404, "video_not_found", "Video file not found")
    return send_from_directory(str(resolved.parent), resolved.name)
