from __future__ import annotations

from flask import Blueprint, jsonify, request, send_from_directory

from backend.api.common import get_string, require_json_object, raise_api_error
from backend.api.security import current_user_id, current_user_name, current_user_role, require_auth, require_role
from backend.api.state import report_service

report_bp = Blueprint("report_api", __name__)


@report_bp.route("/api/reports/save", methods=["POST"])
@require_role("admin", "officer")
def save_report():
    data = require_json_object()
    report_name = get_string(data, "name", default="Untitled Report", allow_blank=False)
    report_type = get_string(
        data,
        "type",
        default="incidents",
        lowercase=True,
        allowed={"incidents", "analytics", "cameras", "fire"},
    )
    report_format = get_string(
        data,
        "format",
        default="pdf",
        lowercase=True,
        allowed={"pdf", "csv", "xls", "json"},
    )
    requested_options = data.get("data", {})
    if requested_options is None:
        requested_options = {}
    if not isinstance(requested_options, dict):
        raise_api_error(400, "invalid_report_options", "Field 'data' must be an object")
    payload = report_service().save_report(
        name=report_name,
        report_type=report_type,
        report_format=report_format,
        options=requested_options,
        generated_by={
            "id": current_user_id(),
            "name": current_user_name(),
            "role": current_user_role(),
        },
    )
    return jsonify(payload), 201


@report_bp.route("/api/reports", methods=["GET"])
@require_auth
def get_reports():
    report_type = request.args.get("type")
    return jsonify(report_service().list_reports(report_type=report_type))


@report_bp.route("/api/reports/<report_id>", methods=["GET"])
@require_auth
def download_report(report_id: str):
    report = report_service().load_report(report_id)
    if not report:
        raise_api_error(404, "report_not_found", "Report not found")
    return jsonify(report)


@report_bp.route("/api/reports/<report_id>", methods=["DELETE"])
@require_role("admin", "officer")
def delete_report(report_id: str):
    deleted = report_service().delete_report(report_id)
    if not deleted:
        raise_api_error(404, "report_not_found", "Report not found")
    return jsonify({"ok": True, "report_id": report_id})


@report_bp.route("/api/reports/<report_id>/download", methods=["GET"])
@require_auth
def download_report_file(report_id: str):
    resolved = report_service().resolve_download(report_id)
    if not resolved:
        raise_api_error(404, "report_not_found", "Report not found")
    export_file, download_name, _mime_type = resolved
    return send_from_directory(
        str(export_file.parent),
        export_file.name,
        as_attachment=True,
        download_name=download_name,
    )
