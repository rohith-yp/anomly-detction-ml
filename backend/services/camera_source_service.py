from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from backend.config import (
    CRASH_CAMERAS,
    HLS_PLAYLIST_LENGTH,
    HLS_SEGMENT_SECONDS,
    INCIDENT_EVIDENCE_CLIP_SECONDS,
    INCIDENT_EVIDENCE_POST_SECONDS,
    INCIDENT_EVIDENCE_PRE_SECONDS,
    INCIDENT_EVIDENCE_THUMBNAIL_AT_SECONDS,
    LIVE_CRASH_INCIDENT_COOLDOWN_SECONDS,
    LIVE_FIRE_INCIDENT_COOLDOWN_SECONDS,
    LIVE_FIRE_INFERENCE_INTERVAL_SECONDS,
    LIVE_INFERENCE_INTERVAL_SECONDS,
    LIVE_VIOLENCE_INCIDENT_COOLDOWN_SECONDS,
    LIVE_RESTART_BACKOFF_MAX_SECONDS,
    LIVE_RESTART_BACKOFF_SECONDS,
    LIVE_RESTART_LIMIT,
    LIVE_SIMULATOR_FRAME_RATE,
    LIVE_SIMULATOR_HEIGHT,
    LIVE_SIMULATOR_WIDTH,
    LIVE_STALL_SECONDS,
    LIVE_STARTUP_GRACE_SECONDS,
    MEDIA_INCIDENTS_DIR,
    MEDIA_LIVE_DIR,
    MEDIA_ROOT,
    MEDIA_UPLOADS_DIR,
    VIOLENCE_CAMERAS,
)
from backend.db import (
    Camera,
    Incident,
    IncidentArtifact,
    OfficerCameraAccess,
    StreamSource,
    get_session,
)
from backend.db.catalog import default_camera_row, default_stream_source_row
from backend.services.camera_manager import camera_states, get_offline_mode_state, update_camera_inference

SOURCE_KINDS = {"simulator", "upload_mp4", "webcam", "rtsp"}
RESTARTABLE_KINDS = {"webcam", "rtsp"}
VIDEO_FILE_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
BUNDLED_MEDIA_EVENTS = {"violence", "crash", "fire", "video"}
_UNSET = object()


def _utcnow() -> datetime:
    return datetime.utcnow()


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_relative(path: Path, root: Path) -> str:
    return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")


def _tail_text(path: Path, max_chars: int = 4000) -> str | None:
    if not path.exists() or not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    text = text[-max_chars:].strip()
    return text or None


@dataclass
class SourceRuntime:
    source_id: str
    camera_id: str
    kind: str
    manifest_path: Path
    log_path: Path
    command: list[str]
    desired_running: bool = True
    process: subprocess.Popen[bytes] | None = None
    log_handle: Any | None = None
    monitor_thread: threading.Thread | None = None
    stop_event: threading.Event = field(default_factory=threading.Event)
    last_manifest_mtime: float = 0.0
    last_frame_monotonic: float = 0.0
    last_fire_check_monotonic: float = 0.0
    last_inference_check_monotonic: float = 0.0
    start_monotonic: float = field(default_factory=time.monotonic)
    restart_attempts: int = 0


