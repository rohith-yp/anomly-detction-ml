from __future__ import annotations

import os
import uuid
from datetime import datetime

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import or_, select
from werkzeug.security import check_password_hash, generate_password_hash

from backend.api.common import (
    ValidationError,
    client_ip,
    get_string,
    require_json_object,
    raise_api_error,
)
from backend.utils.rate_limit import check_and_record, retry_after_seconds
from backend.api.security import (
    current_user_id,
    current_user_role,
    issue_auth_token,
    require_auth,
    require_role,
)
from backend.api.state import flag
from backend.db import (
    Camera,
    Incident,
    IncidentAction,
    IncidentDispatch,
    OfficerCameraAccess,
    User,
    get_session,
)
from backend.services.user_account_service import (
    ALLOWED_ROLES,
    create_user_record,
    validate_password,
)

auth_bp = Blueprint("auth_api", __name__)


def _client_ip() -> str:
    # Spoofing-resistant client IP shared with the rest of the API. See
    # backend.api.common.client_ip and the TRUSTED_PROXY_COUNT env var.
    return client_ip()


def _login_rate_limit_settings() -> tuple[int, int]:
    """How many login attempts in what window. Overridable via env for tuning."""
    try:
        limit = max(1, int((os.getenv("AUTH_LOGIN_RATE_LIMIT") or "10").strip()))
    except (TypeError, ValueError):
        limit = 10
    try:
        window = max(1, int((os.getenv("AUTH_LOGIN_RATE_WINDOW_SECONDS") or "60").strip()))
    except (TypeError, ValueError):
        window = 60
    return limit, window


def _enforce_login_rate_limit(email: str) -> None:
    limit, window = _login_rate_limit_settings()
    ip = _client_ip()
    # Per-IP guard catches credential-stuffing across many emails from one
    # source; per-email guard catches focused attacks on a single account
    # from a botnet of IPs. Either trip is enough to refuse.
    keys = (f"login:ip:{ip}", f"login:email:{(email or '').strip().lower()}")
    for key in keys:
        if not check_and_record(key, limit=limit, window_seconds=window):
            retry = retry_after_seconds(key, window_seconds=window) or window
            raise_api_error(
                429,
                "login_rate_limited",
                f"Too many login attempts. Retry after {retry}s.",
                {"retry_after_seconds": retry},
            )


def _runtime_mode() -> str:
    return str(current_app.config.get("VIGIL_RUNTIME_MODE", "customer_local")).lower()


def _validate_password(password: str) -> str:
    try:
        return validate_password(password, runtime_mode=_runtime_mode())
    except ValueError as exc:
        message = str(exc)
        details = {"field": "password"}
        if "at least" in message:
            details["min_length"] = 6 if _runtime_mode() == "demo_local" else 12
        if "guessable value" in message:
            details["reason"] = "weak_password"
        raise ValidationError(message, details) from exc


def _create_user_record(
    *,
    email: str,
    password: str,
    role: str,
    name: str,
    phone: str,
    manager_user_id: str | None = None,
) -> User:
    user = create_user_record(
        email=email,
        password=password,
        role=role,
        name=name,
        phone=phone,
        runtime_mode=_runtime_mode(),
        user_id=str(uuid.uuid4()),
    )
    user.manager_user_id = manager_user_id or None
    return user


def _user_dict(session, user: User) -> dict:
    payload = user.to_dict()
    if user.manager_user_id and not payload.get("manager_name"):
        mgr = session.get(User, user.manager_user_id)
        if mgr:
            payload["manager_name"] = mgr.name
    return payload


def _resolve_manager(session, manager_user_id: str | None, *, role: str) -> str | None:
    if not manager_user_id:
        return None
    if role != "security":
        raise ValidationError(
            "Only security users can be assigned a manager.",
            {"field": "manager_user_id", "reason": "role_mismatch"},
        )
    manager = session.get(User, manager_user_id)
    if not manager:
        raise_api_error(404, "manager_not_found", "Manager user not found")
    if str(manager.role).lower() not in ("admin", "officer"):
        raise ValidationError(
            "Manager must be an admin or officer.",
            {"field": "manager_user_id", "reason": "invalid_role"},
        )
    return manager.id


@auth_bp.route("/auth/login", methods=["POST"])
def auth_login():
    data = require_json_object()
    email = get_string(data, "email", required=True, lowercase=True)
    password = get_string(data, "password", required=True)
    role = get_string(data, "role", lowercase=True, default="", allow_blank=True)

    _enforce_login_rate_limit(email)

    if role and role not in ALLOWED_ROLES:
        raise ValidationError(
            "Field 'role' has an unsupported value.",
            {"field": "role", "allowed": sorted(ALLOWED_ROLES)},
        )

    Session = get_session()
    with Session() as session:
        user = session.query(User).filter_by(email=email).first()
        if not user or not check_password_hash(user.password_hash, password):
            raise_api_error(401, "invalid_credentials", "Invalid credentials")
        if role and str(user.role).lower() != role:
            raise_api_error(403, "forbidden_role", f"You are not authorized to login as {role}")

        user.last_login = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        session.commit()
        token = issue_auth_token(user)
        return jsonify(
            {
                "token": token,
                "role": str(user.role).lower(),
                "user": user.name,
                "user_id": user.id,
                "expires_in": current_app.config["AUTH_TOKEN_TTL_SECONDS"],
            }
        )


