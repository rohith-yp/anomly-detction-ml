from __future__ import annotations

import uuid

from sqlalchemy import func
from werkzeug.security import generate_password_hash

from backend.db import User, get_session
from backend.runtime_profiles import resolve_runtime_mode

ALLOWED_ROLES = frozenset({"admin", "officer", "security"})
WEAK_PASSWORDS = frozenset(
    {
        "123456",
        "12345678",
        "admin123",
        "changeme",
        "demo123",
        "letmein",
        "officer123",
        "password",
        "password123",
        "qwerty",
        "security123",
        "temp123456",
        "temporary-password",
    }
)


def normalize_runtime_mode(runtime_mode: str | None = None) -> str:
    normalized = str(runtime_mode or resolve_runtime_mode(default="customer_local")).strip().lower()
    return normalized or "customer_local"


def validate_password(password: str, *, runtime_mode: str | None = None) -> str:
    normalized = str(password or "")
    lowered = normalized.strip().lower()
    minimum_length = 6 if normalize_runtime_mode(runtime_mode) == "demo_local" else 12

    if len(normalized) < minimum_length:
        raise ValueError(f"Password must be at least {minimum_length} characters long.")
    if lowered in WEAK_PASSWORDS:
        raise ValueError("Password must not use a default or guessable value.")
    return normalized


def create_user_record(
    *,
    email: str,
    password: str,
    role: str,
    name: str,
    phone: str = "",
    runtime_mode: str | None = None,
    user_id: str | None = None,
) -> User:
    normalized_role = str(role or "").strip().lower()
    if normalized_role not in ALLOWED_ROLES:
        raise ValueError(f"Unsupported role '{role}'.")

    return User(
        id=str(user_id or uuid.uuid4()),
        name=str(name or "").strip(),
        email=str(email or "").strip().lower(),
        password_hash=generate_password_hash(validate_password(password, runtime_mode=runtime_mode)),
        phone=str(phone or "").strip(),
        role=normalized_role,
        status="active",
    )


def ensure_admin_user(
    *,
    email: str,
    password: str,
    name: str,
    phone: str = "",
    runtime_mode: str | None = None,
    update_password: bool = False,
) -> tuple[User, bool, bool]:
    normalized_email = str(email or "").strip().lower()
    normalized_name = str(name or "").strip()
    normalized_phone = str(phone or "").strip()

    if not normalized_email:
        raise ValueError("Email is required.")
    if not normalized_name:
        raise ValueError("Name is required.")

    validated_password = validate_password(password, runtime_mode=runtime_mode)

    Session = get_session()
    with Session() as session:
        user = session.query(User).filter_by(email=normalized_email).first()
        created = False
        updated = False

        if user is None:
            user = create_user_record(
                email=normalized_email,
                password=validated_password,
                role="admin",
                name=normalized_name,
                phone=normalized_phone,
                runtime_mode=runtime_mode,
            )
            session.add(user)
            created = True
            updated = True
        else:
            if user.name != normalized_name:
                user.name = normalized_name
                updated = True
            if (user.phone or "") != normalized_phone:
                user.phone = normalized_phone
                updated = True
            if str(user.role or "").lower() != "admin":
                user.role = "admin"
                updated = True
            if str(user.status or "").lower() != "active":
                user.status = "active"
                updated = True
            if update_password:
                user.password_hash = generate_password_hash(validated_password)
                updated = True

        if created or updated:
            session.commit()
            session.refresh(user)

        return user, created, updated


def get_user_inventory() -> dict[str, int]:
    Session = get_session()
    with Session() as session:
        total_users = int(session.query(User).count())
        admin_users = int(session.query(User).filter(func.lower(User.role) == "admin").count())
        active_admin_users = int(
            session.query(User)
            .filter(func.lower(User.role) == "admin", func.lower(User.status) == "active")
            .count()
        )

    return {
        "total_users": total_users,
        "admin_users": admin_users,
        "active_admin_users": active_admin_users,
    }
