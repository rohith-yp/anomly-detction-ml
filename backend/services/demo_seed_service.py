from __future__ import annotations

import os
import shutil
from pathlib import Path

from sqlalchemy import select
from werkzeug.security import generate_password_hash

from backend.db import (
    Camera,
    DemoRequest,
    HealthSnapshot,
    Incident,
    IncidentAction,
    IncidentArtifact,
    IncidentDispatch,
    StreamSource,
    User,
    get_session,
)


def _demo_password(env_name: str, default_value: str) -> str:
    """Resolve demo passwords from env vars so the source tree never ships
    operational credentials. The defaults are still wired in for the
    `demo_local` profile only — see backend/runtime_profiles.py.
    """
    return (os.getenv(env_name) or default_value).strip() or default_value


DEFAULT_ACCESS_USER_FIXTURES = (
    {
        "id": "demo-admin-user",
        "email": (os.getenv("DEMO_ADMIN_EMAIL") or "admin@vigil.com").strip().lower(),
        "name": os.getenv("DEMO_ADMIN_NAME") or "Admin User",
        "password": _demo_password("DEMO_ADMIN_PASSWORD", "admin123"),
        "role": "admin",
        "phone": "",
    },
    {
        "id": "demo-officer-user",
        "email": (os.getenv("DEMO_OFFICER_EMAIL") or "officer@vigil.com").strip().lower(),
        "name": os.getenv("DEMO_OFFICER_NAME") or "Officer User",
        "password": _demo_password("DEMO_OFFICER_PASSWORD", "officer123"),
        "role": "officer",
        "phone": "",
    },
    {
        "id": "demo-security-user",
        "email": (os.getenv("DEMO_SECURITY_EMAIL") or "security@vigil.com").strip().lower(),
        "name": os.getenv("DEMO_SECURITY_NAME") or "Security User",
        "password": _demo_password("DEMO_SECURITY_PASSWORD", "security123"),
        "role": "security",
        "phone": "",
    },
)

DEMO_USER_FIXTURES = DEFAULT_ACCESS_USER_FIXTURES
LEGACY_DEFAULT_USER_EMAILS = ("admin@yourcompany.local",)


def _fixture_for_role(role: str | None) -> dict[str, str]:
    normalized_role = str(role or "admin").strip().lower()
    for fixture in DEFAULT_ACCESS_USER_FIXTURES:
        if fixture["role"] == normalized_role:
            return fixture
    return DEFAULT_ACCESS_USER_FIXTURES[0]


def _apply_user_fixture(*, row: User, fixture: dict[str, str], password_hash: str) -> bool:
    changed = False
    desired_values = {
        "name": fixture["name"],
        "email": fixture["email"],
        "password_hash": password_hash,
        "phone": fixture["phone"],
        "role": fixture["role"],
        "status": "active",
    }
    for field_name, field_value in desired_values.items():
        if getattr(row, field_name) != field_value:
            setattr(row, field_name, field_value)
            changed = True
    return changed


def _reassign_user_references(*, session, legacy_user_id: str, replacement_user_id: str) -> int:
    if legacy_user_id == replacement_user_id:
        return 0

    migrated = 0
    migrated += int(
        session.query(Incident).filter(Incident.ack_by_id == legacy_user_id).update(
            {Incident.ack_by_id: replacement_user_id},
            synchronize_session=False,
        )
    )
    migrated += int(
        session.query(Incident).filter(Incident.assigned_security_id == legacy_user_id).update(
            {Incident.assigned_security_id: replacement_user_id},
            synchronize_session=False,
        )
    )
    migrated += int(
        session.query(Incident).filter(Incident.resolved_by_id == legacy_user_id).update(
            {Incident.resolved_by_id: replacement_user_id},
            synchronize_session=False,
        )
    )
    migrated += int(
        session.query(Incident).filter(Incident.rejected_by_id == legacy_user_id).update(
            {Incident.rejected_by_id: replacement_user_id},
            synchronize_session=False,
        )
    )
    migrated += int(
        session.query(IncidentDispatch).filter(IncidentDispatch.user_id == legacy_user_id).update(
            {IncidentDispatch.user_id: replacement_user_id},
            synchronize_session=False,
        )
    )
    migrated += int(
        session.query(IncidentDispatch).filter(IncidentDispatch.dispatched_by_id == legacy_user_id).update(
            {IncidentDispatch.dispatched_by_id: replacement_user_id},
            synchronize_session=False,
        )
    )
    migrated += int(
        session.query(IncidentAction).filter(IncidentAction.actor_user_id == legacy_user_id).update(
            {IncidentAction.actor_user_id: replacement_user_id},
            synchronize_session=False,
        )
    )
    migrated += int(
        session.query(IncidentAction).filter(IncidentAction.target_user_id == legacy_user_id).update(
            {IncidentAction.target_user_id: replacement_user_id},
            synchronize_session=False,
        )
    )
    return migrated