@auth_bp.route("/auth/register", methods=["POST"])
def auth_register():
    if not flag("demo_auth_enabled"):
        raise_api_error(403, "demo_auth_disabled", "Demo authentication is disabled")
    if not flag("allow_self_register"):
        raise_api_error(403, "self_register_disabled", "Self registration is disabled")

    data = require_json_object()
    email = get_string(data, "email", required=True, lowercase=True)
    password = _validate_password(get_string(data, "password", required=True, min_length=6))
    role = get_string(data, "role", default="officer", lowercase=True, allowed=ALLOWED_ROLES)
    name = get_string(data, "name", required=True)
    phone = get_string(data, "phone", default="", allow_blank=True)

    if role == "admin":
        raise_api_error(403, "admin_signup_forbidden", "Admin role cannot be created via public signup")

    Session = get_session()
    with Session() as session:
        existing_user = session.query(User).filter_by(email=email).first()
        if existing_user:
            raise_api_error(409, "user_exists", "User already exists")

        new_user = _create_user_record(email=email, password=password, role=role, name=name, phone=phone)
        session.add(new_user)
        session.commit()
        return jsonify({"success": True, "email": email, "role": role, "name": name})


@auth_bp.route("/api/users", methods=["GET"])
@require_auth
def get_users():
    actor_role = current_user_role()
    actor_id = current_user_id()

    Session = get_session()
    with Session() as session:
        query = select(User)
        if actor_role == "admin":
            pass
        elif actor_role == "officer":
            query = query.where(
                or_(
                    User.id == actor_id,
                    User.manager_user_id == actor_id,
                )
            )
        else:
            query = query.where(User.id == actor_id)

        users = session.scalars(query.order_by(User.name.asc())).unique().all()
        return jsonify([_user_dict(session, user) for user in users])


@auth_bp.route("/api/users", methods=["POST"])
@require_auth
def create_user():
    actor_role = current_user_role()
    actor_id = current_user_id()
    data = require_json_object()
    email = get_string(data, "email", required=True, lowercase=True)
    password = _validate_password(get_string(data, "password", required=True, min_length=6))
    role = get_string(data, "role", default="officer", lowercase=True, allowed=ALLOWED_ROLES)
    name = get_string(data, "name", required=True)
    phone = get_string(data, "phone", default="", allow_blank=True)
    manager_user_id = (
        get_string(data, "manager_user_id", default="", allow_blank=True) or None
    )

    if actor_role == "officer":
        if role != "security":
            raise_api_error(
                403,
                "forbidden_role_create",
                "Officers can only create security users.",
            )
        manager_user_id = actor_id
    elif actor_role != "admin":
        raise_api_error(403, "forbidden", "Forbidden")

    Session = get_session()
    with Session() as session:
        existing_user = session.query(User).filter_by(email=email).first()
        if existing_user:
            raise_api_error(409, "user_exists", "User already exists")

        resolved_manager = _resolve_manager(session, manager_user_id, role=role)

        new_user = _create_user_record(
            email=email,
            password=password,
            role=role,
            name=name,
            phone=phone,
            manager_user_id=resolved_manager,
        )
        session.add(new_user)
        session.commit()
        session.refresh(new_user)
        return jsonify(_user_dict(session, new_user)), 201


