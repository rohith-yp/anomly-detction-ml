from __future__ import annotations

import os

from flask import Blueprint, jsonify

from backend.api.common import client_ip, get_string, require_json_object, raise_api_error
from backend.api.security import authenticate_request, require_role
from backend.api.state import flag
from backend.services.demo_service import delete_demo_request, get_demo_requests, save_demo_request, update_demo_request_status
from backend.utils.rate_limit import check_and_record, retry_after_seconds

demo_bp = Blueprint("demo_request_api", __name__)


def _demo_booking_rate_limit() -> tuple[int, int]:
    try:
        limit = max(1, int((os.getenv("DEMO_BOOKING_RATE_LIMIT") or "5").strip()))
    except (TypeError, ValueError):
        limit = 5
    try:
        window = max(1, int((os.getenv("DEMO_BOOKING_RATE_WINDOW_SECONDS") or "3600").strip()))
    except (TypeError, ValueError):
        window = 3600
    return limit, window


@demo_bp.route("/api/demo-bookings", methods=["GET"])
@require_role("admin")
def api_get_demo_bookings():
    return jsonify(get_demo_requests())


@demo_bp.route("/api/demo-bookings", methods=["POST"])
def api_create_demo_booking():
    if flag("protect_demo_booking_create"):
        authenticate_request()
    else:
        # Public (unauthenticated) booking form — throttle per IP so it can't be
        # used to flood the database with junk requests. (Audit fix #11.)
        limit, window = _demo_booking_rate_limit()
        key = f"demo_booking:ip:{client_ip()}"
        if not check_and_record(key, limit=limit, window_seconds=window):
            retry = retry_after_seconds(key, window_seconds=window) or window
            raise_api_error(
                429,
                "demo_booking_rate_limited",
                f"Too many booking requests. Retry after {retry}s.",
                {"retry_after_seconds": retry},
            )

    data = require_json_object()
    payload = {
        "fullName": get_string(data, "fullName", required=True),
        "email": get_string(data, "email", required=True, lowercase=True),
        "phone": get_string(data, "phone", default="", allow_blank=True),
        "organization": get_string(data, "organization", default="", allow_blank=True),
        "role": get_string(data, "role", default="", allow_blank=True),
        "cameras": get_string(data, "cameras", default="", allow_blank=True),
        "message": get_string(data, "message", default="", allow_blank=True),
    }

    new_request = save_demo_request(payload)
    if not new_request:
        raise_api_error(500, "demo_booking_create_failed", "Failed to save request")
    return jsonify(new_request), 201


@demo_bp.route("/api/demo-bookings/<request_id>/status", methods=["PUT"])
@require_role("admin")
def api_update_demo_status(request_id: str):
    data = require_json_object()
    status = get_string(data, "status", required=True, lowercase=True, allowed={"pending", "scheduled", "completed", "cancelled"})
    scheduled_for = get_string(data, "scheduled_for", default="", allow_blank=True) or None

    success = update_demo_request_status(request_id, status, scheduled_for)
    if not success:
        raise_api_error(404, "demo_booking_not_found", "Request not found or update failed")
    return jsonify({"success": True})


@demo_bp.route("/api/demo-bookings/<request_id>", methods=["DELETE"])
@require_role("admin")
def api_delete_demo(request_id: str):
    success = delete_demo_request(request_id)
    if not success:
        raise_api_error(404, "demo_booking_not_found", "Request not found or delete failed")
    return jsonify({"success": True})
