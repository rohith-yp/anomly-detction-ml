from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Iterable

from flask import jsonify, request
from werkzeug.exceptions import HTTPException

from backend.api.logging_context import current_request_id, log_extra


def client_ip() -> str:
    """Best-effort real client IP, resistant to X-Forwarded-For spoofing.

    A trusted proxy appends the address it actually saw to the right of the
    chain, so the trustworthy client IP is N hops from the right, where N =
    TRUSTED_PROXY_COUNT (number of trusted proxies in front of the app):
      0 -> no proxy; socket peer (default, never spoofable)
      1 -> single front proxy (bundled nginx, or a bare ALB)
      2 -> ALB -> nginx -> backend (AWS compose/ECS topology)
    Used for rate-limit keys; falls back to the socket peer when the chain is
    shorter than expected.
    """
    trusted = max(0, int((os.getenv("TRUSTED_PROXY_COUNT") or "0").strip() or "0"))
    if trusted > 0:
        forwarded = request.headers.get("X-Forwarded-For", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= trusted:
            return parts[len(parts) - trusted] or (request.remote_addr or "unknown")
    return request.remote_addr or "unknown"


@dataclass
class ApiError(Exception):
    status_code: int
    code: str
    message: str
    details: dict[str, Any] | list[Any] | None = None

    def __str__(self) -> str:
        return self.message


class ValidationError(ApiError):
    def __init__(self, message: str, details: dict[str, Any] | list[Any] | None = None):
        super().__init__(400, "validation_error", message, details)


def raise_api_error(status_code: int, code: str, message: str, details: dict[str, Any] | list[Any] | None = None):
    raise ApiError(status_code=status_code, code=code, message=message, details=details)


def error_payload(message: str, code: str, details: dict[str, Any] | list[Any] | None = None) -> dict[str, Any]:
    return {
        "ok": False,
        "error": message,
        "message": message,
        "code": code,
        "details": details or {},
        "request_id": current_request_id(),
    }


def register_error_handlers(app, logger) -> None:
    @app.errorhandler(ApiError)
    def _handle_api_error(exc: ApiError):
        level = "warning" if exc.status_code < 500 else "error"
        getattr(logger, level)(
            "api_error status=%s code=%s message=%s",
            exc.status_code,
            exc.code,
            exc.message,
            extra=log_extra(),
        )
        return jsonify(error_payload(exc.message, exc.code, exc.details)), exc.status_code

    @app.errorhandler(HTTPException)
    def _handle_http_exception(exc: HTTPException):
        message = exc.description or exc.name or "Request failed"
        code = exc.name.lower().replace(" ", "_")
        logger.warning(
            "http_error status=%s code=%s message=%s",
            exc.code,
            code,
            message,
            extra=log_extra(),
        )
        return jsonify(error_payload(message, code, None)), exc.code or 500

    @app.errorhandler(Exception)
    def _handle_unexpected_exception(exc: Exception):
        logger.exception("unhandled_exception: %s", exc, extra=log_extra())
        return jsonify(error_payload("Internal server error", "internal_server_error")), 500


def require_json_object(*, required: bool = True) -> dict[str, Any]:
    data = request.get_json(silent=True)
    if data is None:
        if required:
            raise ValidationError(
                "Expected a JSON object body.",
                {"body": "JSON request body is required."},
            )
        return {}
    if not isinstance(data, dict):
        raise ValidationError(
            "Expected a JSON object body.",
            {"body": "JSON payload must be an object."},
        )
    return data


def _normalized_string(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def get_string(
    data: dict[str, Any],
    key: str,
    *,
    required: bool = False,
    allow_blank: bool = False,
    default: str = "",
    allowed: Iterable[str] | None = None,
    lowercase: bool = False,
    min_length: int | None = None,
) -> str:
    raw = data.get(key, default)
    value = _normalized_string(raw)

    if lowercase:
        value = value.lower()

    if required and not value:
        raise ValidationError(
            f"Missing required field: {key}",
            {"field": key, "reason": "required"},
        )

    if value and min_length is not None and len(value) < min_length:
        raise ValidationError(
            f"Field '{key}' is too short.",
            {"field": key, "min_length": min_length},
        )

    if not allow_blank and raw is not None and required is False and raw != default and value == "":
        raise ValidationError(
            f"Field '{key}' must not be blank.",
            {"field": key, "reason": "blank"},
        )

    if value and allowed is not None and value not in set(allowed):
        raise ValidationError(
            f"Field '{key}' has an unsupported value.",
            {"field": key, "allowed": sorted(set(allowed)), "value": value},
        )

    return value


def get_bool(data: dict[str, Any], key: str, *, default: bool | None = None) -> bool | None:
    if key not in data:
        return default
    value = data.get(key)
    if isinstance(value, bool):
        return value
    raise ValidationError(
        f"Field '{key}' must be a boolean.",
        {"field": key, "expected": "boolean"},
    )


def get_int(
    data: dict[str, Any],
    key: str,
    *,
    default: int | None = None,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int | None:
    if key not in data:
        return default
    value = data.get(key)
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValidationError(
            f"Field '{key}' must be an integer.",
            {"field": key, "expected": "integer"},
        ) from None

    if minimum is not None and parsed < minimum:
        raise ValidationError(
            f"Field '{key}' must be at least {minimum}.",
            {"field": key, "minimum": minimum},
        )
    if maximum is not None and parsed > maximum:
        raise ValidationError(
            f"Field '{key}' must be at most {maximum}.",
            {"field": key, "maximum": maximum},
    )
    return parsed


def get_float(
    data: dict[str, Any],
    key: str,
    *,
    default: float | None = None,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    if key not in data:
        return default
    value = data.get(key)
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        raise ValidationError(
            f"Field '{key}' must be a number.",
            {"field": key, "expected": "number"},
        ) from None

    if minimum is not None and parsed < minimum:
        raise ValidationError(
            f"Field '{key}' must be at least {minimum}.",
            {"field": key, "minimum": minimum},
        )
    if maximum is not None and parsed > maximum:
        raise ValidationError(
            f"Field '{key}' must be at most {maximum}.",
            {"field": key, "maximum": maximum},
        )
    return parsed
