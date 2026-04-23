from __future__ import annotations

import uuid
from datetime import datetime

from flask import Blueprint, current_app, jsonify
from werkzeug.security import check_password_hash

from backend.api.common import ValidationError, get_string, require_json_object, raise_api_error
from backend.api.security import issue_auth_token, require_role
from backend.api.state import flag
from backend.db import User, get_session
from backend.services.user_account_service import ALLOWED_ROLES, create_user_record, validate_password

auth_bp = Blueprint("auth_api", __name__)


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


def _create_user_record(*, email: str, password: str, role: str, name: str, phone: str) -> User:
    return create_user_record(
        email=email,
        password=password,
        role=role,
        name=name,
        phone=phone,
        runtime_mode=_runtime_mode(),
        user_id=str(uuid.uuid4()),
    )


@auth_bp.route("/auth/login", methods=["POST"])
def auth_login():
    data = require_json_object()
    email = get_string(data, "email", required=True, lowercase=True)
    password = get_string(data, "password", required=True)
    role = get_string(data, "role", lowercase=True, default="", allow_blank=True)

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
@require_role("admin")
def get_users():
    Session = get_session()
    with Session() as session:
        users = session.query(User).order_by(User.name.asc()).all()
        return jsonify([user.to_dict() for user in users])


@auth_bp.route("/api/users", methods=["POST"])
@require_role("admin")
def create_user():
    data = require_json_object()
    email = get_string(data, "email", required=True, lowercase=True)
    password = _validate_password(get_string(data, "password", required=True, min_length=6))
    role = get_string(data, "role", default="officer", lowercase=True, allowed=ALLOWED_ROLES)
    name = get_string(data, "name", required=True)
    phone = get_string(data, "phone", default="", allow_blank=True)

    Session = get_session()
    with Session() as session:
        existing_user = session.query(User).filter_by(email=email).first()
        if existing_user:
            raise_api_error(409, "user_exists", "User already exists")

        new_user = _create_user_record(email=email, password=password, role=role, name=name, phone=phone)
        session.add(new_user)
        session.commit()
        return jsonify(new_user.to_dict()), 201
