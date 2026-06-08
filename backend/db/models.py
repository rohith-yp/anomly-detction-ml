import time
from datetime import datetime
from pathlib import Path

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_MEDIA_ROOT = (_PROJECT_ROOT / "backend" / "media").resolve()
_LEGACY_VIDEO_ROOT = (_PROJECT_ROOT / "Videos").resolve()


def _normalized_relative_media_path(path: str | None) -> str | None:
    if not path:
        return None

    raw = str(path)
    if raw.startswith(("http://", "https://", "/api/media/", "/videos/")):
        return raw

    candidate = Path(raw)
    if candidate.is_absolute():
        resolved = candidate.resolve(strict=False)
        for root in (_MEDIA_ROOT, _PROJECT_ROOT.resolve(), _LEGACY_VIDEO_ROOT):
            try:
                return str(resolved.relative_to(root)).replace("\\", "/")
            except ValueError:
                continue

    return raw.replace("\\", "/").lstrip("/")


def _media_public_url(path: str | None) -> str | None:
    normalized = _normalized_relative_media_path(path)
    if not normalized:
        return None
    if normalized.startswith(("http://", "https://", "/api/media/", "/videos/")):
        return normalized
    return f"/api/media/{normalized}"


class IncidentStatus(str):
    DETECTED = "detected"
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    DISPATCHED = "dispatched"
    RESOLVED = "resolved"
    REJECTED = "rejected"


CAMERA_DETECTION_PROFILES = ("violence", "crash", "fire", "all")


class Camera(Base):
    __tablename__ = "cameras"

    id = Column(String(64), primary_key=True)
    name = Column(String(120), nullable=False)
    location = Column(String(255), nullable=True)
    enabled = Column(Boolean, nullable=False, default=True)
    active_source_id = Column(String(64), nullable=True)
    health_status = Column(String(32), nullable=False, default="unknown")
    health_summary = Column(JSON, nullable=True)
    detection_profile = Column(String(32), nullable=False, default="all")
    site_id = Column(String(64), nullable=True)
    owner_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    sources = relationship("StreamSource", back_populates="camera", cascade="all, delete-orphan", lazy="selectin")
    incidents = relationship("Incident", back_populates="camera", lazy="selectin")
    owner = relationship("User", foreign_keys=[owner_user_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "location": self.location or "",
            "enabled": bool(self.enabled),
            "active_source_id": self.active_source_id,
            "health_status": self.health_status,
            "health_summary": self.health_summary or {},
            "detection_profile": self.detection_profile or "all",
            "site_id": self.site_id,
            "owner_user_id": self.owner_user_id,
        }


class StreamSource(Base):
    __tablename__ = "stream_sources"
    __table_args__ = (
        Index("ix_stream_sources_camera_primary", "camera_id", "is_primary"),
    )

    id = Column(String(64), primary_key=True)
    camera_id = Column(String(64), ForeignKey("cameras.id"), nullable=False)
    label = Column(String(120), nullable=False)
    kind = Column(String(32), nullable=False)
    uri = Column(String(512), nullable=True)
    device_name = Column(String(120), nullable=True)
    enabled = Column(Boolean, nullable=False, default=True)
    is_primary = Column(Boolean, nullable=False, default=False)
    state = Column(String(32), nullable=False, default="idle")
    restart_count = Column(Integer, nullable=False, default=0)
    error_count = Column(Integer, nullable=False, default=0)
    last_frame_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)
    degraded = Column(Boolean, nullable=False, default=False)
    hls_manifest_path = Column(String(512), nullable=True)
    last_started_at = Column(DateTime, nullable=True)
    last_stopped_at = Column(DateTime, nullable=True)
    last_exit_code = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    camera = relationship("Camera", back_populates="sources", lazy="joined")
    incidents = relationship("Incident", back_populates="source", lazy="selectin")

    def to_dict(self):
        return {
            "id": self.id,
            "camera_id": self.camera_id,
            "label": self.label,
            "kind": self.kind,
            "uri": self.uri,
            "device_name": self.device_name,
            "enabled": bool(self.enabled),
            "is_primary": bool(self.is_primary),
            "state": self.state,
            "restart_count": self.restart_count,
            "error_count": self.error_count,
            "last_frame_at": self.last_frame_at.isoformat() if self.last_frame_at else None,
            "last_error": self.last_error,
            "degraded": bool(self.degraded),
            "hls_manifest_path": self.hls_manifest_path,
            "last_started_at": self.last_started_at.isoformat() if self.last_started_at else None,
            "last_stopped_at": self.last_stopped_at.isoformat() if self.last_stopped_at else None,
            "last_exit_code": self.last_exit_code,
        }


