from __future__ import annotations

import logging
import time
import uuid

from flask import g, has_request_context, request


_CONTEXT_FIELDS = (
    "request_id",
    "camera_id",
    "source_id",
    "incident_id",
    "model_id",
    "user_id",
)


class _ContextFormatter(logging.Formatter):
    def format(self, record):
        for field in _CONTEXT_FIELDS:
            if not hasattr(record, field):
                setattr(record, field, "-")
        return super().format(record)


def configure_logging() -> logging.Logger:
    root = logging.getLogger()
    if not getattr(root, "_vigil_context_logging", False):
        if not root.handlers:
            root.addHandler(logging.StreamHandler())
        formatter = _ContextFormatter(
            "[%(asctime)s] %(levelname)s request_id=%(request_id)s "
            "camera_id=%(camera_id)s source_id=%(source_id)s "
            "incident_id=%(incident_id)s model_id=%(model_id)s user_id=%(user_id)s "
            "%(name)s: %(message)s"
        )
        for handler in root.handlers:
            handler.setFormatter(formatter)
        root.setLevel(logging.INFO)
        root._vigil_context_logging = True
    return logging.getLogger("vigil")


def _default_context() -> dict[str, str]:
    return {field: "-" for field in _CONTEXT_FIELDS}


def begin_request_context() -> None:
    context = _default_context()
    context["request_id"] = request.headers.get("X-Request-ID", uuid.uuid4().hex[:12])
    g.request_context = context
    g.request_started_at = time.perf_counter()


def bind_log_context(**values: object) -> None:
    if not has_request_context():
        return
    context = getattr(g, "request_context", _default_context())
    for key, value in values.items():
        if key not in context:
            continue
        if value is None:
            continue
        text = str(value).strip()
        if text:
            context[key] = text
    g.request_context = context


def log_extra(**overrides: object) -> dict[str, str]:
    context = _default_context()
    if has_request_context():
        context.update(getattr(g, "request_context", {}))
    for key, value in overrides.items():
        if key not in context or value is None:
            continue
        text = str(value).strip()
        if text:
            context[key] = text
    return context


def current_request_id() -> str:
    if has_request_context():
        context = getattr(g, "request_context", {})
        request_id = context.get("request_id")
        if request_id:
            return str(request_id)
    return "-"


def request_elapsed_ms() -> float:
    if not has_request_context():
        return 0.0
    started = getattr(g, "request_started_at", None)
    if started is None:
        return 0.0
    return round((time.perf_counter() - float(started)) * 1000.0, 1)
