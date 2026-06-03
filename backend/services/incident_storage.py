"""
Incident Storage Service (SQLAlchemy-backed).

Phase 1 keeps the current API behavior intact while writing into the
normalized persistence model introduced for cameras, sources, model
registry, incident actions, and incident artifacts.
"""

from __future__ import annotations

import mimetypes
import time
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from backend.db import (
    Camera,
    Incident,
    IncidentAction,
    IncidentArtifact,
    IncidentDispatch,
    ModelRegistry,
    StreamSource,
    User,
    get_session,
)
from backend.db.catalog import (
    camera_location,
    default_camera_row,
    default_stream_source_row,
    model_registry_id_for_incident,
    simulator_source_id,
)

_update_window_seconds = 40
_max_insert_retries = 5
_OPEN_STATUSES = {"detected", "active", "acknowledged", "dispatched"}
_TERMINAL_STATUSES = {"resolved", "rejected"}


def _normalized_resolution_type(value: str | None) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {"dismissed", "not_resolved"}:
        return "rejected"
    if normalized == "resolved":
        return "resolved"
    if normalized == "rejected":
        return "rejected"
    raise ValueError("Unsupported incident resolution type.")


def _severity(confidence: float) -> str:
    return (
        "critical" if confidence > 0.9 else
        "high" if confidence > 0.75 else
        "medium" if confidence > 0.6 else
        "low"
    )


def _extra_positive_int(extra: dict | None, key: str) -> int | None:
    try:
        value = int((extra or {}).get(key) or 0)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _get_description(event_type: str, confidence: float, extra: dict | None = None) -> str:
    if event_type == "violence":
        people_count = _extra_positive_int(extra, "people_peak_count") or _extra_positive_int(extra, "people_count")
        if people_count:
            person_word = "person" if people_count == 1 else "people"
            return f"Possible violence detected involving {people_count} {person_word}"
        return "Possible violence detected"
    if event_type == "crash":
        vehicle_count = _extra_positive_int(extra, "vehicle_unique_count") or _extra_positive_int(extra, "vehicle_peak_count")
        if vehicle_count:
            vehicle_word = "vehicle" if vehicle_count == 1 else "vehicles"
            return f"Possible vehicle crash detected involving {vehicle_count} {vehicle_word}"
        return "Possible vehicle crash detected"
    if event_type == "fire":
        return "Possible fire detected"
    return f"Detected {event_type} @ {round(confidence * 100, 1)}%"


def _new_incident_id() -> str:
    return f"INC-{uuid.uuid4().hex[:14].upper()}"


def _new_action_id() -> str:
    return f"ACT-{uuid.uuid4().hex[:16].upper()}"


def _new_artifact_id() -> str:
    return f"ART-{uuid.uuid4().hex[:16].upper()}"


def _next_incident_number(session) -> int:
    current = session.scalar(select(func.max(Incident.incident_number))) or 0
    return int(current) + 1


def _ensure_camera_and_source(session, camera_id: str, source_id: str | None = None) -> str:
    camera = session.get(Camera, camera_id)
    if not camera:
        session.add(Camera(**default_camera_row(camera_id)))

    resolved_source_id = source_id or simulator_source_id(camera_id)
    source = session.get(StreamSource, resolved_source_id)
    if not source:
        session.add(StreamSource(**default_stream_source_row(camera_id)))
        resolved_source_id = simulator_source_id(camera_id)
    return resolved_source_id


def _resolve_model_registry_id(session, event_type: str, model_name: str) -> str | None:
    registry_id = model_registry_id_for_incident(event_type, model_name)
    if not registry_id:
        return None
    if session.get(ModelRegistry, registry_id):
        return registry_id
    return None


def _artifact_mime_type(storage_path: str) -> str | None:
    mime_type, _ = mimetypes.guess_type(storage_path or "")
    return mime_type