class ModelRegistry(Base):
    __tablename__ = "model_registry"
    __table_args__ = (
        Index("ix_model_registry_task_enabled", "task", "enabled"),
    )

    id = Column(String(64), primary_key=True)
    name = Column(String(120), nullable=False)
    task = Column(String(50), nullable=False, unique=True)
    runtime = Column(String(50), nullable=False)
    artifact_path = Column(String(512), nullable=False)
    config_path = Column(String(512), nullable=True)
    threshold = Column(Float, nullable=True)
    enabled = Column(Boolean, nullable=False, default=True)
    health_state = Column(String(32), nullable=False, default="unknown")
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    incidents = relationship("Incident", back_populates="model_registry", lazy="selectin")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "task": self.task,
            "runtime": self.runtime,
            "artifact_path": self.artifact_path,
            "config_path": self.config_path,
            "threshold": self.threshold,
            "enabled": bool(self.enabled),
            "health_state": self.health_state,
            "details": self.details or {},
        }


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_timestamp", "timestamp"),
        Index("ix_incidents_camera_timestamp", "camera_id", "timestamp"),
        Index("ix_incidents_status_timestamp", "status", "timestamp"),
        Index("ix_incidents_type_timestamp", "type", "timestamp"),
        Index("ix_incidents_source_timestamp", "source_id", "timestamp"),
        Index("ix_incidents_model_timestamp", "model_registry_id", "timestamp"),
        CheckConstraint("confidence >= 0 AND confidence <= 100", name="ck_incidents_confidence_range"),
        CheckConstraint("acknowledged IN (0, 1)", name="ck_incidents_acknowledged_bool"),
        CheckConstraint(
            "status IN ('detected', 'active', 'acknowledged', 'dispatched', 'resolved', 'rejected')",
            name="ck_incidents_status_enum",
        ),
    )

    id = Column(String, primary_key=True)
    incident_number = Column(Integer, autoincrement=True, nullable=True, unique=True)
    type = Column(String(50), nullable=False)
    severity = Column(String(20), nullable=False)
    location = Column(String(255), nullable=True)
    camera_id = Column(String(64), ForeignKey("cameras.id"), nullable=False)
    source_id = Column(String(64), ForeignKey("stream_sources.id"), nullable=True)
    timestamp = Column(Float, default=lambda: time.time(), nullable=False)
    status = Column(String(32), default=IncidentStatus.DETECTED, nullable=False)
    acknowledged = Column(Integer, default=0)
    ack_by_id = Column(String(120), ForeignKey("users.id"), nullable=True)
    assigned_security_id = Column(String(120), ForeignKey("users.id"), nullable=True)
    resolved_by_id = Column(String(120), ForeignKey("users.id"), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    rejected_by_id = Column(String(120), ForeignKey("users.id"), nullable=True)
    rejected_at = Column(DateTime, nullable=True)
    closure_note = Column(Text, nullable=True)
    description = Column(Text, nullable=True)
    confidence = Column(Float, default=0.0)
    video_url = Column(String(512), nullable=True)
    model = Column(String(120), nullable=True)
    model_registry_id = Column(String(64), ForeignKey("model_registry.id"), nullable=True)
    extra = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    camera = relationship("Camera", back_populates="incidents", lazy="joined")
    source = relationship("StreamSource", back_populates="incidents", lazy="joined")
    model_registry = relationship("ModelRegistry", back_populates="incidents", lazy="joined")
    acknowledged_by = relationship("User", foreign_keys=[ack_by_id], lazy="joined")
    assigned_security_user = relationship("User", foreign_keys=[assigned_security_id], lazy="joined")
    resolved_by = relationship("User", foreign_keys=[resolved_by_id], lazy="joined")
    rejected_by = relationship("User", foreign_keys=[rejected_by_id], lazy="joined")
    dispatches = relationship(
        "IncidentDispatch",
        back_populates="incident",
        cascade="all, delete-orphan",
        lazy="joined",
    )
    actions = relationship(
        "IncidentAction",
        back_populates="incident",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    artifacts = relationship(
        "IncidentArtifact",
        back_populates="incident",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def to_dict(self, *, include_collections: bool = True):
        # The list endpoint (`GET /api/incidents`) calls to_dict with
        # include_collections=False. Skipping the per-action / per-artifact
        # serialisation cuts the response size dramatically when the
        # dashboard refreshes every 60s. We still walk the artifacts list to
        # derive the headline URLs (thumbnail, clip) used by incident cards.
        actions = (
            [
                action.to_dict()
                for action in sorted((self.actions or []), key=lambda item: item.created_at or datetime.min)
            ]
            if include_collections
            else []
        )
        dispatched_users = [
            {
                "user_id": dispatch.user_id,
                "user_name": dispatch.user.name if getattr(dispatch, "user", None) else None,
                "dispatched_at": dispatch.assigned_at.isoformat() if dispatch.assigned_at else None,
            }
            for dispatch in (self.dispatches or [])
        ]
        artifact_rows = list(self.artifacts or [])
        artifacts_payload = (
            [artifact.to_dict() for artifact in artifact_rows]
            if include_collections
            else []
        )

        def _public_url_for_kind(*kinds: str) -> str | None:
            for artifact in artifact_rows:
                if artifact.artifact_kind in kinds:
                    return _media_public_url(artifact.storage_path)
            return None

        clip_url = _public_url_for_kind("clip", "video")
        pre_clip_url = _public_url_for_kind("pre_clip")
        post_clip_url = _public_url_for_kind("post_clip")
        thumbnail_url = _public_url_for_kind("thumbnail")
        extra = self.extra or {}

        def _extra_int(key: str) -> int | None:
            try:
                value = int(extra.get(key) or 0)
            except (TypeError, ValueError):
                return None
            return value if value > 0 else None

        return {
            "id": self.id,
            "incident_number": self.incident_number,
            "type": self.type,
            "severity": self.severity,
            "location": self.location,
            "cameraId": self.camera_id,
            "camera_id": self.camera_id,
            "source_id": self.source_id,
            "source_kind": self.source.kind if self.source else None,
            "timestamp": self.timestamp,
            "timestamp_human": datetime.utcfromtimestamp(self.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
            "status": self.status,
            "acknowledged": bool(self.acknowledged),
            "ack_by_id": self.ack_by_id,
            "ack_by": self.acknowledged_by.name if getattr(self, "acknowledged_by", None) else None,
            "assigned_security_id": self.assigned_security_id,
            "assigned_security": self.assigned_security_user.name if getattr(self, "assigned_security_user", None) else None,
            "resolved_by_id": self.resolved_by_id,
            "resolved_by": self.resolved_by.name if getattr(self, "resolved_by", None) else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "rejected_by_id": self.rejected_by_id,
            "rejected_by": self.rejected_by.name if getattr(self, "rejected_by", None) else None,
            "rejected_at": self.rejected_at.isoformat() if self.rejected_at else None,
            "closure_note": self.closure_note,
            "dispatched_to": dispatched_users,
            "actions": actions,
            "description": self.description,
            "confidence": self.confidence,
            "video_url": self.video_url,
            "videoUrl": self.video_url,
            "video_public_url": _media_public_url(self.video_url),
            "model": self.model,
            "model_registry_id": self.model_registry_id,
            "model_task": self.model_registry.task if self.model_registry else None,
            "extra": extra,
            "people_count": _extra_int("people_count"),
            "people_peak_count": _extra_int("people_peak_count"),
            "people_unique_count": _extra_int("people_unique_count"),
            "people_confidence": extra.get("people_confidence"),
            "vehicle_count": _extra_int("vehicle_count"),
            "vehicle_peak_count": _extra_int("vehicle_peak_count"),
            "vehicle_unique_count": _extra_int("vehicle_unique_count"),
            "vehicle_confidence": extra.get("vehicle_confidence"),
            "resolution_type": extra.get("resolution_type"),
            "artifacts": artifacts_payload,
            "evidence_clip_url": clip_url,
            "pre_clip_url": pre_clip_url,
            "post_clip_url": post_clip_url,
            "thumbnail_url": thumbnail_url,
        }


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(120), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    phone = Column(String(50), nullable=True)
    role = Column(String(20), nullable=False, default="officer")
    status = Column(String(20), nullable=False, default="active")
    incidents = Column(Integer, default=0)
    # Bumped to revoke all outstanding auth tokens for this user (logout-all,
    # suspend/deactivate, role change, password change). A token whose embedded
    # version != this value is rejected. See backend/api/security.py.
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    last_login = Column(String(50), nullable=True)
    manager_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    manager = relationship("User", remote_side=[id], foreign_keys=[manager_user_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "phone": self.phone or "",
            "role": self.role.capitalize(),
            "status": self.status,
            "incidents": self.incidents,
            "lastLogin": self.last_login or "Never",
            "manager_user_id": self.manager_user_id,
            "manager_name": self.manager.name if getattr(self, "manager", None) else None,
            "created_at": self.created_at.isoformat(),
        }


class OfficerCameraAccess(Base):
    __tablename__ = "officer_camera_access"
    __table_args__ = (
        Index("ix_officer_camera_access_user", "user_id"),
        Index("ix_officer_camera_access_camera", "camera_id"),
    )

    id = Column(String(64), primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    camera_id = Column(String(64), ForeignKey("cameras.id"), nullable=False)
    scope = Column(String(32), nullable=False, default="view")
    granted_by_id = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", foreign_keys=[user_id], lazy="joined")
    granted_by = relationship("User", foreign_keys=[granted_by_id], lazy="joined")
    camera = relationship("Camera", foreign_keys=[camera_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "camera_id": self.camera_id,
            "scope": self.scope,
            "granted_by_id": self.granted_by_id,
            "created_at": self.created_at.isoformat(),
        }


class IncidentDispatch(Base):
    __tablename__ = "incident_dispatches"

    id = Column(String, primary_key=True)
    incident_id = Column(String, ForeignKey("incidents.id"), nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    dispatched_by_id = Column(String, ForeignKey("users.id"), nullable=True)
    assigned_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    incident = relationship("Incident", back_populates="dispatches")
    user = relationship("User", foreign_keys=[user_id], lazy="joined")
    dispatched_by = relationship("User", foreign_keys=[dispatched_by_id], lazy="joined")


class IncidentAction(Base):
    __tablename__ = "incident_actions"
    __table_args__ = (
        Index("ix_incident_actions_incident_created", "incident_id", "created_at"),
        Index("ix_incident_actions_actor_created", "actor_user_id", "created_at"),
    )

    id = Column(String(64), primary_key=True)
    incident_id = Column(String, ForeignKey("incidents.id"), nullable=False)
    actor_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    action_type = Column(String(32), nullable=False)
    target_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    note = Column(Text, nullable=True)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    incident = relationship("Incident", back_populates="actions")
    actor = relationship("User", foreign_keys=[actor_user_id], lazy="joined")
    target_user = relationship("User", foreign_keys=[target_user_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "incident_id": self.incident_id,
            "actor_user_id": self.actor_user_id,
            "actor_name": self.actor.name if self.actor else None,
            "action_type": self.action_type,
            "target_user_id": self.target_user_id,
            "target_user_name": self.target_user.name if self.target_user else None,
            "note": self.note,
            "details": self.details or {},
            "created_at": self.created_at.isoformat(),
        }


class IncidentArtifact(Base):
    __tablename__ = "incident_artifacts"
    __table_args__ = (
        Index("ix_incident_artifacts_incident_kind", "incident_id", "artifact_kind"),
    )

    id = Column(String(64), primary_key=True)
    incident_id = Column(String, ForeignKey("incidents.id"), nullable=False)
    artifact_kind = Column(String(32), nullable=False)
    storage_path = Column(String(512), nullable=False)
    mime_type = Column(String(120), nullable=True)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    incident = relationship("Incident", back_populates="artifacts")

    def to_dict(self):
        return {
            "id": self.id,
            "incident_id": self.incident_id,
            "artifact_kind": self.artifact_kind,
            "storage_path": self.storage_path,
            "public_url": _media_public_url(self.storage_path),
            "mime_type": self.mime_type,
            "details": self.details or {},
            "created_at": self.created_at.isoformat(),
        }


class HealthSnapshot(Base):
    __tablename__ = "health_snapshots"
    __table_args__ = (
        Index("ix_health_snapshots_subject_sampled", "subject_type", "subject_id", "sampled_at"),
    )

    id = Column(String(64), primary_key=True)
    subject_type = Column(String(32), nullable=False)
    subject_id = Column(String(120), nullable=True)
    status = Column(String(32), nullable=False)
    summary = Column(String(255), nullable=True)
    details = Column(JSON, nullable=True)
    sampled_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "subject_type": self.subject_type,
            "subject_id": self.subject_id,
            "status": self.status,
            "summary": self.summary,
            "details": self.details or {},
            "sampled_at": self.sampled_at.isoformat(),
        }


class DemoRequest(Base):
    __tablename__ = "demo_requests"
    __table_args__ = (
        Index("ix_demo_requests_status_created", "status", "created_at"),
    )

    id = Column(String, primary_key=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(120), nullable=False)
    phone = Column(String(50), nullable=True)
    organization = Column(String(120), nullable=True)
    role = Column(String(50), nullable=True)
    cameras = Column(String(50), nullable=True)
    message = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="pending")
    scheduled_for = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "fullName": self.full_name,
            "email": self.email,
            "phone": self.phone or "",
            "organization": self.organization or "",
            "role": self.role or "",
            "cameras": self.cameras or "",
            "message": self.message or "",
            "status": self.status,
            "scheduled_for": self.scheduled_for.isoformat() if self.scheduled_for else None,
            "created_at": self.created_at.isoformat(),
            "created_at_human": self.created_at.strftime("%Y-%m-%d %H:%M"),
            "updated_at": self.updated_at.strftime("%Y-%m-%d %H:%M"),
        }
