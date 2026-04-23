from __future__ import annotations

from flask import Blueprint, jsonify

from backend.api.common import get_bool, get_float, require_json_object, raise_api_error
from backend.api.logging_context import bind_log_context
from backend.api.security import require_auth, require_role
from backend.api.state import model_registry_service

model_bp = Blueprint("model_api", __name__)


@model_bp.route("/api/models", methods=["GET"])
@require_auth
def list_models():
    return jsonify(model_registry_service().list_models())


@model_bp.route("/api/models/<model_id>", methods=["PATCH"])
@require_role("admin")
def update_model(model_id: str):
    data = require_json_object()
    update_kwargs = {}
    if "enabled" in data:
        update_kwargs["enabled"] = get_bool(data, "enabled", default=None)
    if "threshold" in data:
        update_kwargs["threshold"] = get_float(data, "threshold", default=None, minimum=0.0, maximum=1.0)

    if not update_kwargs:
        raise_api_error(
            400,
            "missing_model_update_fields",
            "Provide at least one mutable field such as 'enabled' or 'threshold'.",
        )

    bind_log_context(model_id=model_id)
    try:
        payload = model_registry_service().update_model(model_id, **update_kwargs)
    except KeyError:
        raise_api_error(404, "model_not_found", "Model not found")
    return jsonify(payload)


@model_bp.route("/api/retrain", methods=["POST"])
@require_role("admin")
def api_retrain():
    require_json_object(required=False)
    raise_api_error(
        501,
        "retrain_unsupported",
        (
            "Retraining is not available in the pilot runtime. "
            "Export detector artifacts externally and register them through the model registry instead."
        ),
    )