def _ensure_video_artifact(session, incident: Incident, storage_path: str | None) -> None:
    if not storage_path:
        return

    existing = session.scalars(
        select(IncidentArtifact)
        .where(IncidentArtifact.incident_id == incident.id)
        .where(IncidentArtifact.artifact_kind == "video")
        .where(IncidentArtifact.storage_path == storage_path)
    ).first()
    if existing:
        return

    session.add(
        IncidentArtifact(
            id=_new_artifact_id(),
            incident_id=incident.id,
            artifact_kind="video",
            storage_path=storage_path,
            mime_type=_artifact_mime_type(storage_path),
            details={"origin": "incident_storage"},
        )
    )


def _append_action(
    session,
    incident_id: str,
    action_type: str,
    actor_user_id: str | None = None,
    target_user_id: str | None = None,
    note: str | None = None,
    details: dict | None = None,
    created_at: datetime | None = None,
) -> None:
    session.add(
        IncidentAction(
            id=_new_action_id(),
            incident_id=incident_id,
            actor_user_id=actor_user_id,
            action_type=action_type,
            target_user_id=target_user_id,
            note=note,
            details=details or {},
            created_at=created_at or datetime.utcnow(),
        )
    )


def add_incident(
    camera_id: str,
    event_type: str,
    confidence: float,
    video_path: str,
    model: str,
    extra: dict = None,
    source_id: str | None = None,
    create_evidence: bool = False,
) -> Dict:
    """Create or merge an incident and persist to DB."""
    if event_type == "traffic":
        event_type = "crash"

    now_ts = time.time()
    severity = _severity(confidence)

    Session = get_session()
    with Session() as session:
        session.expire_on_commit = False
        source_id = _ensure_camera_and_source(session, camera_id, source_id=source_id)
        model_registry_id = _resolve_model_registry_id(session, event_type, model)

        stmt = (
            select(Incident)
            .where(Incident.camera_id == camera_id)
            .where(Incident.type == event_type)
            .where(Incident.status.notin_(_TERMINAL_STATUSES))
            .where(
                (Incident.video_url == video_path)
                | (Incident.timestamp >= now_ts - _update_window_seconds)
            )
            .order_by(Incident.timestamp.desc())
        )
        existing = session.scalars(stmt).first()

        if existing:
            merged_extra = {**(existing.extra or {}), **(extra or {})}
            existing.timestamp = now_ts
            existing.confidence = round(confidence * 100, 1)
            existing.severity = severity
            existing.description = _get_description(event_type, confidence, merged_extra)
            existing.location = existing.location or camera_location(camera_id)
            existing.video_url = video_path
            existing.model = model
            existing.source_id = existing.source_id or source_id
            existing.model_registry_id = existing.model_registry_id or model_registry_id
            if extra:
                existing.extra = merged_extra
            _ensure_video_artifact(session, existing, video_path)
            session.commit()
            incident = existing
        else:
            incident_extra = extra or {}
            description = _get_description(event_type, confidence, incident_extra)
            incident = None
            for _ in range(_max_insert_retries):
                incident = Incident(
                    id=_new_incident_id(),
                    incident_number=_next_incident_number(session),
                    type=event_type,
                    severity=severity,
                    location=camera_location(camera_id),
                    camera_id=camera_id,
                    source_id=source_id,
                    timestamp=now_ts,
                    status="detected",
                    acknowledged=0,
                    ack_by_id=None,
                    assigned_security_id=None,
                    description=description,
                    confidence=round(confidence * 100, 1),
                    video_url=video_path,
                    model=model,
                    model_registry_id=model_registry_id,
                    extra=incident_extra,
                )
                session.add(incident)
                try:
                    session.flush()
                    _append_action(
                        session,
                        incident_id=incident.id,
                        action_type="detect",
                        note=description,
                        details={
                            "camera_id": camera_id,
                            "source_id": source_id,
                            "event_type": event_type,
                            "confidence": round(confidence * 100, 1),
                            "model": model,
                        },
                    )
                    _ensure_video_artifact(session, incident, video_path)
                    session.commit()
                    break
                except IntegrityError:
                    session.rollback()
                    incident = None

            if incident is None:
                raise RuntimeError("Failed to insert incident after retrying")

        session.refresh(incident)
        payload = incident.to_dict()

    if create_evidence:
        try:
            from backend.app import camera_service as camera_service_instance

            camera_service_instance.register_incident_evidence(
                incident_id=payload["id"],
                source_id=source_id,
                video_path=video_path,
            )
            refreshed = get_incident_by_id(payload["id"])
            if refreshed:
                payload = refreshed
        except Exception:
            pass

    try:
        from backend.app import emit_incident_update
        emit_incident_update(payload)
    except Exception:
        pass
    return payload