@auth_bp.route("/api/users/<user_id>", methods=["PATCH", "PUT"])
@require_auth
def update_user(user_id: str):
    actor_role = current_user_role()
    actor_id = current_user_id()
    data = require_json_object(required=False)

    Session = get_session()
    with Session() as session:
        target = session.get(User, user_id)
        if not target:
            raise_api_error(404, "user_not_found", "User not found")

        target_role = str(target.role).lower()
        is_self = target.id == actor_id

        if actor_role == "admin":
            pass
        elif actor_role == "officer":
            if not is_self and not (
                target.manager_user_id == actor_id and target_role == "security"
            ):
                raise_api_error(403, "forbidden", "Forbidden")
        else:
            if not is_self:
                raise_api_error(403, "forbidden", "Forbidden")

        if "name" in data:
            target.name = get_string(data, "name", required=True)
        if "email" in data:
            new_email = get_string(data, "email", required=True, lowercase=True)
            if new_email != target.email:
                conflict = session.query(User).filter_by(email=new_email).first()
                if conflict and conflict.id != target.id:
                    raise_api_error(409, "user_exists", "Another user already uses that email")
                target.email = new_email
        if "phone" in data:
            target.phone = get_string(data, "phone", default="", allow_blank=True)
        if "status" in data:
            if actor_role != "admin":
                raise_api_error(403, "forbidden_field_status", "Only admin can change status")
            new_status = get_string(
                data,
                "status",
                lowercase=True,
                allowed={"active", "inactive", "suspended"},
                default=target.status,
            ) or target.status
            if new_status != target.status:
                target.status = new_status
                # Revoke outstanding tokens so a suspended/deactivated account
                # cannot keep using a token issued before the change.
                target.token_version = (target.token_version or 0) + 1

        if "role" in data:
            if actor_role != "admin":
                raise_api_error(403, "forbidden_field_role", "Only admin can change role")
            new_role = get_string(data, "role", lowercase=True, allowed=ALLOWED_ROLES)
            if target.id == actor_id and new_role != "admin":
                raise_api_error(
                    400,
                    "self_role_downgrade",
                    "You cannot downgrade your own admin role.",
                )
            if new_role != target.role:
                # Revoke tokens carrying the old role so a privilege change
                # (especially a downgrade) takes effect immediately.
                target.token_version = (target.token_version or 0) + 1
            if new_role != "security":
                target.manager_user_id = None
            target.role = new_role

        if "manager_user_id" in data:
            raw_manager = data.get("manager_user_id")
            if raw_manager in (None, ""):
                new_manager_id = None
            else:
                new_manager_id = str(raw_manager).strip() or None

            if actor_role == "officer":
                if not new_manager_id or new_manager_id != actor_id:
                    raise_api_error(
                        403,
                        "forbidden_field_manager",
                        "Officers can only manage their own security users.",
                    )
            elif actor_role != "admin":
                raise_api_error(403, "forbidden_field_manager", "Forbidden")

            target.manager_user_id = _resolve_manager(
                session,
                new_manager_id,
                role=str(target.role).lower(),
            )

        if "password" in data:
            raw_password = data.get("password")
            if raw_password:
                target.password_hash = generate_password_hash(_validate_password(str(raw_password)))
                # Revoke every other session on password change.
                target.token_version = (target.token_version or 0) + 1

        session.commit()
        session.refresh(target)
        return jsonify(_user_dict(session, target))


@auth_bp.route("/api/users/<user_id>", methods=["DELETE"])
@require_auth
def delete_user(user_id: str):
    actor_role = current_user_role()
    actor_id = current_user_id()

    if user_id == actor_id:
        raise_api_error(400, "cannot_delete_self", "You cannot delete your own account.")

    Session = get_session()
    with Session() as session:
        target = session.get(User, user_id)
        if not target:
            raise_api_error(404, "user_not_found", "User not found")

        target_role = str(target.role).lower()

        if actor_role == "admin":
            if target_role == "admin":
                remaining_admins = session.scalar(
                    select(User).where(User.role == "admin").where(User.id != target.id)
                )
                if not remaining_admins:
                    raise_api_error(
                        400,
                        "last_admin",
                        "Cannot delete the last admin account.",
                    )
        elif actor_role == "officer":
            if not (target.manager_user_id == actor_id and target_role == "security"):
                raise_api_error(403, "forbidden", "Forbidden")
        else:
            raise_api_error(403, "forbidden", "Forbidden")

        # Detach subordinates so the parent delete doesn't fail on FK.
        session.query(User).filter(User.manager_user_id == target.id).update(
            {User.manager_user_id: None}, synchronize_session=False
        )

        # NOT NULL FKs to users.id must be removed, not nulled.
        session.query(IncidentDispatch).filter(
            IncidentDispatch.user_id == target.id
        ).delete(synchronize_session=False)
        session.query(OfficerCameraAccess).filter(
            OfficerCameraAccess.user_id == target.id
        ).delete(synchronize_session=False)

        # Nullable FKs: detach so audit history is preserved without the user.
        session.query(IncidentDispatch).filter(
            IncidentDispatch.dispatched_by_id == target.id
        ).update({IncidentDispatch.dispatched_by_id: None}, synchronize_session=False)
        session.query(OfficerCameraAccess).filter(
            OfficerCameraAccess.granted_by_id == target.id
        ).update({OfficerCameraAccess.granted_by_id: None}, synchronize_session=False)
        session.query(IncidentAction).filter(
            IncidentAction.actor_user_id == target.id
        ).update({IncidentAction.actor_user_id: None}, synchronize_session=False)
        session.query(IncidentAction).filter(
            IncidentAction.target_user_id == target.id
        ).update({IncidentAction.target_user_id: None}, synchronize_session=False)
        session.query(Camera).filter(Camera.owner_user_id == target.id).update(
            {Camera.owner_user_id: None}, synchronize_session=False
        )
        for column in (
            Incident.ack_by_id,
            Incident.assigned_security_id,
            Incident.resolved_by_id,
            Incident.rejected_by_id,
        ):
            session.query(Incident).filter(column == target.id).update(
                {column: None}, synchronize_session=False
            )

        session.delete(target)
        session.commit()
        return jsonify({"ok": True, "id": user_id})


@auth_bp.route("/api/users/managers", methods=["GET"])
@require_role("admin", "officer")
def list_eligible_managers():
    Session = get_session()
    with Session() as session:
        managers = session.scalars(
            select(User).where(User.role.in_(("admin", "officer"))).order_by(User.name.asc())
        ).unique().all()
        return jsonify(
            [
                {
                    "id": m.id,
                    "name": m.name,
                    "email": m.email,
                    "role": str(m.role).capitalize(),
                }
                for m in managers
            ]
        )