class CameraSourceService:
    def __init__(
        self,
        *,
        project_root: Path,
        video_dir: Path,
        default_cameras: list[str],
        runtime_mode: str = "customer_local",
        simulator_enabled: bool = False,
        auto_start_sources: bool = False,
    ):
        self.project_root = Path(project_root).resolve()
        self.video_dir = Path(video_dir).resolve()
        self.default_cameras = list(default_cameras)
        self.runtime_mode = runtime_mode
        self.simulator_enabled = simulator_enabled
        self.auto_start_sources = auto_start_sources

        self.media_root = _ensure_dir(MEDIA_ROOT)
        self.uploads_dir = _ensure_dir(MEDIA_UPLOADS_DIR)
        self.live_dir = _ensure_dir(MEDIA_LIVE_DIR)
        self.incidents_dir = _ensure_dir(MEDIA_INCIDENTS_DIR)
        self.legacy_video_dir = self.project_root / "Videos"
        self.bundled_video_root = self.project_root / "backend" / "data" / "retraining" / "true_positives"

        self._lock = threading.RLock()
        self._runtimes: dict[str, SourceRuntime] = {}
        self._live_fire_blocked_until: dict[str, float] = {}
        self._live_incident_blocked_until: dict[tuple[str, str], float] = {}

    def ensure_media_dirs(self) -> None:
        for path in (self.media_root, self.uploads_dir, self.live_dir, self.incidents_dir):
            _ensure_dir(path)

    def ensure_runtime_states(self) -> None:
        self.ensure_catalog_rows()
        Session = get_session()
        try:
            with Session() as session:
                cameras = session.scalars(select(Camera).order_by(Camera.id.asc())).unique().all()
        except OperationalError:
            cameras = []
        for camera in cameras:
            self._push_camera_runtime_state(camera.id)

    def ensure_catalog_rows(self) -> None:
        Session = get_session()
        try:
            with Session() as session:
                existing_cameras = set(session.scalars(select(Camera.id)).all())
                existing_sources = set(session.scalars(select(StreamSource.id)).all())
                dirty = False
                for camera_id in self.default_cameras:
                    if camera_id not in existing_cameras:
                        session.add(Camera(**default_camera_row(camera_id)))
                        dirty = True
                    source_row = default_stream_source_row(camera_id)
                    if source_row["id"] not in existing_sources:
                        session.add(StreamSource(**source_row))
                        dirty = True
                if dirty:
                    session.commit()
        except OperationalError:
            return

    def list_bundled_videos(self, *, limit: int | None = None) -> list[dict]:
        self.ensure_media_dirs()
        roots: list[Path] = []
        configured_roots = (os.getenv("BUNDLED_VIDEO_LIBRARY_DIRS") or "").strip()
        if configured_roots:
            for raw_entry in configured_roots.replace(";", ",").split(","):
                clean = raw_entry.strip()
                if not clean:
                    continue
                candidate = Path(clean)
                if not candidate.is_absolute():
                    candidate = self.project_root / candidate
                roots.append(candidate.resolve())
        roots.append(self.bundled_video_root.resolve())

        seen_roots: set[Path] = set()
        unique_roots: list[Path] = []
        for root in roots:
            if root in seen_roots:
                continue
            seen_roots.add(root)
            unique_roots.append(root)

        discovered: list[dict] = []
        seen_files: set[str] = set()
        for root in unique_roots:
            if not root.exists() or not root.is_dir():
                continue
            for path in root.rglob("*"):
                if not path.is_file() or path.suffix.lower() not in VIDEO_FILE_EXTENSIONS:
                    continue
                relative_path = _safe_relative(path, self.project_root)
                if relative_path in seen_files:
                    continue
                seen_files.add(relative_path)
                event_hint = self._bundled_video_event_hint(path)
                media_relative_path = self._stage_media_copy(
                    path,
                    self._canonical_bundled_media_path(event_hint=event_hint, filename=path.name),
                )
                discovered.append(
                    {
                        "filename": path.name,
                        "relative_path": relative_path,
                        "absolute_path": str(path.resolve()),
                        "media_relative_path": media_relative_path,
                        "public_url": self.media_url(media_relative_path),
                        "event_hint": event_hint,
                        "display_name": self._bundled_video_display_name(path),
                        "byte_length": int(path.stat().st_size),
                    }
                )

        discovered.sort(
            key=lambda item: (
                self._bundled_video_sort_priority(str(item["event_hint"])),
                -int(item["byte_length"]),
                str(item["filename"]).lower(),
            )
        )
        if limit is not None:
            return discovered[: max(0, int(limit))]
        return discovered

    @staticmethod
    def _canonical_bundled_media_path(*, event_hint: str, filename: str) -> str:
        normalized_event = event_hint if event_hint in BUNDLED_MEDIA_EVENTS else "video"
        safe_filename = Path(filename).name
        return f"{normalized_event}/{safe_filename}"

    def _stage_media_copy(self, source_path: Path, target_relative_path: str) -> str:
        normalized_relative_path = str(target_relative_path).replace("\\", "/").lstrip("/")
        target_path = (self.media_root / normalized_relative_path).resolve()
        if source_path.resolve() == target_path:
            return normalized_relative_path

        _ensure_dir(target_path.parent)
        should_copy = True
        if target_path.exists():
            try:
                source_stat = source_path.stat()
                target_stat = target_path.stat()
                should_copy = (
                    int(source_stat.st_size) != int(target_stat.st_size)
                    or float(source_stat.st_mtime) > float(target_stat.st_mtime) + 0.001
                )
            except OSError:
                should_copy = True
        if should_copy:
            shutil.copy2(source_path, target_path)
        return normalized_relative_path

    @staticmethod
    def _normalize_requested_media_path(value: str | None) -> str | None:
        if not value:
            return None
        raw = str(value).strip()
        if not raw or raw.startswith(("http://", "https://")):
            return None
        if raw.startswith("/api/media/"):
            raw = raw[len("/api/media/") :]
        elif raw.startswith("/videos/"):
            raw = raw[len("/videos/") :]
        normalized = raw.replace("\\", "/").lstrip("/")
        return normalized or None

    def _bundled_video_event_for_path(self, requested_path: str) -> str:
        normalized = self._normalize_requested_media_path(requested_path) or ""
        prefix = normalized.split("/", 1)[0].lower() if normalized else ""
        if prefix in BUNDLED_MEDIA_EVENTS:
            return prefix
        return self._bundled_video_event_hint(Path(normalized or "video.mp4"))

    def _iter_materialized_media_paths(self, session) -> list[str]:
        values: set[str] = set()
        query_sets = (
            session.scalars(
                select(StreamSource.uri)
                .where(StreamSource.kind == "upload_mp4")
                .where(StreamSource.uri.is_not(None))
            ).all(),
            session.scalars(select(Incident.video_url).where(Incident.video_url.is_not(None))).all(),
            session.scalars(select(IncidentArtifact.storage_path).where(IncidentArtifact.storage_path.is_not(None))).all(),
        )
        for rows in query_sets:
            for raw_value in rows:
                normalized = self._normalize_requested_media_path(raw_value)
                if normalized:
                    values.add(normalized)
        return sorted(values)

    def _select_materialization_source(
        self,
        requested_path: str,
        *,
        available_by_event: dict[str, list[dict]],
        fallback_offsets: dict[str, int],
    ) -> dict | None:
        event_hint = self._bundled_video_event_for_path(requested_path)
        candidates = list(available_by_event.get(event_hint) or [])
        if not candidates:
            candidates = list(available_by_event.get("video") or [])
        if not candidates:
            return None

        requested_name = Path(requested_path).name.lower()
        requested_stem = Path(requested_path).stem.lower()

        def _match_rank(item: dict) -> tuple[int, str]:
            candidate_name = Path(str(item["media_relative_path"])).name.lower()
            if candidate_name == requested_name:
                return (0, candidate_name)
            if requested_name and candidate_name.endswith(requested_name):
                return (1, candidate_name)
            if requested_name and requested_name in candidate_name:
                return (2, candidate_name)
            if requested_stem and requested_stem in candidate_name:
                return (3, candidate_name)
            return (4, candidate_name)

        ranked = sorted(candidates, key=_match_rank)
        if ranked and _match_rank(ranked[0])[0] < 4:
            return ranked[0]

        offset = fallback_offsets.get(event_hint, 0)
        fallback_offsets[event_hint] = offset + 1
        return candidates[offset % len(candidates)]

    def _rewrite_media_reference(self, session, *, original: str, replacement: str) -> None:
        if not original or not replacement or original == replacement:
            return

        for incident in session.scalars(select(Incident).where(Incident.video_url == original)).unique().all():
            incident.video_url = replacement
        for artifact in session.scalars(select(IncidentArtifact).where(IncidentArtifact.storage_path == original)).unique().all():
            artifact.storage_path = replacement
        for source in session.scalars(
            select(StreamSource)
            .where(StreamSource.kind == "upload_mp4")
            .where(StreamSource.uri == original)
        ).unique().all():
            source.uri = replacement

    def _ensure_materialized_media(self, session, videos: list[dict]) -> None:
        available_by_event: dict[str, list[dict]] = {event_hint: [] for event_hint in BUNDLED_MEDIA_EVENTS}
        for video in videos:
            event_hint = str(video.get("event_hint") or "video")
            available_by_event.setdefault(event_hint, []).append(video)

        fallback_offsets: dict[str, int] = {}
        rewrites: list[tuple[str, str]] = []
        for requested_path in self._iter_materialized_media_paths(session):
            if self.resolve_served_media(requested_path):
                continue

            source_video = self._select_materialization_source(
                requested_path,
                available_by_event=available_by_event,
                fallback_offsets=fallback_offsets,
            )
            if source_video is None:
                continue

            target_relative_path = requested_path
            if Path(target_relative_path).suffix.lower() == ".avi":
                target_relative_path = str(Path(target_relative_path).with_suffix(".mp4")).replace("\\", "/")
                rewrites.append((requested_path, target_relative_path))

            source_media_path = (self.media_root / str(source_video["media_relative_path"]).lstrip("/\\")).resolve()
            if source_media_path.exists():
                self._stage_media_copy(source_media_path, target_relative_path)

        for original, replacement in rewrites:
            self._rewrite_media_reference(session, original=original, replacement=replacement)

    def sync_bundled_video_sources(self, *, limit: int | None = None) -> dict:
        self.ensure_media_dirs()
        videos = self.list_bundled_videos()
        assignments = self._bundled_video_assignments(videos, limit=limit)

        Session = get_session()
        created = 0
        updated = 0
        assigned = 0
        active_source_ids = {self._bundled_source_id(camera_id) for camera_id, _video in assignments}
        active_camera_ids = {camera_id for camera_id, _video in assignments}

        try:
            with Session() as session:
                self._ensure_materialized_media(session, videos)
                for camera_id, video in assignments:
                    camera = session.get(Camera, camera_id)
                    if not camera:
                        camera = Camera(**default_camera_row(camera_id))
                        session.add(camera)
                        session.flush()

                    source_id = self._bundled_source_id(camera_id)
                    source = session.get(StreamSource, source_id)
                    label = f"{camera_id} Bundled {video['event_hint'].title()} Video"
                    uri = str(video["media_relative_path"])
                    state = "ready"

                    if source is None:
                        source = StreamSource(
                            id=source_id,
                            camera_id=camera_id,
                            label=label,
                            kind="upload_mp4",
                            uri=uri,
                            device_name=None,
                            enabled=True,
                            is_primary=True,
                            state=state,
                            restart_count=0,
                            error_count=0,
                            last_frame_at=None,
                            last_error=None,
                            degraded=False,
                            hls_manifest_path=None,
                            last_started_at=None,
                            last_stopped_at=None,
                            last_exit_code=None,
                        )
                        session.add(source)
                        session.flush()
                        created += 1
                    else:
                        changed = False
                        next_values = {
                            "label": label,
                            "kind": "upload_mp4",
                            "uri": uri,
                            "device_name": None,
                            "enabled": True,
                            "state": state,
                            "degraded": False,
                            "last_error": None,
                        }
                        for field_name, next_value in next_values.items():
                            if getattr(source, field_name) != next_value:
                                setattr(source, field_name, next_value)
                                changed = True
                        if changed:
                            updated += 1
                        session.flush()

                    self._set_primary_source(session, source)
                    camera.enabled = True
                    self._sync_camera_row(session, camera_id)
                    assigned += 1

                self._deactivate_unused_bundled_sources(
                    session,
                    active_source_ids=active_source_ids,
                    active_camera_ids=active_camera_ids,
                )
                self._disable_nondefault_simulator_cameras(session, active_camera_ids=active_camera_ids)
                session.commit()
        except OperationalError:
            return {
                "videos_found": len(videos),
                "assigned": 0,
                "created": 0,
                "updated": 0,
                "camera_ids": [],
            }

        for camera_id, _video in assignments:
            self._push_camera_runtime_state(camera_id)

        return {
            "videos_found": len(videos),
            "assigned": assigned,
            "created": created,
            "updated": updated,
            "camera_ids": [camera_id for camera_id, _video in assignments],
        }

    def _deactivate_unused_bundled_sources(
        self,
        session,
        *,
        active_source_ids: set[str],
        active_camera_ids: set[str],
    ) -> None:
        bundled_sources = session.scalars(
            select(StreamSource).where(StreamSource.id.like("SRC-%-BUNDLED"))
        ).all()
        for source in bundled_sources:
            if source.id in active_source_ids:
                continue
            source.enabled = False
            source.is_primary = False
            source.state = "disabled"
            source.degraded = False
            source.last_error = None
            source.hls_manifest_path = None
            camera = session.get(Camera, source.camera_id)
            if camera and camera.id not in active_camera_ids:
                camera.enabled = False
                if camera.active_source_id == source.id:
                    camera.active_source_id = None
            self._sync_camera_row(session, source.camera_id)

    def _disable_nondefault_simulator_cameras(self, session, *, active_camera_ids: set[str]) -> None:
        nondefault_cameras = session.scalars(
            select(Camera).where(Camera.id.notin_(self.default_cameras)).order_by(Camera.id.asc())
        ).all()
        for camera in nondefault_cameras:
            if camera.id in active_camera_ids:
                continue
            sources = session.scalars(
                select(StreamSource).where(StreamSource.camera_id == camera.id).order_by(StreamSource.created_at.asc())
            ).all()
            if not sources or not all(source.kind == "simulator" for source in sources):
                continue
            for source in sources:
                source.enabled = False
                source.is_primary = False
                source.state = "disabled"
                source.degraded = False
                source.last_error = None
                source.hls_manifest_path = None
            camera.enabled = False
            camera.active_source_id = None
            self._sync_camera_row(session, camera.id)

    def boot_sources(self) -> None:
        if not self.auto_start_sources:
            self.ensure_runtime_states()
            return

        Session = get_session()
        try:
            with Session() as session:
                stmt = (
                    select(StreamSource)
                    .where(StreamSource.enabled.is_(True))
                    .where(StreamSource.is_primary.is_(True))
                    .order_by(StreamSource.camera_id.asc())
                )
                for source in session.scalars(stmt).all():
                    if source.kind == "simulator" and not self.simulator_enabled:
                        continue
                    if source.kind == "upload_mp4":
                        self._push_camera_runtime_state(source.camera_id)
                        continue
                    self.start_source(source.id)
        except OperationalError:
            return

    def list_cameras(self, *, user_id: str | None = None, role: str | None = None) -> list[dict]:
        self.ensure_catalog_rows()
        Session = get_session()
        try:
            with Session() as session:
                rows = session.scalars(select(Camera).order_by(Camera.id.asc())).unique().all()
                visible_ids = self._visible_camera_ids(session, user_id=user_id, role=role)
                if visible_ids is not None:
                    rows = [row for row in rows if row.id in visible_ids]
                return [self._camera_payload(row, session=session) for row in rows]
        except OperationalError:
            return []

    def visible_camera_ids(self, *, user_id: str | None, role: str | None) -> set[str] | None:
        Session = get_session()
        try:
            with Session() as session:
                return self._visible_camera_ids(session, user_id=user_id, role=role)
        except OperationalError:
            return None

    def _visible_camera_ids(
        self,
        session,
        *,
        user_id: str | None,
        role: str | None,
    ) -> set[str] | None:
        normalized_role = str(role or "").strip().lower()
        if not normalized_role or normalized_role == "admin":
            return None  # Admin / unscoped sees all cameras.
        if not user_id:
            return None

        # Cameras the user owns or has explicit access to.
        owned = set(
            session.scalars(select(Camera.id).where(Camera.owner_user_id == user_id)).all()
        )
        granted = set(
            session.scalars(
                select(OfficerCameraAccess.camera_id).where(OfficerCameraAccess.user_id == user_id)
            ).all()
        )
        scoped = owned | granted

        if scoped:
            return scoped

        # No explicit grants yet: fall back to all so existing single-tenant
        # installs keep working until the admin assigns cameras.
        return None

    def get_camera(self, camera_id: str) -> dict | None:
        Session = get_session()
        try:
            with Session() as session:
                row = session.get(Camera, camera_id)
                return self._camera_payload(row, session=session) if row else None
        except OperationalError:
            return None

    def create_camera(self, *, camera_id: str, name: str, location: str, enabled: bool = True) -> dict:
        Session = get_session()
        with Session() as session:
            if session.get(Camera, camera_id):
                raise ValueError("Camera already exists")
            source_row = default_stream_source_row(camera_id)
            source_row["enabled"] = enabled
            session.add(
                Camera(
                    id=camera_id,
                    name=name,
                    location=location,
                    enabled=enabled,
                    active_source_id=source_row["id"],
                    health_status="offline",
                    health_summary={"created_via": "api"},
                )
            )
            session.add(StreamSource(**source_row))
            session.commit()
        self._push_camera_runtime_state(camera_id)
        return self.get_camera(camera_id) or {"id": camera_id}

    def update_camera(
        self,
        camera_id: str,
        *,
        name: str | None = None,
        location: str | None = None,
        enabled: bool | None = None,
        active_source_id: str | None = None,
        detection_profile: str | None = None,
        site_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> dict:
        Session = get_session()
        with Session() as session:
            camera = session.get(Camera, camera_id)
            if not camera:
                raise KeyError("Camera not found")

            if name is not None:
                camera.name = name
            if location is not None:
                camera.location = location
            if enabled is not None:
                camera.enabled = enabled
            if detection_profile is not None:
                normalized = str(detection_profile or "").strip().lower()
                from backend.db import CAMERA_DETECTION_PROFILES

                if normalized not in CAMERA_DETECTION_PROFILES:
                    raise ValueError(f"detection_profile must be one of {sorted(CAMERA_DETECTION_PROFILES)}")
                camera.detection_profile = normalized
            if site_id is not None:
                camera.site_id = site_id or None
            if owner_user_id is not None:
                camera.owner_user_id = owner_user_id or None
            if active_source_id is not None:
                source = session.get(StreamSource, active_source_id)
                if not source or source.camera_id != camera_id:
                    raise ValueError("Active source must belong to the camera")
                self._set_primary_source(session, source)
            self._sync_camera_row(session, camera_id)
            session.commit()

        self._push_camera_runtime_state(camera_id)
        return self.get_camera(camera_id) or {"id": camera_id}

    def delete_camera(self, camera_id: str) -> bool:
        source_ids = [source["id"] for source in self.list_sources(camera_id=camera_id)]
        for source_id in source_ids:
            self.stop_source(source_id, silent=True)

        Session = get_session()
        with Session() as session:
            camera = session.get(Camera, camera_id)
            if not camera:
                return False

            # FK rows that point at this camera: clear them out so the parent
            # delete doesn't blow up on integrity constraints.
            session.query(OfficerCameraAccess).filter(
                OfficerCameraAccess.camera_id == camera_id
            ).delete(synchronize_session=False)

            incidents = session.scalars(
                select(Incident).where(Incident.camera_id == camera_id)
            ).all()
            for incident in incidents:
                # Incident -> dispatches/actions/artifacts cascade via relationship.
                session.delete(incident)

            session.delete(camera)
            session.commit()

        camera_states.set(camera_id, {"camera_id": camera_id, "status": "deleted", "video": ""})
        self._emit_camera_update(camera_id)
        return True

    def list_sources(self, camera_id: str | None = None) -> list[dict]:
        Session = get_session()
        try:
            with Session() as session:
                stmt = select(StreamSource).order_by(StreamSource.camera_id.asc(), StreamSource.id.asc())
                if camera_id:
                    stmt = stmt.where(StreamSource.camera_id == camera_id)
                rows = session.scalars(stmt).all()
                return [self._source_payload(row) for row in rows]
        except OperationalError:
            return []

    def get_source(self, source_id: str) -> dict | None:
        Session = get_session()
        try:
            with Session() as session:
                row = session.get(StreamSource, source_id)
                return self._source_payload(row) if row else None
        except OperationalError:
            return None

    def create_source(
        self,
        *,
        camera_id: str,
        label: str,
        kind: str,
        uri: str | None = None,
        device_name: str | None = None,
        enabled: bool = True,
        is_primary: bool = False,
    ) -> dict:
        kind = (kind or "").strip().lower()
        if kind not in SOURCE_KINDS:
            raise ValueError("Unsupported source kind")
        self._validate_source_fields(kind=kind, uri=uri or "", device_name=device_name or "")

        source_id = f"SRC-{uuid.uuid4().hex[:12].upper()}"
        Session = get_session()
        with Session() as session:
            camera = session.get(Camera, camera_id)
            if not camera:
                camera = Camera(**default_camera_row(camera_id))
                session.add(camera)
                session.flush()

            source = StreamSource(
                id=source_id,
                camera_id=camera_id,
                label=label,
                kind=kind,
                uri=(uri or "").strip() or None,
                device_name=(device_name or "").strip() or None,
                enabled=enabled,
                is_primary=bool(is_primary) or not camera.active_source_id,
                state="idle" if enabled else "disabled",
                restart_count=0,
                error_count=0,
                last_frame_at=None,
                last_error=None,
                degraded=False,
                hls_manifest_path=None,
                last_started_at=None,
                last_stopped_at=None,
                last_exit_code=None,
            )
            session.add(source)
            session.flush()
            if source.is_primary:
                self._set_primary_source(session, source)
            self._sync_camera_row(session, camera_id)
            session.commit()

        self._push_camera_runtime_state(camera_id)
        return self.get_source(source_id) or {"id": source_id}

    def update_source(
        self,
        source_id: str,
        *,
        label: str | None = None,
        kind: str | None = None,
        uri: str | None = None,
        device_name: str | None = None,
        enabled: bool | None = None,
        is_primary: bool | None = None,
    ) -> dict:
        Session = get_session()
        with Session() as session:
            source = session.get(StreamSource, source_id)
            if not source:
                raise KeyError("Source not found")

            next_kind = (kind or source.kind or "").strip().lower()
            next_uri = source.uri if uri is None else ((uri or "").strip() or None)
            next_device_name = source.device_name if device_name is None else ((device_name or "").strip() or None)
            self._validate_source_fields(
                kind=next_kind,
                uri=next_uri or "",
                device_name=next_device_name or "",
            )

            if label is not None:
                source.label = label
            if kind is not None:
                source.kind = next_kind
            if uri is not None:
                source.uri = next_uri
            if device_name is not None:
                source.device_name = next_device_name
            if enabled is not None:
                source.enabled = enabled
                if not enabled:
                    source.state = "disabled"
                    source.degraded = False
            if is_primary:
                self._set_primary_source(session, source)
            self._sync_camera_row(session, source.camera_id)
            session.commit()

        if enabled is False:
            self.stop_source(source_id, silent=True)
        self._push_camera_runtime_state(self.get_source(source_id)["camera_id"])
        return self.get_source(source_id) or {"id": source_id}

    def delete_source(self, source_id: str) -> bool:
        source = self.get_source(source_id)
        if not source:
            return False

        self.stop_source(source_id, silent=True)
        Session = get_session()
        with Session() as session:
            row = session.get(StreamSource, source_id)
            if not row:
                return False
            camera_id = row.camera_id

            # Incident.source_id FKs the source row. It's nullable, so detach
            # historical incidents instead of failing on FK violation.
            session.query(Incident).filter(Incident.source_id == source_id).update(
                {Incident.source_id: None}, synchronize_session=False
            )

            session.delete(row)
            camera = session.get(Camera, camera_id)
            if camera and camera.active_source_id == source_id:
                replacement = session.scalars(
                    select(StreamSource)
                    .where(StreamSource.camera_id == camera_id)
                    .where(StreamSource.id != source_id)
                    .order_by(StreamSource.is_primary.desc(), StreamSource.created_at.asc())
                ).first()
                camera.active_source_id = replacement.id if replacement else None
            self._sync_camera_row(session, camera_id)
            session.commit()

        self._push_camera_runtime_state(source["camera_id"])
        return True

    def start_source(self, source_id: str, *, silent: bool = False) -> dict:
        with self._lock:
            source = self.get_source(source_id)
            if not source:
                if silent:
                    return {"status": "missing"}
                raise KeyError("Source not found")
            if not source.get("enabled", True):
                raise ValueError("Source is disabled")
            if source["kind"] == "simulator" and not self.simulator_enabled:
                raise ValueError(f"Simulator sources are disabled in runtime profile {self.runtime_mode}")

            self._stop_camera_runtimes(source["camera_id"], keep_source_id=source_id)
            runtime = self._build_runtime(source)
            self._start_runtime(runtime)
            return self.get_source(source_id) or source

    def stop_source(self, source_id: str, *, silent: bool = False) -> dict:
        with self._lock:
            runtime = self._runtimes.get(source_id)
            if runtime:
                self._stop_runtime(runtime, reason="stopped")
            elif not silent:
                self._mark_source_state(
                    source_id,
                    state="stopped",
                    degraded=False,
                    last_error=None,
                    hls_manifest_path=None,
                    last_exit_code=None,
                    last_stopped_at=_utcnow(),
                )
            return self.get_source(source_id) or {"id": source_id, "state": "stopped"}

    def restart_source(self, source_id: str) -> dict:
        self.stop_source(source_id, silent=True)
        return self.start_source(source_id)

    def set_source_enabled(self, source_id: str, enabled: bool) -> dict:
        source = self.update_source(source_id, enabled=enabled)
        if not enabled:
            self.stop_source(source_id, silent=True)
        return source

    def live_status(self, *, user_id: str | None = None, role: str | None = None) -> dict:
        payload = []
        for camera in self.list_cameras(user_id=user_id, role=role):
            payload.append(
                {
                    "camera_id": camera["id"],
                    "status": camera["status"],
                    "video": camera.get("stream_url") or "",
                    "stream_url": camera.get("stream_url"),
                    "event": camera.get("event", "none"),
                    "confidence": camera.get("confidence", 0.0),
                    "last_update": camera.get("last_update"),
                    "last_frame_at": camera.get("last_frame_at"),
                    "source_id": camera.get("active_source_id"),
                    "source_kind": camera.get("source_kind"),
                    "tracking": camera.get("tracking"),
                }
            )
        return {"cameras": payload}

    def get_stream_payload(self, camera_id: str) -> dict:
        camera = self.get_camera(camera_id)
        if not camera:
            return {
                "camera_id": camera_id,
                "status": "unavailable",
                "message": "Camera not found.",
                "stream_url": None,
            }

        stream_url = camera.get("stream_url")
        if not stream_url:
            return {
                "camera_id": camera_id,
                "source_id": camera.get("active_source_id"),
                "status": "unavailable",
                "message": "No active media is available for this camera.",
                "stream_url": None,
                "playback": None,
            }

        playback = "hls" if str(stream_url).lower().endswith(".m3u8") else "file"
        message = "Live HLS stream available." if playback == "hls" else "Recorded video playback available."
        return {
            "camera_id": camera_id,
            "source_id": camera.get("active_source_id"),
            "source_kind": camera.get("source_kind"),
            "status": "ready",
            "message": message,
            "stream_url": stream_url,
            "playback": playback,
            "last_frame_at": camera.get("last_frame_at"),
            "degraded": camera.get("degraded", False),
            "last_error": camera.get("last_error"),
        }

    def store_upload(self, *, camera_id: str, file_storage) -> dict:
        filename = Path(file_storage.filename or f"{camera_id}-{uuid.uuid4().hex}.mp4").name
        target_dir = _ensure_dir(self.uploads_dir / camera_id)
        target_path = target_dir / filename
        file_storage.save(target_path)
        return {
            "filename": filename,
            "absolute_path": str(target_path.resolve()),
            "relative_path": _safe_relative(target_path, self.media_root),
            "public_url": self.media_url(_safe_relative(target_path, self.media_root)),
        }

    def create_upload_source(self, *, camera_id: str, upload_relative_path: str, label: str | None = None) -> dict:
        return self.create_source(
            camera_id=camera_id,
            label=label or f"{camera_id} Upload",
            kind="upload_mp4",
            uri=upload_relative_path,
            enabled=False,
            is_primary=False,
        )

    def register_incident_evidence(
        self,
        *,
        incident_id: str,
        source_id: str | None,
        video_path: str | None,
    ) -> list[dict]:
        source = self.get_source(source_id) if source_id else None
        manifest_path: Path | None = None
        if source and source.get("hls_manifest_path"):
            manifest_path = self.media_root / str(source["hls_manifest_path"]).lstrip("/\\")

        input_path = self._resolve_input_media(video_path or "")
        evidence_dir = _ensure_dir(self.incidents_dir / incident_id)
        pre_path = evidence_dir / "pre.mp4"
        post_path = evidence_dir / "post.mp4"
        combined_path = evidence_dir / "clip.mp4"
        thumb_path = evidence_dir / "thumbnail.jpg"

        captured_kinds: list[str] = []

        # Live HLS path: build pre.mp4 from already-on-disk segments,
        # then record post.mp4 forward from now via FFmpeg.
        if manifest_path and manifest_path.exists():
            if self._capture_pre_clip_from_segments(manifest_path, pre_path, INCIDENT_EVIDENCE_PRE_SECONDS):
                captured_kinds.append("pre")
            if self._capture_post_clip_from_manifest(manifest_path, post_path, INCIDENT_EVIDENCE_POST_SECONDS):
                captured_kinds.append("post")
        elif input_path and input_path.exists():
            # Recorded path: use video duration for the moment, then aftermath if available.
            self._capture_pre_clip_from_file(input_path, pre_path, INCIDENT_EVIDENCE_PRE_SECONDS)
            if pre_path.exists():
                captured_kinds.append("pre")
            self._capture_post_clip_from_file(
                input_path,
                post_path,
                pre_seconds=INCIDENT_EVIDENCE_PRE_SECONDS,
                post_seconds=INCIDENT_EVIDENCE_POST_SECONDS,
            )
            if post_path.exists():
                captured_kinds.append("post")

        # Build the combined clip used by the existing single-player UI.
        if pre_path.exists() and post_path.exists():
            self._concat_clips([pre_path, post_path], combined_path)
        elif post_path.exists():
            shutil.copyfile(post_path, combined_path)
        elif pre_path.exists():
            shutil.copyfile(pre_path, combined_path)
        elif input_path and input_path.exists():
            self._capture_clip(input_path, combined_path)

        if combined_path.exists():
            self._capture_thumbnail(combined_path, thumb_path)

        artifacts: list[dict] = []
        if pre_path.exists():
            artifacts.append({
                "artifact_kind": "pre_clip",
                "storage_path": _safe_relative(pre_path, self.media_root),
                "mime_type": "video/mp4",
                "details": {
                    "origin": "phase10-evidence",
                    "window": "pre",
                    "seconds": INCIDENT_EVIDENCE_PRE_SECONDS,
                },
            })
        if post_path.exists():
            artifacts.append({
                "artifact_kind": "post_clip",
                "storage_path": _safe_relative(post_path, self.media_root),
                "mime_type": "video/mp4",
                "details": {
                    "origin": "phase10-evidence",
                    "window": "post",
                    "seconds": INCIDENT_EVIDENCE_POST_SECONDS,
                },
            })
        if combined_path.exists():
            artifacts.append({
                "artifact_kind": "clip",
                "storage_path": _safe_relative(combined_path, self.media_root),
                "mime_type": "video/mp4",
                "details": {
                    "origin": "phase10-evidence",
                    "window": "combined",
                    "captured": captured_kinds,
                },
            })
        if thumb_path.exists():
            artifacts.append({
                "artifact_kind": "thumbnail",
                "storage_path": _safe_relative(thumb_path, self.media_root),
                "mime_type": "image/jpeg",
                "details": {"origin": "phase10-evidence"},
            })

        if not artifacts:
            return []

        Session = get_session()
        with Session() as session:
            existing = {
                (row.artifact_kind, row.storage_path)
                for row in session.scalars(
                    select(IncidentArtifact).where(IncidentArtifact.incident_id == incident_id)
                ).all()
            }
            for artifact in artifacts:
                key = (artifact["artifact_kind"], artifact["storage_path"])
                if key in existing:
                    continue
                session.add(
                    IncidentArtifact(
                        id=f"ART-{uuid.uuid4().hex[:16].upper()}",
                        incident_id=incident_id,
                        artifact_kind=artifact["artifact_kind"],
                        storage_path=artifact["storage_path"],
                        mime_type=artifact["mime_type"],
                        details=artifact["details"],
                    )
                )
            incident = session.get(Incident, incident_id)
            if incident and combined_path.exists() and not incident.video_url:
                incident.video_url = _safe_relative(combined_path, self.media_root)
            session.commit()

        return [
            {
                **artifact,
                "public_url": self.media_url(artifact["storage_path"]),
            }
            for artifact in artifacts
        ]

    def resolve_served_media(self, requested_path: str) -> Path | None:
        """Resolve a public media URL to a file on disk, safely.

        SECURITY: the previous implementation accepted any file under
        ``project_root``, which let ``/api/media/backend/config.py`` (and any
        other source file) be downloaded without authentication. We now resolve
        the request flexibly but only ever return files that land inside an
        explicit allowlist of MEDIA directories — never arbitrary project files.
        """
        clean = (requested_path or "").replace("\\", "/").lstrip("/")
        if not clean:
            return None

        # The only directories that may be served. Bundled demo clips live under
        # backend/data/retraining (referenced by /api/media/backend/data/...),
        # everything else under the media root or the legacy Videos dir.
        allowed_roots = [
            self.media_root.resolve(),
            self.legacy_video_dir.resolve(),
            self.video_dir.resolve(),
            (self.project_root / "backend" / "data" / "retraining").resolve(),
        ]

        # Bases used only to interpret a relative request path; the security
        # decision is whether the RESOLVED file lands in an allowlisted root.
        bases = (self.media_root, self.project_root, self.legacy_video_dir, self.video_dir)
        for base in bases:
            candidate = (base / clean).resolve()
            if not (candidate.exists() and candidate.is_file()):
                continue
            for root in allowed_roots:
                try:
                    candidate.relative_to(root)
                except ValueError:
                    continue
                return candidate
        return None

    def resolve_video_path(self, requested_video: str, camera_id: str) -> str | None:
        del camera_id
        candidate = self._resolve_input_media(requested_video or "")
        return str(candidate) if candidate else None

    def media_url(self, relative_path: str | None) -> str | None:
        if not relative_path:
            return None
        normalized = str(relative_path).replace("\\", "/").lstrip("/")
        return f"/api/media/{normalized}"

    def _camera_payload(self, camera: Camera | None, *, session) -> dict:
        if not camera:
            return {}
        live_state = camera_states.get(camera.id, {})
        active_source = None
        if camera.active_source_id:
            active_source = session.get(StreamSource, camera.active_source_id)
            if active_source and not active_source.enabled:
                active_source = None
        if active_source is None and camera.sources:
            active_source = next(
                (row for row in camera.sources if row.is_primary and row.enabled),
                next((row for row in camera.sources if row.enabled), None),
            )

        status = self._camera_status(active_source)
        payload = camera.to_dict()
        source_stream_url = self._source_stream_url(active_source) if active_source else None
        payload.update(
            {
                "status": status,
                "source_state": active_source.state if active_source else "idle",
                "source_kind": active_source.kind if active_source else None,
                "stream_url": source_stream_url,
                "video": source_stream_url or "",
                "last_frame_at": _iso(active_source.last_frame_at) if active_source else None,
                "last_error": active_source.last_error if active_source else None,
                "degraded": bool(active_source.degraded) if active_source else False,
                "event": live_state.get("event", "none"),
                "confidence": live_state.get("confidence", 0.0),
                "last_update": live_state.get("last_update"),
                "tracking": live_state.get("tracking"),
            }
        )
        return payload

    def _source_payload(self, source: StreamSource | None) -> dict:
        if not source:
            return {}
        payload = source.to_dict()
        payload["stream_url"] = self._source_stream_url(source)
        payload["public_uri"] = self.media_url(source.uri) if source.kind == "upload_mp4" else None
        payload["recorded_detection_supported"] = source.kind == "upload_mp4"
        return payload

    def _camera_status(self, source: StreamSource | None) -> str:
        if not source:
            return "offline"
        if source.kind == "upload_mp4":
            if not source.enabled or source.state == "disabled":
                return "offline"
            if source.state == "completed":
                return "offline"
            if source.degraded:
                return "degraded"
            return "online" if self._resolve_input_media(source.uri or "") else "degraded"
        if source.state == "running" and not source.degraded:
            return "online"
        if source.state in {"starting", "degraded", "error"} or source.degraded:
            return "degraded"
        if source.state == "disabled":
            return "offline"
        return "offline"

    def _set_primary_source(self, session, source: StreamSource) -> None:
        for sibling in session.scalars(
            select(StreamSource).where(StreamSource.camera_id == source.camera_id)
        ).all():
            sibling.is_primary = sibling.id == source.id
        camera = session.get(Camera, source.camera_id)
        if camera:
            camera.active_source_id = source.id

    def _validate_source_fields(self, *, kind: str, uri: str, device_name: str) -> None:
        if kind == "rtsp" and not uri:
            raise ValueError("RTSP sources require a URI")
        if kind == "upload_mp4" and not uri:
            raise ValueError("Upload MP4 sources require a file path")
        if kind == "webcam" and not (device_name or uri):
            raise ValueError("Webcam sources require a device_name or URI")

    def _resolve_input_media(self, value: str) -> Path | None:
        raw = (value or "").strip()
        if not raw:
            return None
        clean = raw.replace("\\", "/")
        if clean.startswith("simulator://") or clean.startswith("lavfi:"):
            return None

        allowed_roots = [
            self.media_root.resolve(),
            self.project_root.resolve(),
            self.video_dir.resolve(),
            self.legacy_video_dir.resolve(),
        ]
        candidates = []
        path = Path(clean)
        if path.is_absolute():
            candidates.append(path)
        else:
            candidates.extend(
                [
                    self.media_root / clean,
                    self.project_root / clean,
                    self.video_dir / clean,
                    self.legacy_video_dir / clean,
                ]
            )

        for candidate in candidates:
            try:
                resolved = candidate.resolve()
            except OSError:
                continue
            try:
                next(
                    root
                    for root in allowed_roots
                    if resolved == root or resolved.is_relative_to(root)
                )
            except (AttributeError, StopIteration):
                is_allowed = False
                for root in allowed_roots:
                    try:
                        resolved.relative_to(root)
                        is_allowed = True
                        break
                    except ValueError:
                        continue
                if not is_allowed:
                    continue
            if resolved.exists() and resolved.is_file():
                return resolved
        return None

    def _source_stream_url(self, source: StreamSource | None) -> str | None:
        if not source:
            return None
        if source.hls_manifest_path:
            return self.media_url(source.hls_manifest_path)
        if (
            source.kind == "upload_mp4"
            and source.state != "completed"
            and source.uri
            and self._resolve_input_media(source.uri)
        ):
            return self.media_url(source.uri)
        return None

    @staticmethod
    def _bundled_video_sort_priority(event_hint: str) -> int:
        if event_hint == "violence":
            return 0
        if event_hint == "crash":
            return 1
        if event_hint == "fire":
            return 2
        return 3

    @staticmethod
    def _bundled_video_event_hint(path: Path) -> str:
        lowered = path.name.lower()
        if "violence" in lowered:
            return "violence"
        if "crash" in lowered or "accident" in lowered:
            return "crash"
        if "fire" in lowered:
            return "fire"
        return "video"

    def _bundled_video_display_name(self, path: Path) -> str:
        event_hint = self._bundled_video_event_hint(path)
        stem = path.stem.replace("_", " ").strip()
        return f"{event_hint.title()} Demo: {stem}"

    @staticmethod
    def _bundled_source_id(camera_id: str) -> str:
        normalized = str(camera_id).replace(" ", "-").upper()
        return f"SRC-{normalized}-BUNDLED"

    def _bundled_video_assignments(
        self,
        videos: list[dict],
        *,
        limit: int | None = None,
    ) -> list[tuple[str, dict]]:
        grouped: dict[str, list[dict]] = {
            "violence": [],
            "crash": [],
            "fire": [],
            "video": [],
        }
        for video in videos:
            grouped.setdefault(str(video.get("event_hint") or "video"), []).append(video)

        used_cameras: set[str] = set()
        assignments: list[tuple[str, dict]] = []
        remaining_videos: list[dict] = []
        max_assignments = len(self.default_cameras) if limit is None else max(0, int(limit))
        if max_assignments <= 0:
            return assignments

        preferred_pools = {
            "violence": [camera_id for camera_id in VIOLENCE_CAMERAS if camera_id in self.default_cameras],
            "crash": [camera_id for camera_id in CRASH_CAMERAS if camera_id in self.default_cameras],
            "fire": [camera_id for camera_id in self.default_cameras],
            "video": [camera_id for camera_id in self.default_cameras],
        }

        for event_hint in ("violence", "crash", "fire", "video"):
            event_videos = list(grouped.get(event_hint, []))
            preferred_cameras = [camera_id for camera_id in preferred_pools[event_hint] if camera_id not in used_cameras]
            assigned_count = 0
            for camera_id, video in zip(preferred_cameras, event_videos):
                if len(assignments) >= max_assignments:
                    return assignments
                used_cameras.add(camera_id)
                assignments.append((camera_id, video))
                assigned_count += 1
            remaining_videos.extend(event_videos[assigned_count:])

        for video in remaining_videos:
            if len(assignments) >= max_assignments:
                break
            target_camera = next(
                (camera_id for camera_id in self.default_cameras if camera_id not in used_cameras),
                None,
            )
            if target_camera is None:
                break
            used_cameras.add(target_camera)
            assignments.append((target_camera, video))

        return assignments

    def _build_runtime(self, source: dict) -> SourceRuntime:
        camera_dir = self.live_dir / source["camera_id"]
        if camera_dir.exists():
            shutil.rmtree(camera_dir)
        _ensure_dir(camera_dir)

        manifest_path = camera_dir / "index.m3u8"
        log_path = camera_dir / "ffmpeg.log"
        command = self._build_ffmpeg_command(source=source, manifest_path=manifest_path)
        return SourceRuntime(
            source_id=source["id"],
            camera_id=source["camera_id"],
            kind=source["kind"],
            manifest_path=manifest_path,
            log_path=log_path,
            command=command,
        )

    def _build_ffmpeg_command(self, *, source: dict, manifest_path: Path) -> list[str]:
        input_args = self._build_input_args(source)
        segment_pattern = str((manifest_path.parent / "segment_%05d.ts").resolve())
        manifest_target = str(manifest_path.resolve())
        keyframe_interval = max(HLS_SEGMENT_SECONDS * LIVE_SIMULATOR_FRAME_RATE, LIVE_SIMULATOR_FRAME_RATE)

        command = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-y",
            *input_args,
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-g",
            str(keyframe_interval),
            "-keyint_min",
            str(keyframe_interval),
            "-force_key_frames",
            f"expr:gte(t,n_forced*{HLS_SEGMENT_SECONDS})",
            "-sc_threshold",
            "0",
            "-f",
            "hls",
            "-hls_time",
            str(HLS_SEGMENT_SECONDS),
            "-hls_list_size",
            str(HLS_PLAYLIST_LENGTH),
            "-hls_flags",
            "delete_segments+append_list+omit_endlist+independent_segments+program_date_time",
            "-hls_segment_filename",
            segment_pattern,
            manifest_target,
        ]
        return command

    def _build_input_args(self, source: dict) -> list[str]:
        kind = source["kind"]
        uri = (source.get("uri") or "").strip()
        device_name = (source.get("device_name") or "").strip()

        if kind == "simulator":
            local_path = self._resolve_input_media(uri)
            if local_path:
                return ["-stream_loop", "-1", "-re", "-i", str(local_path)]
            expr = uri[len("lavfi:") :] if uri.startswith("lavfi:") else (
                f"testsrc2=size={LIVE_SIMULATOR_WIDTH}x{LIVE_SIMULATOR_HEIGHT}:rate={LIVE_SIMULATOR_FRAME_RATE}"
            )
            return ["-re", "-f", "lavfi", "-i", expr]

        if kind == "upload_mp4":
            local_path = self._resolve_input_media(uri)
            if not local_path:
                raise ValueError("Upload MP4 source file could not be resolved")
            return ["-re", "-i", str(local_path)]

        if kind == "webcam":
            device_ref = device_name or uri
            if device_ref.startswith("lavfi:"):
                return ["-re", "-f", "lavfi", "-i", device_ref[len("lavfi:") :]]
            if os.name == "nt":
                input_value = device_ref if device_ref.lower().startswith("video=") else f"video={device_ref}"
                return ["-f", "dshow", "-i", input_value]
            return ["-f", "v4l2", "-i", device_ref]

        if kind == "rtsp":
            return ["-rtsp_transport", "tcp", "-i", uri]

        raise ValueError(f"Unsupported source kind: {kind}")

    def _start_runtime(self, runtime: SourceRuntime) -> None:
        runtime.stop_event.clear()
        runtime.start_monotonic = time.monotonic()
        runtime.last_frame_monotonic = 0.0
        runtime.last_manifest_mtime = 0.0
        runtime.log_handle = open(runtime.log_path, "ab")
        runtime.process = subprocess.Popen(
            runtime.command,
            stdout=subprocess.DEVNULL,
            stderr=runtime.log_handle,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        self._runtimes[runtime.source_id] = runtime
        self._mark_source_state(
            runtime.source_id,
            state="starting",
            degraded=False,
            last_error=None,
            hls_manifest_path=_safe_relative(runtime.manifest_path, self.media_root),
            last_started_at=_utcnow(),
            last_stopped_at=None,
            last_exit_code=None,
        )
        runtime.monitor_thread = threading.Thread(
            target=self._monitor_runtime,
            args=(runtime.source_id,),
            daemon=True,
            name=f"vigil-source-{runtime.source_id}",
        )
        runtime.monitor_thread.start()

    def _stop_camera_runtimes(self, camera_id: str, *, keep_source_id: str | None = None) -> None:
        for source_id, runtime in list(self._runtimes.items()):
            if runtime.camera_id != camera_id:
                continue
            if keep_source_id and source_id == keep_source_id:
                continue
            self._stop_runtime(runtime, reason="stopped")

    def _stop_runtime(self, runtime: SourceRuntime, *, reason: str) -> None:
        runtime.desired_running = False
        runtime.stop_event.set()

        process = runtime.process
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

        if runtime.log_handle:
            try:
                runtime.log_handle.close()
            except OSError:
                pass

        self._mark_source_state(
            runtime.source_id,
            state="disabled" if reason == "disabled" else "stopped",
            degraded=False,
            last_error=None,
            hls_manifest_path=None,
            last_stopped_at=_utcnow(),
            last_exit_code=process.returncode if process else None,
        )
        self._live_fire_blocked_until.pop(runtime.source_id, None)
        for key in list(self._live_incident_blocked_until.keys()):
            if key[0] == runtime.source_id:
                self._live_incident_blocked_until.pop(key, None)
        self._runtimes.pop(runtime.source_id, None)

    @staticmethod
    def _model_registry_service():
        try:
            from backend.app import model_registry_service

            return model_registry_service
        except Exception:
            return None

    @staticmethod
    def _latest_segment_path(runtime: SourceRuntime) -> Path | None:
        try:
            segments = sorted(
                runtime.manifest_path.parent.glob("segment_*.ts"),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            return None
        if segments:
            return segments[0]
        if runtime.manifest_path.exists():
            return runtime.manifest_path
        return None

    def _run_live_detection_loop(self, runtime: SourceRuntime) -> None:
        """Periodically run violence/crash/fire inference on the latest HLS segment."""
        if get_offline_mode_state():
            return
        registry = self._model_registry_service()
        if registry is None:
            return

        now_mono = time.monotonic()
        if (
            runtime.last_inference_check_monotonic
            and (now_mono - runtime.last_inference_check_monotonic) < LIVE_INFERENCE_INTERVAL_SECONDS
        ):
            return

        target = self._latest_segment_path(runtime)
        if target is None:
            return
        runtime.last_inference_check_monotonic = now_mono

        try:
            result = registry.run_camera_inference(str(target), camera_id=runtime.camera_id)
        except Exception:
            return

        event = (result.get("event") or "none").strip().lower()
        if event in {"car_crash", "traffic"}:
            event = "crash"
        is_incident = bool(result.get("is_incident"))

        update_camera_inference(
            runtime.camera_id,
            {
                "camera_id": runtime.camera_id,
                "status": "incident" if is_incident else "online",
                "event": event if is_incident and event in {"violence", "crash", "fire"} else "none",
                "confidence": float(result.get("confidence") or 0.0) if is_incident else 0.0,
                "model": result.get("model") or result.get("model_id") or event,
                "model_id": result.get("model_id"),
                "task": result.get("task"),
                "latency_ms": int(result.get("latency_ms") or 0),
                "tracking": result.get("tracking"),
                "last_update": time.time(),
            },
        )
        self._push_camera_runtime_state(runtime.camera_id)

        if not is_incident:
            return

        incident_candidates = result.get("incident_candidates") or []
        if not incident_candidates and event in {"violence", "crash", "fire"}:
            incident_candidates = [{
                "task": event,
                "event": event,
                "confidence": result.get("confidence"),
                "model_id": result.get("model_id"),
                "model_name": result.get("model"),
                "runtime": result.get("runtime"),
                "is_incident": True,
            }]

        for candidate in incident_candidates:
            task = (candidate.get("task") or candidate.get("event") or "").strip().lower()
            if task in {"car_crash", "traffic"}:
                task = "crash"
            if task not in {"violence", "crash", "fire"}:
                continue

            block_key = (runtime.source_id, task)
            now_ts = time.time()
            if now_ts < self._live_incident_blocked_until.get(block_key, 0.0):
                continue

            extra: dict[str, Any] = {
                "origin": "live_source",
                "source_kind": runtime.kind,
                "task": task,
                "model_id": candidate.get("model_id"),
                "runtime": candidate.get("runtime"),
            }
            if task == "violence":
                people_peak = int(result.get("people_peak_count") or 0)
                people_unique = int(result.get("people_unique_count") or 0)
                people_avg = int(result.get("people_count") or 0)
                people_count = people_peak or people_unique or people_avg
                if people_count:
                    extra["people_count"] = people_count
                    extra["people_peak_count"] = people_peak or people_count
                    extra["people_unique_count"] = people_unique or 0
            elif task == "crash":
                vehicle_unique = int(result.get("vehicle_unique_count") or 0)
                vehicle_peak = int(result.get("vehicle_peak_count") or 0)
                vehicle_avg = int(result.get("vehicle_count") or 0)
                vehicle_count = vehicle_unique or vehicle_peak or vehicle_avg
                if vehicle_count:
                    extra["vehicle_count"] = vehicle_count
                    extra["vehicle_peak_count"] = vehicle_peak or vehicle_count
                    extra["vehicle_unique_count"] = vehicle_unique or 0

            try:
                from backend.services.incident_storage import add_incident

                add_incident(
                    camera_id=runtime.camera_id,
                    event_type=task,
                    confidence=float(candidate.get("confidence") or 0.0),
                    video_path=_safe_relative(target, self.media_root),
                    model=candidate.get("model_name") or candidate.get("model") or task,
                    extra=extra,
                    source_id=runtime.source_id,
                    create_evidence=True,
                )
            except Exception:
                continue

            cooldown_seconds = {
                "violence": LIVE_VIOLENCE_INCIDENT_COOLDOWN_SECONDS,
                "crash": LIVE_CRASH_INCIDENT_COOLDOWN_SECONDS,
                "fire": LIVE_FIRE_INCIDENT_COOLDOWN_SECONDS,
            }.get(task, 30)
            self._live_incident_blocked_until[block_key] = now_ts + cooldown_seconds

    def _run_live_fire_detection(self, runtime: SourceRuntime) -> None:
        if get_offline_mode_state():
            return

        registry = self._model_registry_service()
        if registry is None or not registry.is_task_enabled("fire"):
            return

        now_monotonic = time.monotonic()
        if runtime.last_fire_check_monotonic and (
            now_monotonic - runtime.last_fire_check_monotonic
        ) < LIVE_FIRE_INFERENCE_INTERVAL_SECONDS:
            return

        target = self._latest_segment_path(runtime)
        if target is None:
            return
        runtime.last_fire_check_monotonic = now_monotonic

        result = registry.infer_task("fire", str(target), source="live")
        event = str(result.get("event") or "").strip().lower()
        confidence = float(result.get("confidence") or 0.0)
        update_camera_inference(
            runtime.camera_id,
            {
                "camera_id": runtime.camera_id,
                "event": event if result.get("success") and event == "fire" else "none",
                "confidence": confidence if result.get("success") and event == "fire" else 0.0,
                "model": result.get("model_name") or result.get("model_id") or "fire",
                "model_id": result.get("model_id"),
                "task": result.get("task"),
                "latency_ms": result.get("latency_ms", 0),
                "tracking": result.get("tracking"),
                "last_update": time.time(),
            },
        )
        self._push_camera_runtime_state(runtime.camera_id)

        if not (result.get("success") and result.get("is_incident") and event == "fire"):
            return

        blocked_until = self._live_fire_blocked_until.get(runtime.source_id, 0.0)
        now_ts = time.time()
        if now_ts < blocked_until:
            return

        try:
            from backend.services.incident_storage import add_incident

            add_incident(
                camera_id=runtime.camera_id,
                event_type="fire",
                confidence=confidence,
                video_path=_safe_relative(target, self.media_root),
                model=result.get("model_name") or result.get("model_id") or "fire",
                extra={
                    "origin": "live_source",
                    "source_kind": runtime.kind,
                    "runtime": result.get("runtime"),
                    "model_id": result.get("model_id"),
                    "label": "Possible fire detected in live source",
                },
                source_id=runtime.source_id,
                create_evidence=True,
            )
            self._live_fire_blocked_until[runtime.source_id] = now_ts + LIVE_FIRE_INCIDENT_COOLDOWN_SECONDS
        except Exception:
            return

    def _monitor_runtime(self, source_id: str) -> None:
        while True:
            with self._lock:
                runtime = self._runtimes.get(source_id)
            if not runtime or not runtime.desired_running:
                return

            process = runtime.process
            if process is None:
                return

            manifest_exists = runtime.manifest_path.exists()
            if manifest_exists:
                try:
                    manifest_mtime = runtime.manifest_path.stat().st_mtime
                except OSError:
                    manifest_mtime = 0.0
                if manifest_mtime > runtime.last_manifest_mtime:
                    runtime.last_manifest_mtime = manifest_mtime
                    runtime.last_frame_monotonic = time.monotonic()
                    self._mark_source_state(
                        source_id,
                        state="running",
                        degraded=False,
                        last_error=None,
                        hls_manifest_path=_safe_relative(runtime.manifest_path, self.media_root),
                        last_frame_at=_utcnow(),
                    )

            exit_code = process.poll()
            if exit_code is not None:
                if runtime.kind == "upload_mp4" and exit_code == 0:
                    self._handle_runtime_completion(runtime, exit_code=exit_code)
                    return
                self._handle_runtime_failure(runtime, message=f"FFmpeg exited with code {exit_code}", exit_code=exit_code)
                return

            if runtime.last_frame_monotonic:
                stalled_for = time.monotonic() - runtime.last_frame_monotonic
                if stalled_for >= LIVE_STALL_SECONDS:
                    self._handle_runtime_failure(runtime, message="Live stream stalled without new frames", exit_code=None)
                    return
            elif (time.monotonic() - runtime.start_monotonic) >= LIVE_STARTUP_GRACE_SECONDS:
                self._handle_runtime_failure(runtime, message="Live stream did not produce HLS output during startup", exit_code=None)
                return

            if runtime.last_frame_monotonic:
                self._run_live_detection_loop(runtime)

            if runtime.stop_event.wait(1.0):
                return

    def _handle_runtime_completion(self, runtime: SourceRuntime, *, exit_code: int | None) -> None:
        if runtime.log_handle:
            try:
                runtime.log_handle.close()
            except OSError:
                pass
            runtime.log_handle = None

        self._mark_source_state(
            runtime.source_id,
            state="completed",
            degraded=False,
            last_error=None,
            hls_manifest_path=None,
            last_stopped_at=_utcnow(),
            last_exit_code=exit_code,
        )
        with self._lock:
            self._runtimes.pop(runtime.source_id, None)

    def _handle_runtime_failure(self, runtime: SourceRuntime, *, message: str, exit_code: int | None) -> None:
        last_error = _tail_text(runtime.log_path) or message
        should_restart = runtime.kind in RESTARTABLE_KINDS and runtime.restart_attempts < LIVE_RESTART_LIMIT

        if runtime.process and runtime.process.poll() is None:
            runtime.process.terminate()
            try:
                runtime.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                runtime.process.kill()
                runtime.process.wait(timeout=3)

        if runtime.log_handle:
            try:
                runtime.log_handle.close()
            except OSError:
                pass
            runtime.log_handle = None

        if should_restart and runtime.desired_running:
            runtime.restart_attempts += 1
            backoff_seconds = min(
                LIVE_RESTART_BACKOFF_SECONDS * (2 ** (runtime.restart_attempts - 1)),
                LIVE_RESTART_BACKOFF_MAX_SECONDS,
            )
            self._mark_source_state(
                runtime.source_id,
                state="degraded",
                degraded=True,
                last_error=last_error,
                last_exit_code=exit_code,
                increment_error=True,
                increment_restart=True,
            )
            if not runtime.stop_event.wait(backoff_seconds):
                try:
                    rebuilt = self._build_runtime(self.get_source(runtime.source_id) or {})
                    rebuilt.restart_attempts = runtime.restart_attempts
                    self._start_runtime(rebuilt)
                except Exception as exc:
                    self._mark_source_state(
                        runtime.source_id,
                        state="error",
                        degraded=True,
                        last_error=str(exc),
                        last_exit_code=exit_code,
                        increment_error=True,
                    )
            return

        self._mark_source_state(
            runtime.source_id,
            state="error",
            degraded=True,
            last_error=last_error,
            last_exit_code=exit_code,
            increment_error=True,
        )
        with self._lock:
            self._runtimes.pop(runtime.source_id, None)

    def _mark_source_state(
        self,
        source_id: str,
        *,
        state: str | None = None,
        degraded: bool | None = None,
        last_error: str | object = _UNSET,
        hls_manifest_path: str | None | object = _UNSET,
        last_frame_at: datetime | None = None,
        last_started_at: datetime | None = None,
        last_stopped_at: datetime | None = None,
        last_exit_code: int | None | object = _UNSET,
        increment_error: bool = False,
        increment_restart: bool = False,
    ) -> None:
        Session = get_session()
        with Session() as session:
            source = session.get(StreamSource, source_id)
            if not source:
                return
            if state is not None:
                source.state = state
            if degraded is not None:
                source.degraded = degraded
            if last_error is not _UNSET:
                source.last_error = str(last_error)[:2000] if last_error else None
            if hls_manifest_path is not _UNSET:
                source.hls_manifest_path = hls_manifest_path
            if last_frame_at is not None:
                source.last_frame_at = last_frame_at
            if last_started_at is not None:
                source.last_started_at = last_started_at
            if last_stopped_at is not None:
                source.last_stopped_at = last_stopped_at
            if last_exit_code is not _UNSET:
                source.last_exit_code = last_exit_code
            if increment_error:
                source.error_count = int(source.error_count or 0) + 1
            if increment_restart:
                source.restart_count = int(source.restart_count or 0) + 1

            self._sync_camera_row(session, source.camera_id)
            session.commit()
            camera_id = source.camera_id
        self._push_camera_runtime_state(camera_id)

    def _sync_camera_row(self, session, camera_id: str) -> None:
        camera = session.get(Camera, camera_id)
        if not camera:
            return

        active_source = None
        if camera.active_source_id:
            active_source = session.get(StreamSource, camera.active_source_id)
            if active_source and not active_source.enabled:
                active_source = None
        if active_source is None:
            active_source = session.scalars(
                select(StreamSource)
                .where(StreamSource.camera_id == camera_id)
                .where(StreamSource.enabled.is_(True))
                .order_by(StreamSource.is_primary.desc(), StreamSource.created_at.asc())
            ).first()
            camera.active_source_id = active_source.id if active_source else None

        if not active_source:
            camera.health_status = "offline"
            camera.health_summary = {"active_source_id": None}
            return

        health_status = self._camera_status(active_source)
        camera.health_status = health_status
        camera.health_summary = {
            "active_source_id": active_source.id,
            "source_kind": active_source.kind,
            "source_state": active_source.state,
            "degraded": bool(active_source.degraded),
            "last_frame_at": _iso(active_source.last_frame_at),
            "last_error": active_source.last_error,
            "stream_url": self.media_url(active_source.hls_manifest_path),
        }

    def _push_camera_runtime_state(self, camera_id: str) -> None:
        camera = self.get_camera(camera_id)
        if not camera:
            return
        current = camera_states.get(camera_id, {})
        camera_states.set(
            camera_id,
            {
                **current,
                "camera_id": camera_id,
                "status": camera.get("status", "offline"),
                "video": camera.get("stream_url") or "",
                "stream_url": camera.get("stream_url"),
                "source_id": camera.get("active_source_id"),
                "source_kind": camera.get("source_kind"),
                "last_update": _utcnow().isoformat(),
                "last_frame_at": camera.get("last_frame_at"),
            },
        )
        self._emit_camera_update(camera_id)

    def _emit_camera_update(self, camera_id: str) -> None:
        camera = self.get_camera(camera_id)
        if not camera:
            return
        try:
            from backend.app import emit_camera_update

            emit_camera_update(camera)
        except Exception:
            pass

    def _capture_clip(self, input_path: Path, output_path: Path) -> None:
        if output_path.exists():
            output_path.unlink()
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(input_path.resolve()),
                "-t",
                str(INCIDENT_EVIDENCE_CLIP_SECONDS),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(output_path.resolve()),
            ],
            check=False,
            timeout=60,
        )

    def _capture_pre_clip_from_segments(self, manifest_path: Path, output_path: Path, pre_seconds: int) -> bool:
        """Concatenate the most recent HLS segments to produce ``pre.mp4``."""
        if pre_seconds <= 0:
            return False
        try:
            segment_dir = manifest_path.parent
            segments = sorted(
                segment_dir.glob("segment_*.ts"),
                key=lambda path: path.stat().st_mtime,
            )
        except OSError:
            return False
        if not segments:
            return False

        segment_seconds = max(1, int(HLS_SEGMENT_SECONDS))
        needed_segments = max(1, (pre_seconds + segment_seconds - 1) // segment_seconds)
        recent_segments = segments[-needed_segments:]
        if not recent_segments:
            return False

        concat_list = manifest_path.parent / f"_concat_{uuid.uuid4().hex[:8]}.txt"
        try:
            concat_list.write_text(
                "\n".join(f"file '{segment.resolve()}'" for segment in recent_segments),
                encoding="utf-8",
            )
            if output_path.exists():
                output_path.unlink()
            subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_list.resolve()),
                    "-t",
                    str(int(pre_seconds)),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-pix_fmt",
                    "yuv420p",
                    "-an",
                    str(output_path.resolve()),
                ],
                check=False,
                timeout=60,
            )
        finally:
            try:
                concat_list.unlink(missing_ok=True)
            except OSError:
                pass
        return output_path.exists()

    def _capture_post_clip_from_manifest(self, manifest_path: Path, output_path: Path, post_seconds: int) -> bool:
        """Record ``post_seconds`` of the live source forward from now."""
        if post_seconds <= 0:
            return False

        # Best-effort: read the manifest as-is; FFmpeg will follow the playlist
        # and record forward. This blocks for up to post_seconds seconds.
        if output_path.exists():
            output_path.unlink()
        timeout = post_seconds + 30
        completed = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-live_start_index",
                "-1",
                "-i",
                str(manifest_path.resolve()),
                "-t",
                str(int(post_seconds)),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(output_path.resolve()),
            ],
            check=False,
            timeout=timeout,
        )
        return output_path.exists() and completed.returncode == 0

    def _capture_pre_clip_from_file(self, input_path: Path, output_path: Path, pre_seconds: int) -> None:
        if pre_seconds <= 0:
            return
        if output_path.exists():
            output_path.unlink()
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(input_path.resolve()),
                "-t",
                str(int(pre_seconds)),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(output_path.resolve()),
            ],
            check=False,
            timeout=60,
        )

    def _capture_post_clip_from_file(
        self,
        input_path: Path,
        output_path: Path,
        *,
        pre_seconds: int,
        post_seconds: int,
    ) -> None:
        if post_seconds <= 0:
            return
        if output_path.exists():
            output_path.unlink()
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                str(max(0, int(pre_seconds))),
                "-i",
                str(input_path.resolve()),
                "-t",
                str(int(post_seconds)),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(output_path.resolve()),
            ],
            check=False,
            timeout=90,
        )

    def _concat_clips(self, parts: list[Path], output_path: Path) -> None:
        existing = [part for part in parts if part.exists()]
        if not existing:
            return
        if output_path.exists():
            output_path.unlink()
        if len(existing) == 1:
            shutil.copyfile(existing[0], output_path)
            return

        concat_list = output_path.parent / f"_concat_{uuid.uuid4().hex[:8]}.txt"
        try:
            concat_list.write_text(
                "\n".join(f"file '{part.resolve()}'" for part in existing),
                encoding="utf-8",
            )
            subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_list.resolve()),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-pix_fmt",
                    "yuv420p",
                    "-an",
                    str(output_path.resolve()),
                ],
                check=False,
                timeout=120,
            )
        finally:
            try:
                concat_list.unlink(missing_ok=True)
            except OSError:
                pass

    def _capture_thumbnail(self, input_path: Path, output_path: Path) -> None:
        if output_path.exists():
            output_path.unlink()
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                str(INCIDENT_EVIDENCE_THUMBNAIL_AT_SECONDS),
                "-i",
                str(input_path.resolve()),
                "-frames:v",
                "1",
                str(output_path.resolve()),
            ],
            check=False,
            timeout=30,
        )