def get_incidents(limit: int = 50, event_type: Optional[str] = None, status: Optional[str] = None) -> List[Dict]:
    Session = get_session()
    with Session() as session:
        stmt = select(Incident).order_by(Incident.timestamp.desc()).limit(limit)
        if event_type:
            stmt = stmt.where(Incident.type == event_type)
        if status:
            stmt = stmt.where(Incident.status == status)
        # List view does not need the full action history or every artifact
        # blob — those are heavy joins that the dashboard polls every 60s.
        return [row.to_dict(include_collections=False) for row in session.scalars(stmt).unique().all()]


def get_incident_by_id(incident_id: str) -> Optional[Dict]:
    Session = get_session()
    with Session() as session:
        obj = session.get(Incident, incident_id)
        return obj.to_dict() if obj else None


def get_incident_actions(incident_id: str) -> List[Dict]:
    Session = get_session()
    with Session() as session:
        obj = session.get(Incident, incident_id)
        if not obj:
            return []
        return [
            action.to_dict()
            for action in sorted((obj.actions or []), key=lambda item: item.created_at or datetime.min)
        ]


def mark_incident_resolved(
    incident_id: str,
    resolution_type: str = "resolved",
    actor_id: str | None = None,
    note: str | None = None,
) -> bool:
    Session = get_session()
    with Session() as session:
        obj = session.get(Incident, incident_id)
        if not obj:
            return False
        normalized_status = _normalized_resolution_type(resolution_type)
        if obj.status in _TERMINAL_STATUSES and obj.status != normalized_status:
            raise ValueError("Incident is already closed.")

        extra = obj.extra or {}
        extra["resolution_type"] = normalized_status
        obj.extra = extra
        obj.closure_note = note or normalized_status

        if normalized_status == "resolved":
            obj.status = "resolved"
            obj.resolved_by_id = actor_id
            obj.resolved_at = datetime.utcnow()
            _append_action(
                session,
                incident_id=incident_id,
                action_type="resolve",
                actor_user_id=actor_id,
                note=note or normalized_status,
                details={"resolution_type": normalized_status},
            )
        else:
            obj.status = "rejected"
            obj.rejected_by_id = actor_id
            obj.rejected_at = datetime.utcnow()
            _append_action(
                session,
                incident_id=incident_id,
                action_type="reject",
                actor_user_id=actor_id,
                note=note or normalized_status,
                details={"resolution_type": normalized_status},
            )
        session.commit()
        return True


def acknowledge_incident(incident_id: str, user_id: str) -> bool:
    Session = get_session()
    with Session() as session:
        obj = session.get(Incident, incident_id)
        if not obj:
            return False
        if obj.status in _TERMINAL_STATUSES:
            raise ValueError("Closed incidents cannot be acknowledged.")
        if obj.status == "acknowledged" and obj.ack_by_id == user_id:
            return True
        obj.acknowledged = 1
        obj.ack_by_id = user_id
        obj.status = "acknowledged"
        _append_action(
            session,
            incident_id=incident_id,
            action_type="acknowledge",
            actor_user_id=user_id,
        )
        session.commit()
        return True


def ack_all_incidents(user_id: str) -> int:
    Session = get_session()
    with Session() as session:
        incidents = session.scalars(
            select(Incident).where(Incident.status.in_(["detected", "active", "dispatched"]))
        ).all()
        for incident in incidents:
            incident.acknowledged = 1
            incident.ack_by_id = user_id
            incident.status = "acknowledged"
            _append_action(
                session,
                incident_id=incident.id,
                action_type="acknowledge",
                actor_user_id=user_id,
                note="bulk acknowledge",
            )
        session.commit()
        return len(incidents)