def sync_default_access_users(*, remove_legacy_emails: tuple[str, ...] = LEGACY_DEFAULT_USER_EMAILS) -> dict:
    Session = get_session()
    created = 0
    updated = 0
    removed = 0
    migrated_references = 0

    with Session() as session:
        existing = {
            str(user.email).strip().lower(): user
            for user in session.scalars(select(User)).all()
        }
        fixture_users_by_email: dict[str, User] = {}

        for fixture in DEFAULT_ACCESS_USER_FIXTURES:
            fixture_email = fixture["email"]
            row = existing.get(fixture_email)
            password_hash = generate_password_hash(fixture["password"])
            if row is None:
                row = User(
                    id=fixture["id"],
                    name=fixture["name"],
                    email=fixture["email"],
                    password_hash=password_hash,
                    phone=fixture["phone"],
                    role=fixture["role"],
                    status="active",
                )
                session.add(row)
                created += 1
            else:
                if _apply_user_fixture(row=row, fixture=fixture, password_hash=password_hash):
                    updated += 1

            existing[fixture_email] = row
            fixture_users_by_email[fixture_email] = row

        session.flush()

        normalized_legacy_emails = tuple(
            sorted(
                {
                    str(email or "").strip().lower()
                    for email in (remove_legacy_emails or ())
                    if str(email or "").strip()
                }
            )
        )

        for legacy_email in normalized_legacy_emails:
            legacy_user = existing.get(legacy_email)
            if legacy_user is None:
                continue

            replacement_fixture = _fixture_for_role(legacy_user.role)
            replacement_user = fixture_users_by_email[replacement_fixture["email"]]

            migrated_references += _reassign_user_references(
                session=session,
                legacy_user_id=str(legacy_user.id),
                replacement_user_id=str(replacement_user.id),
            )
            session.delete(legacy_user)
            removed += 1

        session.commit()

    return {
        "created": created,
        "updated": updated,
        "removed": removed,
        "migrated_references": migrated_references,
        "total": len(DEFAULT_ACCESS_USER_FIXTURES),
        "emails": [fixture["email"] for fixture in DEFAULT_ACCESS_USER_FIXTURES],
        "removed_emails": list(normalized_legacy_emails),
    }


def ensure_demo_users() -> dict:
    result = sync_default_access_users(remove_legacy_emails=())
    return {
        "created": result["created"],
        "updated": result["updated"],
        "total": result["total"],
        "emails": result["emails"],
    }


def reset_demo_state(*, project_root: Path, include_media: bool = False, include_reports: bool = False) -> dict:
    Session = get_session()

    with Session() as session:
        session.query(IncidentDispatch).delete()
        session.query(IncidentAction).delete()
        session.query(IncidentArtifact).delete()
        session.query(Incident).delete()
        session.query(HealthSnapshot).delete()
        session.query(DemoRequest).delete()
        session.query(User).delete()

        for source in session.scalars(select(StreamSource)).all():
            source.state = "idle" if bool(source.enabled) else "disabled"
            source.restart_count = 0
            source.error_count = 0
            source.last_frame_at = None
            source.last_error = None
            source.degraded = False
            source.hls_manifest_path = None
            source.last_started_at = None
            source.last_stopped_at = None
            source.last_exit_code = None

        for camera in session.scalars(select(Camera)).all():
            camera.health_status = "offline"
            camera.health_summary = {
                "reset_source": "demo_reset",
            }

        session.commit()

    seeded = ensure_demo_users()

    cleared_paths: list[str] = []
    if include_media:
        for relative in ("backend/media/live", "backend/media/uploads", "backend/media/incidents"):
            target = (Path(project_root) / relative).resolve()
            _clear_directory_contents(target=target, root=Path(project_root).resolve())
            cleared_paths.append(relative)

    if include_reports:
        target = (Path(project_root) / "backend" / "reports").resolve()
        _clear_directory_contents(target=target, root=Path(project_root).resolve())
        cleared_paths.append("backend/reports")

    return {
        "incidents_cleared": True,
        "demo_requests_cleared": True,
        "users_seeded": seeded,
        "cleared_paths": cleared_paths,
    }


def _clear_directory_contents(*, target: Path, root: Path) -> None:
    target = target.resolve()
    root = root.resolve()
    target.relative_to(root)
    target.mkdir(parents=True, exist_ok=True)
    for child in target.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink(missing_ok=True)
