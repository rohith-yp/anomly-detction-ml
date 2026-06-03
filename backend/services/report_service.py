from __future__ import annotations

import csv
import json
import uuid
from datetime import datetime, timedelta
from html import escape as html_escape
from pathlib import Path

from sqlalchemy import func

from backend.config import REPORTS_ROOT
from backend.db import DemoRequest, Incident, User, get_session

try:
    import pdfkit  # noqa: F401
except ImportError:
    pdfkit = None

SUPPORTED_REPORT_TYPES = {"incidents", "analytics", "cameras", "fire"}
SUPPORTED_REPORT_FORMATS = {"pdf", "csv", "xls", "json"}


class ReportService:
    def __init__(self, *, project_root: Path, reports_dir: Path | None = None):
        self.project_root = Path(project_root)
        # Defaults to config.REPORTS_ROOT (env-overridable via VIGIL_REPORTS_ROOT)
        # so production can place reports on durable storage; unchanged for dev.
        self.reports_dir = Path(reports_dir) if reports_dir is not None else REPORTS_ROOT

    def _display_path(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.project_root))
        except ValueError:
            return str(path)

    def _range_start(self, date_range_key: str):
        now = datetime.utcnow()
        key = (date_range_key or "").strip().lower()
        if key == "today":
            return now.replace(hour=0, minute=0, second=0, microsecond=0)
        if key == "yesterday":
            return now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
        if key == "7days":
            return now - timedelta(days=7)
        if key == "30days":
            return now - timedelta(days=30)
        if key == "this_month":
            return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if key == "last_month":
            first_this_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            return (first_this_month - timedelta(days=1)).replace(day=1)
        return None

    @staticmethod
    def _type_counts(incidents: list[Incident]) -> dict[str, int]:
        tracked_types = ("violence", "crash", "fire")
        counts = {
            event_type: sum(1 for incident in incidents if incident.type == event_type)
            for event_type in tracked_types
        }
        counts["other"] = sum(
            1 for incident in incidents if incident.type not in set(tracked_types)
        )
        return counts

    def build_report_data(self, report_type: str, options: dict) -> dict:
        date_range = (options.get("dateRange") or "").strip().lower()
        range_start = self._range_start(date_range)
        range_start_ts = range_start.timestamp() if range_start else None
        include_raw = bool(options.get("includeRawData", False))
        incident_only_report_type = "fire" if report_type == "fire" else None

        Session = get_session()
        with Session() as session:
            incident_query = session.query(Incident)
            if range_start_ts is not None:
                incident_query = incident_query.filter(Incident.timestamp >= range_start_ts)
            if incident_only_report_type:
                incident_query = incident_query.filter(Incident.type == incident_only_report_type)

            incidents = incident_query.order_by(Incident.timestamp.desc()).all()

            total = len(incidents)
            active = sum(
                1
                for incident in incidents
                if incident.status in {"detected", "active", "acknowledged", "dispatched"}
            )
            resolved = sum(1 for incident in incidents if incident.status == "resolved")

            type_counts = self._type_counts(incidents)

            camera_counts: dict[str, int] = {}
            for incident in incidents:
                camera_counts[incident.camera_id] = camera_counts.get(incident.camera_id, 0) + 1
            cameras_sorted = sorted(camera_counts.items(), key=lambda item: item[1], reverse=True)

            users_total = session.query(func.count(User.id)).scalar() or 0
            demo_total = session.query(func.count(DemoRequest.id)).scalar() or 0
            demo_pending = session.query(func.count(DemoRequest.id)).filter(DemoRequest.status == "pending").scalar() or 0
            demo_scheduled = session.query(func.count(DemoRequest.id)).filter(DemoRequest.status == "scheduled").scalar() or 0
            demo_completed = session.query(func.count(DemoRequest.id)).filter(DemoRequest.status == "completed").scalar() or 0

        payload = {
            "source": "database",
            "reportType": report_type,
            "dateRange": date_range or "all",
            "generatedAt": datetime.utcnow().isoformat(),
            "statistics": {
                "total": total,
                "active": active,
                "resolved": resolved,
                "byType": type_counts,
            },
            "summary": {
                "usersTotal": users_total,
                "demoRequests": {
                    "total": demo_total,
                    "pending": demo_pending,
                    "scheduled": demo_scheduled,
                    "completed": demo_completed,
                },
                "camerasMonitored": len(camera_counts),
            },
            "cameraStats": {
                "totalCameras": len(camera_counts),
                "topCameras": [{"cameraId": cid, "incidents": count} for cid, count in cameras_sorted[:10]],
            },
            "options": {
                "includeCharts": bool(options.get("includeCharts", True)),
                "includeRawData": include_raw,
                "tab": options.get("tab"),
                "role": options.get("role"),
            },
        }

        if report_type in {"incidents", "fire"}:
            payload["incidents"] = [incident.to_dict() for incident in incidents[:200]]
        elif report_type == "analytics":
            payload["analytics"] = {
                "incidentTrendPoints": len(incidents),
                "distribution": type_counts,
            }
        elif report_type == "cameras":
            payload["cameras"] = [{"cameraId": cid, "incidents": count} for cid, count in cameras_sorted]
        else:
            payload["incidentsPreview"] = [incident.to_dict() for incident in incidents[:20]]

        if include_raw:
            payload["raw"] = {
                "incidents": [incident.to_dict() for incident in incidents[:500]],
            }

        return payload

    def save_report(
        self,
        *,
        name: str,
        report_type: str,
        report_format: str,
        options: dict,
        generated_by: dict | None = None,
    ) -> dict:
        normalized_type = (report_type or "").strip().lower()
        normalized_format = (report_format or "").strip().lower()
        if normalized_type not in SUPPORTED_REPORT_TYPES:
            raise ValueError(f"Unsupported report type: {report_type}")
        if normalized_format not in SUPPORTED_REPORT_FORMATS:
            raise ValueError(f"Unsupported report format: {report_format}")

        report_data = self.build_report_data(report_type, options)
        report_id = f"RPT-{datetime.now().strftime('%Y-%m-%d-%H%M%S')}-{str(uuid.uuid4())[:8]}"
        report_dir = self.reports_dir / report_type
        report_dir.mkdir(parents=True, exist_ok=True)
        generated_by_payload = self._normalize_generated_by(generated_by)

        report_metadata = {
            "id": report_id,
            "name": name,
            "type": report_type,
            "format": report_format.upper(),
            "generated_date": datetime.now().isoformat(),
            "generated_by_id": generated_by_payload["id"],
            "generated_by_name": generated_by_payload["name"],
            "generated_by_role": generated_by_payload["role"],
            "data": report_data,
        }

        json_file = report_dir / f"{report_id}.json"
        json_file.write_text(json.dumps(report_metadata, indent=2, ensure_ascii=False), encoding="utf-8")

        export_extension = report_format if report_format in {"pdf", "csv", "xls"} else "json"
        export_file = report_dir / f"{report_id}.{export_extension}"
        self._build_export_file(report_metadata, export_extension, export_file)

        size_bytes = export_file.stat().st_size
        size_kb = size_bytes / 1024
        size_str = f"{size_kb:.1f} KB" if size_kb < 1024 else f"{size_kb / 1024:.1f} MB"

        return {
            "success": True,
            "report_id": report_id,
            "file_path": self._display_path(export_file),
            "json_path": self._display_path(json_file),
            "format": report_metadata["format"],
            "size": size_str,
            "generated_by_id": generated_by_payload["id"],
            "generated_by_name": generated_by_payload["name"],
            "generated_by_role": generated_by_payload["role"],
            "message": "Report saved successfully",
        }

    def list_reports(self, *, report_type: str | None = None) -> list[dict]:
        all_reports = []
        if not self.reports_dir.exists():
            return all_reports

        for type_dir in self.reports_dir.iterdir():
            if not type_dir.is_dir():
                continue
            if report_type and type_dir.name != report_type:
                continue
            for report_file in type_dir.glob("*.json"):
                try:
                    report_data = json.loads(report_file.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if not self._is_supported_report_metadata(report_data):
                    continue

                file_size = report_file.stat().st_size
                size_kb = file_size / 1024
                size_str = f"{size_kb:.1f} KB" if size_kb < 1024 else f"{size_kb / 1024:.1f} MB"
                payload_data = report_data.get("data") if isinstance(report_data.get("data"), dict) else {}
                stats = payload_data.get("statistics") if isinstance(payload_data.get("statistics"), dict) else {}
                all_reports.append(
                    {
                        "id": report_data.get("id"),
                        "name": report_data.get("name"),
                        "type": report_data.get("type"),
                        "format": report_data.get("format"),
                        "generated_date": report_data.get("generated_date"),
                        "generated_by_id": report_data.get("generated_by_id"),
                        "generated_by_name": report_data.get("generated_by_name") or "System",
                        "generated_by_role": report_data.get("generated_by_role") or "system",
                        "size": size_str,
                        "status": "completed",
                        "incidents_count": int(stats.get("total") or len((payload_data or {}).get("incidents") or [])),
                        "cameras_count": int(((payload_data or {}).get("cameraStats") or {}).get("totalCameras") or 0),
                    }
                )

        all_reports.sort(key=lambda item: item.get("generated_date", ""), reverse=True)
        return all_reports

    def load_report(self, report_id: str) -> dict | None:
        candidate = self._find_report_json(report_id)
        if not candidate:
            return None
        report_data = json.loads(candidate.read_text(encoding="utf-8"))
        if not self._is_supported_report_metadata(report_data):
            return None
        return report_data

    def delete_report(self, report_id: str) -> bool:
        report_json = self._find_report_json(report_id)
        if not report_json:
            return False

        deleted = False
        for candidate in report_json.parent.glob(f"{report_id}.*"):
            if candidate.is_file():
                candidate.unlink(missing_ok=True)
                deleted = True
        return deleted

    def resolve_download(self, report_id: str) -> tuple[Path, str, str] | None:
        report_json = self._find_report_json(report_id)
        if not report_json:
            return None

        report_data = json.loads(report_json.read_text(encoding="utf-8"))
        if not self._is_supported_report_metadata(report_data):
            return None
        report_format = str(report_data.get("format", "JSON")).strip().lower()
        ext_map = {
            "pdf": ("pdf", "application/pdf"),
            "csv": ("csv", "text/csv; charset=utf-8"),
            "xls": ("xls", "application/vnd.ms-excel"),
            "json": ("json", "application/json"),
        }
        export_ext, mime_type = ext_map.get(report_format, ("json", "application/json"))
        export_file = report_json.parent / f"{report_id}.{export_ext}"
        if not export_file.exists():
            export_file = report_json
            export_ext = "json"
            mime_type = "application/json"
        return export_file, f"{report_id}.{export_ext}", mime_type

    def search_reports(self, query: str = "", report_type: str | None = None) -> list[dict]:
        results = []
        normalized_query = (query or "").lower()
        if not self.reports_dir.exists():
            return results

        for type_dir in self.reports_dir.iterdir():
            if not type_dir.is_dir():
                continue
            for report_file in type_dir.glob("*.json"):
                try:
                    report = json.loads(report_file.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if not self._is_supported_report_metadata(report):
                    continue

                if report_type and report_type != report.get("type", ""):
                    continue
                if normalized_query and not (
                    normalized_query in str(report.get("name", "")).lower()
                    or normalized_query in str(report.get("type", "")).lower()
                ):
                    continue
                results.append(
                    {
                        "id": report.get("id", ""),
                        "type": "report",
                        "title": report.get("name", "Unknown Report"),
                        "subtitle": (
                            f"{report.get('type', 'Unknown').title()} Report | "
                            f"Generated by {report.get('generated_by_name') or 'System'}"
                        ),
                        "timestamp": report.get("generated_date", ""),
                    }
                )
        return results

    @staticmethod
    def _normalize_generated_by(generated_by: dict | None) -> dict:
        payload = generated_by if isinstance(generated_by, dict) else {}
        return {
            "id": str(payload.get("id") or "").strip() or None,
            "name": str(payload.get("name") or "").strip() or "System",
            "role": str(payload.get("role") or "").strip().lower() or "system",
        }

    @staticmethod
    def _is_supported_report_metadata(report_data: dict) -> bool:
        if not isinstance(report_data, dict):
            return False
        report_type = str(report_data.get("type", "")).strip().lower()
        report_format = str(report_data.get("format", "")).strip().lower()
        return report_type in SUPPORTED_REPORT_TYPES and report_format in SUPPORTED_REPORT_FORMATS

    def _find_report_json(self, report_id: str) -> Path | None:
        if not self.reports_dir.exists():
            return None
        for type_dir in self.reports_dir.iterdir():
            if not type_dir.is_dir():
                continue
            candidate = type_dir / f"{report_id}.json"
            if candidate.exists():
                return candidate
        return None

    def _write_organized_csv(self, report_metadata: dict, file_path: Path) -> None:
        report_data = report_metadata.get("data", {})
        with file_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["REPORT METADATA"])
            writer.writerow([])
            writer.writerow(["Report ID:", report_metadata.get("id", "")])
            writer.writerow(["Report Name:", report_metadata.get("name", "")])
            writer.writerow(["Report Type:", report_metadata.get("type", "")])
            writer.writerow(["Generated Date:", report_metadata.get("generated_date", "")])
            writer.writerow([])

            if isinstance(report_data.get("statistics"), dict):
                stats = report_data["statistics"]
                writer.writerow(["STATISTICS"])
                writer.writerow([])
                writer.writerow(["Metric", "Count"])
                writer.writerow(["Total Incidents", stats.get("total", 0)])
                writer.writerow(["Active", stats.get("active", 0)])
                writer.writerow(["Resolved", stats.get("resolved", 0)])
                for item_type, count in sorted((stats.get("byType") or {}).items()):
                    writer.writerow([item_type.title(), count])
                writer.writerow([])

            incidents = report_data.get("incidents", [])
            if isinstance(incidents, list) and incidents:
                writer.writerow(["INCIDENTS"])
                writer.writerow([])
                writer.writerow(["Incident ID", "Type", "Status", "Camera ID", "Timestamp", "Description"])
                for incident in incidents:
                    writer.writerow(
                        [
                            incident.get("id", ""),
                            incident.get("type", ""),
                            incident.get("status", ""),
                            incident.get("cameraId") or incident.get("camera_id", ""),
                            incident.get("timestamp_human") or incident.get("created_at", ""),
                            incident.get("description", ""),
                        ]
                    )

    def _write_organized_xls(self, report_metadata: dict, file_path: Path) -> None:
        report_data = report_metadata.get("data", {})
        xml_rows = [
            '<?xml version="1.0"?>',
            '<?mso-application progid="Excel.Sheet"?>',
            '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
            ' xmlns:o="urn:schemas-microsoft-com:office:office"',
            ' xmlns:x="urn:schemas-microsoft-com:office:excel"',
            ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
            '  <Worksheet ss:Name="Report">',
            "    <Table>",
        ]

        def add_row(cells):
            row_xml = "      <Row>"
            for cell_val in cells:
                cell_str = html_escape(str(cell_val)) if cell_val is not None else ""
                row_xml += f'<Cell><Data ss:Type="String">{cell_str}</Data></Cell>'
            row_xml += "</Row>"
            xml_rows.append(row_xml)

        add_row(["REPORT METADATA"])
        add_row([])
        add_row(["Report ID:", report_metadata.get("id", "")])
        add_row(["Report Name:", report_metadata.get("name", "")])
        add_row(["Report Type:", report_metadata.get("type", "")])
        add_row(["Generated Date:", report_metadata.get("generated_date", "")])
        add_row([])

        if isinstance(report_data.get("statistics"), dict):
            stats = report_data["statistics"]
            add_row(["STATISTICS"])
            add_row([])
            add_row(["Metric", "Count"])
            add_row(["Total Incidents", stats.get("total", 0)])
            add_row(["Active", stats.get("active", 0)])
            add_row(["Resolved", stats.get("resolved", 0)])
            for item_type, count in sorted((stats.get("byType") or {}).items()):
                add_row([item_type.title(), count])
            add_row([])

        incidents = report_data.get("incidents", [])
        if isinstance(incidents, list) and incidents:
            add_row(["INCIDENTS"])
            add_row([])
            add_row(["Incident ID", "Type", "Status", "Camera ID", "Timestamp", "Description"])
            for incident in incidents:
                add_row(
                    [
                        incident.get("id", ""),
                        incident.get("type", ""),
                        incident.get("status", ""),
                        incident.get("cameraId") or incident.get("camera_id", ""),
                        incident.get("timestamp_human") or incident.get("created_at", ""),
                        incident.get("description", ""),
                    ]
                )

        xml_rows.extend(["    </Table>", "  </Worksheet>", "</Workbook>"])
        file_path.write_text("\n".join(xml_rows), encoding="utf-8")

    def _write_pdf_export(self, report_metadata: dict, file_path: Path) -> None:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        report_data = report_metadata.get("data", {})
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("CustomTitle", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#1f2937"), spaceAfter=6)
        section_style = ParagraphStyle("Section", parent=styles["Heading2"], fontSize=13, textColor=colors.HexColor("#374151"), spaceAfter=8, spaceBefore=12)

        doc = SimpleDocTemplate(str(file_path), pagesize=letter, title=report_metadata.get("name", "Report"))
        story = []
        story.append(Paragraph(html_escape(str(report_metadata.get("name", "Untitled Report"))), title_style))
        story.append(
            Paragraph(
                html_escape(
                    f"<b>Type:</b> {report_metadata.get('type', 'report').title()} | "
                    f"<b>Generated:</b> {report_metadata.get('generated_date', '')}"
                ),
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 0.2 * inch))

        if isinstance(report_data.get("statistics"), dict):
            stats = report_data["statistics"]
            story.append(Paragraph("Report Statistics", section_style))
            stats_data = [
                ["Metric", "Count"],
                ["Total Incidents", str(stats.get("total", 0))],
                ["Active", str(stats.get("active", 0))],
                ["Resolved", str(stats.get("resolved", 0))],
            ]
            for item_type, count in sorted((stats.get("byType") or {}).items()):
                stats_data.append([item_type.title(), str(count)])

            table = Table(stats_data, colWidths=[3 * inch, 1.5 * inch])
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, 0), 11),
                        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f9fafb")]),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ]
                )
            )
            story.append(table)
            story.append(Spacer(1, 0.2 * inch))

        incidents = report_data.get("incidents", [])
        if isinstance(incidents, list) and incidents:
            story.append(Paragraph(f"Incidents ({len(incidents)})", section_style))
            incident_data = [["ID", "Type", "Status", "Camera", "Timestamp"]]
            for incident in incidents[:50]:
                incident_data.append(
                    [
                        html_escape(str(incident.get("id", ""))),
                        html_escape(str(incident.get("type", ""))),
                        html_escape(str(incident.get("status", ""))),
                        html_escape(str(incident.get("cameraId") or incident.get("camera_id", ""))),
                        html_escape(str(incident.get("timestamp_human") or incident.get("created_at", ""))),
                    ]
                )

            table = Table(incident_data, colWidths=[1 * inch, 1 * inch, 1 * inch, 1.2 * inch, 1.3 * inch], repeatRows=1)
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 9),
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f9fafb")]),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(table)

        doc.build(story)

    def _build_export_file(self, report_metadata: dict, export_format: str, export_path: Path) -> None:
        export_format = (export_format or "json").strip().lower()
        if export_format == "pdf":
            self._write_pdf_export(report_metadata, export_path)
        elif export_format == "csv":
            self._write_organized_csv(report_metadata, export_path)
        elif export_format == "xls":
            self._write_organized_xls(report_metadata, export_path)
        else:
            export_path.write_text(json.dumps(report_metadata, indent=2, ensure_ascii=False), encoding="utf-8")