def dispatch_incident(incident_id: str, security_id: str, actor_id: str | None = None) -> bool:
    Session = get_session()
    with Session() as session:
        obj = session.get(Incident, incident_id)
        if not obj:
            return False
        if obj.status in _TERMINAL_STATUSES:
            raise ValueError("Closed incidents cannot be dispatched.")

        responder = session.get(User, security_id)
        if responder is None:
            raise ValueError("Dispatch target user was not found.")
        if str(responder.role).lower() not in {"security", "officer"}:
            raise ValueError("Dispatch target must be a security or officer user.")
        if str(responder.status).lower() != "active":
            raise ValueError("Dispatch target user is not active.")

        obj.assigned_security_id = security_id
        obj.status = "dispatched"

        if security_id:
            session.add(
                IncidentDispatch(
                    id=f"DISP-{uuid.uuid4().hex[:16].upper()}",
                    incident_id=incident_id,
                    user_id=security_id,
                    dispatched_by_id=actor_id,
                )
            )
            _append_action(
                session,
                incident_id=incident_id,
                action_type="dispatch",
                actor_user_id=actor_id,
                target_user_id=security_id,
            )

        session.commit()
        return True


def list_security_roster():
    Session = get_session()
    with Session() as session:
        return [
            {
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "phone": user.phone or "",
                "role": str(user.role).lower(),
                "status": str(user.status).lower(),
            }
            for user in session.scalars(
                select(User)
                .where(User.role.in_(["security", "officer"]))
                .where(User.status == "active")
                .order_by(User.name.asc())
            ).all()
        ]


def clear_incidents() -> int:
    Session = get_session()
    with Session() as session:
        session.execute(delete(IncidentAction))
        session.execute(delete(IncidentArtifact))
        session.execute(delete(IncidentDispatch))
        deleted = session.execute(delete(Incident))
        session.commit()
        return deleted.rowcount


def get_incident_stats() -> Dict:
    Session = get_session()
    with Session() as session:
        total = session.scalar(select(func.count(Incident.id))) or 0
        active = session.scalar(select(func.count(Incident.id)).where(Incident.status.in_(sorted(_OPEN_STATUSES)))) or 0
        resolved = session.scalar(select(func.count(Incident.id)).where(Incident.status == "resolved")) or 0
        rejected = session.scalar(select(func.count(Incident.id)).where(Incident.status == "rejected")) or 0
        return {"total": total, "active": active, "resolved": resolved, "rejected": rejected}


def save_incident_feedback(incident_id: str, feedback_type: str, actor_id: str | None = None) -> bool:
    Session = get_session()
    with Session() as session:
        obj = session.get(Incident, incident_id)
        if not obj:
            return False
        extra = obj.extra or {}
        extra["feedback"] = feedback_type
        obj.extra = extra
        actor_user_id = actor_id or obj.ack_by_id
        if feedback_type == "confirm" and obj.status == "detected":
            obj.status = "active"
        if feedback_type == "reject":
            if obj.status != "resolved":
                obj.status = "rejected"
                obj.rejected_by_id = actor_user_id
                obj.rejected_at = datetime.utcnow()
                _append_action(
                    session,
                    incident_id=incident_id,
                    action_type="reject",
                    actor_user_id=actor_user_id,
                    note=feedback_type,
                )
        _append_action(
            session,
            incident_id=incident_id,
            action_type="feedback-label",
            actor_user_id=actor_user_id,
            note=feedback_type,
        )
        session.commit()
        return True


def add_incident_comment(incident_id: str, comment: str, actor_id: str | None = None) -> bool:
    Session = get_session()
    with Session() as session:
        obj = session.get(Incident, incident_id)
        if not obj:
            return False
        _append_action(
            session,
            incident_id=incident_id,
            action_type="comment",
            actor_user_id=actor_id,
            note=comment,
        )
        session.commit()
        return True
