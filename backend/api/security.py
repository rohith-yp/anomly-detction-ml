from __future__ import annotations

from functools import wraps

from flask import current_app, g, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from backend.api.common import raise_api_error
from backend.api.logging_context import bind_log_context


def _auth_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="vigil-auth")


def serialize_user_payload(user) -> dict:
    return {
        "id": getattr(user, "id", ""),
        "email": getattr(user, "email", ""),
        "name": getattr(user, "name", ""),
        "role": str(getattr(user, "role", "officer")).lower(),
        "status": getattr(user, "status", "active"),
        # Token revocation marker. A token is only honored while it matches the
        # user's current token_version; bumping that column (suspend, role/
        # password change, logout-all) invalidates every outstanding token.
        "tv": int(getattr(user, "token_version", 0) or 0),
    }


def issue_auth_token(user) -> str:
    return _auth_serializer().dumps(serialize_user_payload(user))


def verify_auth_token(token: str | None):
    if not token:
        return None
    try:
        payload = _auth_serializer().loads(
            token,
            max_age=current_app.config["AUTH_TOKEN_TTL_SECONDS"],
        )
    except (BadSignature, SignatureExpired):
        return None
    return payload if isinstance(payload, dict) else None


def extract_bearer_token() -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header.split(" ", 1)[1].strip()
    return request.args.get("token") or None


def resolve_live_user(payload: dict) -> dict | None:
    """Re-validate a (signature-valid) token payload against the live user row.

    Returns a payload refreshed from the database, or ``None`` when the account
    no longer exists, is not active, or the token has been revoked (its embedded
    ``tv`` no longer matches ``users.token_version``). This is what makes
    suspend/delete/role-change/password-change/logout-all take effect
    immediately instead of waiting out the token TTL.
    """
    user_id = str(payload.get("id") or "")
    if not user_id:
        return None
    # Imported lazily to avoid any import-time coupling to the DB layer.
    from backend.db import User, get_session

    Session = get_session()
    try:
        with Session() as session:
            user = session.get(User, user_id)
            if user is None:
                return None
            if str(getattr(user, "status", "")).lower() != "active":
                return None
            if int(getattr(user, "token_version", 0) or 0) != int(payload.get("tv", 0) or 0):
                return None
            # Refresh role/status/name from the live record so changes apply
            # without forcing a re-login for fields that don't revoke the token.
            return {
                **payload,
                "role": str(user.role).lower(),
                "status": user.status,
                "name": user.name,
            }
    except Exception:
        # Never fail-open: if the live check cannot run, deny.
        return None


def authenticate_request(required_roles: set[str] | None = None) -> dict:
    if getattr(g, "current_user", None):
        payload = g.current_user
    else:
        token = extract_bearer_token()
        payload = verify_auth_token(token)
        if not payload:
            raise_api_error(401, "authentication_required", "Authentication required")
        payload = resolve_live_user(payload)
        if not payload:
            raise_api_error(401, "authentication_required", "Authentication required")
        g.current_user = payload

    bind_log_context(user_id=payload.get("id"))

    if required_roles:
        role = str(payload.get("role", "")).lower()
        if role not in required_roles:
            raise_api_error(403, "forbidden", "Forbidden")

    return payload


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        authenticate_request()
        return fn(*args, **kwargs)

    return wrapper


def require_role(*roles: str):
    allowed = {str(role).lower() for role in roles}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            authenticate_request(allowed)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def current_user_id() -> str:
    user = getattr(g, "current_user", None)
    if not user or not isinstance(user, dict):
        return ""
    return str(user.get("id", ""))


def current_user_name() -> str:
    user = getattr(g, "current_user", None)
    if not user or not isinstance(user, dict):
        return ""
    return str(user.get("name", ""))


def current_user_role() -> str:
    user = getattr(g, "current_user", None)
    if not user or not isinstance(user, dict):
        return ""
    return str(user.get("role", "")).lower()
