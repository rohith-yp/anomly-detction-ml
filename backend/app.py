
import os
import psutil
import io
import csv
import json
import uuid
import tempfile
import threading
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from html import escape as html_escape
from flask import Flask, request, jsonify, send_from_directory, Response
from flask_cors import CORS
from flask_socketio import SocketIO, emit
from sqlalchemy import func, text
try:
    import pdfkit
except ImportError:
    pdfkit = None

# Logging
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Metrics
from prometheus_client import Counter, Summary, generate_latest, CONTENT_TYPE_LATEST

REQUEST_COUNT = Counter(
    "http_requests_total", "Total HTTP requests", ["method", "path", "status"]
)
REQUEST_LATENCY = Summary(
    "http_request_duration_seconds", "HTTP request latency in seconds", ["path"]
)

_SYSTEM_START_TS = time.time()
_LAST_NET_TOTAL = None
_LAST_NET_TS = None
_AI_METRICS_LOCK = threading.Lock()

_RETRAINING_DIR = Path(__file__).resolve().parent / "data" / "retraining"
_AI_METRICS_HISTORY_FILE = Path(__file__).resolve().parent / "data" / "ai_model_metrics_history.json"
_AI_METRICS_HISTORY_LIMIT = 288


def _count_retraining_samples(kind: str, label: str) -> int:
    folder = _RETRAINING_DIR / kind
    if not folder.exists():
        return 0
    return sum(1 for path in folder.glob("*") if path.is_file() and path.name.lower().startswith(label.lower()))


def _build_model_metric(name: str, version: str, incidents_count: int, label: str, active_streams: int) -> dict:
    true_positives = _count_retraining_samples("true_positives", label)
    false_positives = _count_retraining_samples("false_positives", label)
    sample_total = true_positives + false_positives
    accuracy = round((true_positives / sample_total) * 100.0, 1) if sample_total else None

    return {
        "name": name,
        "version": version,
        "status": "active" if active_streams > 0 else "offline",
        "accuracy": accuracy,
        "totalPredictions": incidents_count,
        "falsePositives": false_positives,
        "trainingDataSize": sample_total,
        "lastUpdated": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
    }


def _read_ai_metrics_history() -> list[dict]:
    if not _AI_METRICS_HISTORY_FILE.exists():
        return []
    try:
        with _AI_METRICS_HISTORY_FILE.open("r", encoding="utf-8") as f:
            payload = json.load(f)
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
    except Exception as exc:
        logger.warning("Failed to read AI metrics history: %s", exc)
    return []


def _write_ai_metrics_history(history: list[dict]) -> None:
    _AI_METRICS_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp_file = _AI_METRICS_HISTORY_FILE.with_suffix(".json.tmp")
    with tmp_file.open("w", encoding="utf-8") as f:
        json.dump(history[-_AI_METRICS_HISTORY_LIMIT:], f, indent=2, ensure_ascii=False)
    tmp_file.replace(_AI_METRICS_HISTORY_FILE)


def _build_history_signature(snapshot: dict) -> str:
    return json.dumps(
        {
            "models": snapshot.get("models", []),
            "metrics": snapshot.get("metrics", {}),
            "counts": snapshot.get("counts", {}),
        },
        sort_keys=True,
        default=str,
    )


def _persist_ai_metrics_snapshot(snapshot: dict) -> list[dict]:
    with _AI_METRICS_LOCK:
        history = _read_ai_metrics_history()
        signature = _build_history_signature(snapshot)
        last_signature = history[-1].get("signature") if history else None
        if signature != last_signature:
            history.append({
                "sampledAt": snapshot.get("sampledAt"),
                "metrics": snapshot.get("metrics", {}),
                "models": snapshot.get("models", []),
                "counts": snapshot.get("counts", {}),
                "signature": signature,
            })
            _write_ai_metrics_history(history)
        return history

def _parse_cors_origins() -> list[str] | str:
    raw = os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).strip()
    if raw == "*":
        return "*"
    return [item.strip() for item in raw.split(",") if item.strip()]


def _demo_auth_enabled() -> bool:
    return os.getenv("DEMO_AUTH_ENABLED", "1").strip().lower() in {"1", "true", "yes", "on"}


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except (TypeError, ValueError):
        return default


def _write_organized_csv(report_metadata: dict, file_path: Path) -> None:
    """Write organized CSV with clear row/column structure: headers, then data rows."""
    report_data = report_metadata.get("data", {})
    
    with open(file_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        
        # Metadata section
        writer.writerow(["REPORT METADATA"])
        writer.writerow([])
        writer.writerow(["Report ID:", report_metadata.get("id", "")])
        writer.writerow(["Report Name:", report_metadata.get("name", "")])
        writer.writerow(["Report Type:", report_metadata.get("type", "")])
        writer.writerow(["Generated Date:", report_metadata.get("generated_date", "")])
        writer.writerow([])
        
        # Statistics table (header + rows)
        if isinstance(report_data.get("statistics"), dict):
            stats = report_data["statistics"]
            writer.writerow(["STATISTICS"])
            writer.writerow([])
            writer.writerow(["Metric", "Count"])
            writer.writerow(["Total Incidents", stats.get("total", 0)])
            writer.writerow(["Active", stats.get("active", 0)])
            writer.writerow(["Resolved", stats.get("resolved", 0)])
            by_type = stats.get("byType", {})
            for itype, count in sorted(by_type.items()):
                writer.writerow([itype.title(), count])
            writer.writerow([])
        
        # Summary table (header + rows)
        if isinstance(report_data.get("summary"), dict):
            summary = report_data["summary"]
            writer.writerow(["SUMMARY"])
            writer.writerow([])
            writer.writerow(["Metric", "Count"])
            writer.writerow(["Total Users", summary.get("usersTotal", 0)])
            writer.writerow(["Cameras Monitored", summary.get("camerasMonitored", 0)])
            demo = summary.get("demoRequests", {})
            writer.writerow(["Demo Requests - Total", demo.get("total", 0)])
            writer.writerow(["Demo Requests - Pending", demo.get("pending", 0)])
            writer.writerow(["Demo Requests - Scheduled", demo.get("scheduled", 0)])
            writer.writerow(["Demo Requests - Completed", demo.get("completed", 0)])
            writer.writerow([])
        
        # Top cameras table (headers, then rows)
        if isinstance(report_data.get("cameraStats"), dict):
            camera_stats = report_data["cameraStats"]
            top_cameras = camera_stats.get("topCameras", [])
            if top_cameras:
                writer.writerow(["TOP CAMERAS"])
                writer.writerow([])
                writer.writerow(["Camera ID", "Incident Count"])
                for cam in sorted(top_cameras, key=lambda x: x.get("incidents", 0), reverse=True):
                    writer.writerow([cam.get("cameraId", ""), cam.get("incidents", 0)])
                writer.writerow([])
        
        # Incidents table (headers, then rows - each incident is a full row)
        incidents = report_data.get("incidents", [])
        if isinstance(incidents, list) and incidents:
            writer.writerow(["INCIDENTS"])
            writer.writerow([])
            writer.writerow(["Incident ID", "Type", "Status", "Camera ID", "Timestamp", "Description"])
            for inc in incidents:
                writer.writerow([
                    inc.get("id", ""),
                    inc.get("type", ""),
                    inc.get("status", ""),
                    inc.get("cameraId") or inc.get("camera_id", ""),
                    inc.get("timestamp_human") or inc.get("created_at", ""),
                    inc.get("description", ""),
                ])


def _write_organized_xls(report_metadata: dict, file_path: Path) -> None:
    """Write organized XLS with clear sections and proper row/column structure."""
    from html import escape as html_escape
    report_data = report_metadata.get("data", {})
    
    xml_rows = [
        '<?xml version="1.0"?>',
        '<?mso-application progid="Excel.Sheet"?>',
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
        ' xmlns:o="urn:schemas-microsoft-com:office:office"',
        ' xmlns:x="urn:schemas-microsoft-com:office:excel"',
        ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
        '  <Worksheet ss:Name="Report">',
        '    <Table>',
    ]
    
    def add_row(cells):
        """Add a single row with cells."""
        row_xml = '      <Row>'
        for cell_val in cells:
            cell_str = html_escape(str(cell_val)) if cell_val is not None else ''
            row_xml += f'<Cell><Data ss:Type="String">{cell_str}</Data></Cell>'
        row_xml += '</Row>'
        xml_rows.append(row_xml)
    
    # Metadata
    add_row(["REPORT METADATA"])
    add_row([])
    add_row(["Report ID:", report_metadata.get("id", "")])
    add_row(["Report Name:", report_metadata.get("name", "")])
    add_row(["Report Type:", report_metadata.get("type", "")])
    add_row(["Generated Date:", report_metadata.get("generated_date", "")])
    add_row([])
    
    # Statistics table
    if isinstance(report_data.get("statistics"), dict):
        stats = report_data["statistics"]
        add_row(["STATISTICS"])
        add_row([])
        add_row(["Metric", "Count"])
        add_row(["Total Incidents", stats.get("total", 0)])
        add_row(["Active", stats.get("active", 0)])
        add_row(["Resolved", stats.get("resolved", 0)])
        by_type = stats.get("byType", {})
        for itype, count in sorted(by_type.items()):
            add_row([itype.title(), count])
        add_row([])
    
    # Summary table
    if isinstance(report_data.get("summary"), dict):
        summary = report_data["summary"]
        add_row(["SUMMARY"])
        add_row([])
        add_row(["Metric", "Count"])
        add_row(["Total Users", summary.get("usersTotal", 0)])
        add_row(["Cameras Monitored", summary.get("camerasMonitored", 0)])
        demo = summary.get("demoRequests", {})
        add_row(["Demo Requests - Total", demo.get("total", 0)])
        add_row(["Demo Requests - Pending", demo.get("pending", 0)])
        add_row(["Demo Requests - Scheduled", demo.get("scheduled", 0)])
        add_row(["Demo Requests - Completed", demo.get("completed", 0)])
        add_row([])
    
    # Incidents table - headers, then each incident as a row
    incidents = report_data.get("incidents", [])
    if isinstance(incidents, list) and incidents:
        add_row(["INCIDENTS"])
        add_row([])
        add_row(["Incident ID", "Type", "Status", "Camera ID", "Timestamp", "Description"])
        for inc in incidents:
            add_row([
                inc.get("id", ""),
                inc.get("type", ""),
                inc.get("status", ""),
                inc.get("cameraId") or inc.get("camera_id", ""),
                inc.get("timestamp_human") or inc.get("created_at", ""),
                inc.get("description", ""),
            ])
    
    xml_rows.extend([
        '    </Table>',
        '  </Worksheet>',
        '</Workbook>',
    ])
    
    file_path.write_text('\n'.join(xml_rows), encoding="utf-8")


def _write_pdf_export(report_metadata: dict, file_path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    from reportlab.lib.units import inch
    
    report_data = report_metadata.get("data", {})
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], fontSize=18, textColor=colors.HexColor("#1f2937"), spaceAfter=6)
    section_style = ParagraphStyle('Section', parent=styles['Heading2'], fontSize=13, textColor=colors.HexColor("#374151"), spaceAfter=8, spaceBefore=12)
    
    doc = SimpleDocTemplate(str(file_path), pagesize=letter, title=report_metadata.get("name", "Report"))
    story = []
    
    # Title and header
    story.append(Paragraph(html_escape(str(report_metadata.get("name", "Untitled Report"))), title_style))
    story.append(Paragraph(
        html_escape(f"<b>Type:</b> {report_metadata.get('type', 'report').title()} | "
                   f"<b>Generated:</b> {report_metadata.get('generated_date', '')}"),
        styles["Normal"]
    ))
    story.append(Spacer(1, 0.2*inch))
    
    # Statistics section
    if isinstance(report_data.get("statistics"), dict):
        stats = report_data["statistics"]
        story.append(Paragraph("Report Statistics", section_style))
        stats_data = [
            ["Metric", "Count"],
            ["Total Incidents", str(stats.get("total", 0))],
            ["Active", str(stats.get("active", 0))],
            ["Resolved", str(stats.get("resolved", 0))],
        ]
        by_type = stats.get("byType", {})
        for itype, count in sorted(by_type.items()):
            stats_data.append([f"{itype.title()}", str(count)])
        
        table = Table(stats_data, colWidths=[3*inch, 1.5*inch])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 11),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f9fafb")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(table)
        story.append(Spacer(1, 0.2*inch))
    
    # Incidents section
    incidents = report_data.get("incidents", [])
    if isinstance(incidents, list) and incidents:
        story.append(Paragraph(f"Incidents ({len(incidents)})", section_style))
        
        incident_data = [["ID", "Type", "Status", "Camera", "Timestamp"]]
        for inc in incidents[:50]:  # Limit to 50 for readability
            incident_data.append([
                html_escape(str(inc.get("id", ""))),
                html_escape(str(inc.get("type", ""))),
                html_escape(str(inc.get("status", ""))),
                html_escape(str(inc.get("cameraId") or inc.get("camera_id", ""))),
                html_escape(str(inc.get("timestamp_human") or inc.get("created_at", ""))),
            ])
        
        table = Table(incident_data, colWidths=[1*inch, 1*inch, 1*inch, 1.2*inch, 1.3*inch], repeatRows=1)
        table.setStyle(TableStyle([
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
        ]))
        story.append(table)
    
    doc.build(story)


def _build_export_file(report_metadata: dict, export_format: str, export_path: Path) -> None:
    export_format = (export_format or "json").strip().lower()
    if export_format == "pdf":
        _write_pdf_export(report_metadata, export_path)
    elif export_format == "csv":
        _write_organized_csv(report_metadata, export_path)
    elif export_format == "xls":
        _write_organized_xls(report_metadata, export_path)
    else:
        with open(export_path, "w", encoding="utf-8") as f:
            json.dump(report_metadata, f, indent=2, ensure_ascii=False)


ALLOWED_ORIGINS = _parse_cors_origins()
DEMO_AUTH_ENABLED = _demo_auth_enabled()
OFFLINE_MODE_DEFAULT = _bool_env("OFFLINE_MODE_DEFAULT", False)
ONLINE_MODE_LOCKED = _bool_env("ONLINE_MODE_LOCKED", False)
DEMO_FEATURES_ENABLED = True

# --- Flask App and In-Memory Stores ---
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = _int_env("MAX_UPLOAD_MB", 200) * 1024 * 1024

CORS(app, resources={r"/*": {"origins": ALLOWED_ORIGINS}})
# Force threading mode for Windows stability / dev server compatibility
socketio = SocketIO(app, cors_allowed_origins=ALLOWED_ORIGINS, async_mode="threading")


@app.before_request
def _start_timer():
    request._start_time = time.time()


@app.after_request
def _after(response):
    try:
        elapsed = time.time() - getattr(request, "_start_time", time.time())
        REQUEST_LATENCY.labels(request.path).observe(elapsed)
        REQUEST_COUNT.labels(request.method, request.path, response.status_code).inc()
    except Exception:
        pass
    # Minimal secure-by-default headers.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response
PROJECT_ROOT = Path(__file__).parent.parent
VIDEO_DIR = PROJECT_ROOT / 'Videos'
FAST_BOOT = os.getenv("FAST_BOOT", "0") == "1" or os.getenv("UNIT_TEST", "0") == "1"
DISABLE_SIMULATOR = os.getenv("DISABLE_SIMULATOR", "0") == "1"

# Database setup
from backend.db import Base, get_engine, get_session
ENGINE = get_engine()
DB_AUTO_CREATE = os.getenv("DB_AUTO_CREATE", "0") == "1" or FAST_BOOT
if DB_AUTO_CREATE:
    Base.metadata.create_all(ENGINE)

from werkzeug.security import generate_password_hash
def _ensure_admin_user():
    from backend.db.models import User
    try:
        Session = get_session()
        with Session() as session:
            admin_email = "admin@vigil.com"
            admin = session.query(User).filter_by(email=admin_email).first()
            if not admin:
                new_admin = User(
                    id=str(uuid.uuid4()),
                    name="Admin User",
                    email=admin_email,
                    password_hash=generate_password_hash("admin123"),
                    role="admin",
                    status="active"
                )
                session.add(new_admin)
                session.commit()
                logger.info("Default admin user created.")
    except Exception as e:
        logger.error(f"Failed to ensure admin user: {e}")


def _ensure_default_staff_users():
    from backend.db.models import User
    try:
        Session = get_session()
        defaults = [
            {
                "email": "officer@vigil.com",
                "name": "Officer User",
                "password": "officer123",
                "role": "officer",
            },
            {
                "email": "security@vigil.com",
                "name": "Security User",
                "password": "security123",
                "role": "security",
            },
        ]
        with Session() as session:
            for staff in defaults:
                existing = session.query(User).filter_by(email=staff["email"]).first()
                if existing:
                    existing.name = staff["name"]
                    existing.role = staff["role"]
                    if not existing.status:
                        existing.status = "active"
                    continue
                session.add(User(
                    id=str(uuid.uuid4()),
                    name=staff["name"],
                    email=staff["email"],
                    password_hash=generate_password_hash(staff["password"]),
                    role=staff["role"],
                    status="active",
                ))
            session.commit()
            logger.info("Default officer/security users ensured.")
    except Exception as e:
        logger.error(f"Failed to ensure default staff users: {e}")

_ensure_admin_user()
_ensure_default_staff_users()

# Root route serving removed to prevent conflicts
# All videos are served via /videos/<path:filename> defined below

@app.route("/api/health", methods=["GET"])
def api_health():
    ok = True
    db_ok = True
    try:
        Session = get_session()
        with Session() as session:
            from sqlalchemy import text
            session.execute(text("SELECT 1"))
    except Exception as e:
        db_ok = False
        logger.warning(f"[HEALTH] DB check failed: {e}")
    return jsonify({"ok": ok and db_ok, "db": db_ok}), 200 if db_ok else 503


@app.route("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

if not hasattr(app, 'users'):
    app.users = {
        'admin@vigil.com': {'password': 'admin123', 'role': 'admin', 'name': 'Admin User'},
        'officer@vigil.com': {'password': 'officer123', 'role': 'officer', 'name': 'Officer User'},
        'security@vigil.com': {'password': 'security123', 'role': 'security', 'name': 'Security User'},
    }
if not hasattr(app, 'notification_prefs'):
    app.notification_prefs = {}
if not hasattr(app, 'notification_rules'):
    app.notification_rules = {}

# --- Model Retraining Service ---
def retrain_model(training_data_path=None):
    """
    Triggers the model retraining pipeline.
    """
    try:
        from backend.ai.retrainer import retrain_pipeline
        return retrain_pipeline()
    except Exception as e:
        print(f"[RETRAIN ERROR] {e}")
        return {"status": "error", "message": str(e)}


# --- Camera Simulator and State ---
if not FAST_BOOT:
    try:
        from backend.config import DEFAULT_CAMERAS, VIOLENCE_THRESHOLD, ACCIDENT_THRESHOLD
        from backend.services.camera_simulator import CameraSimulator
        from backend.services.camera_manager import camera_states, get_all_camera_states, get_offline_mode_state, set_offline_mode_state
        from backend.services.incident_storage import add_incident, get_incidents, get_incident_by_id, mark_incident_resolved, acknowledge_incident, dispatch_incident, list_security_roster, clear_incidents, get_incident_stats, ack_all_incidents
        from backend.services.incident_service import process_video
        from backend.ai.inference import run_inference
    except ImportError:
        from config import DEFAULT_CAMERAS, VIOLENCE_THRESHOLD, ACCIDENT_THRESHOLD
        from services.camera_simulator import CameraSimulator
        from services.camera_manager import camera_states, get_all_camera_states, get_offline_mode_state, set_offline_mode_state
        from services.incident_storage import add_incident, get_incidents, get_incident_by_id, mark_incident_resolved, acknowledge_incident, dispatch_incident, list_security_roster, clear_incidents, get_incident_stats, ack_all_incidents
        from services.incident_service import process_video
        from ai.inference import run_inference
else:
    # Fast boot/testing: avoid heavy model loads
    from backend.config import DEFAULT_CAMERAS, VIOLENCE_THRESHOLD, ACCIDENT_THRESHOLD
    from backend.services.camera_manager import camera_states, get_all_camera_states, get_offline_mode_state, set_offline_mode_state
    from backend.services.incident_storage import add_incident, get_incidents, get_incident_by_id, mark_incident_resolved, acknowledge_incident, dispatch_incident, list_security_roster, clear_incidents, get_incident_stats, ack_all_incidents

    def run_inference(*args, **kwargs):
        return {"event": "none", "confidence": 0.0, "model": "mock", "latency_ms": 1, "timestamp": time.time()}
    def process_video(camera_id: str, video_path: str, **kwargs):
        return run_inference(video_path, camera_id=camera_id)
    CameraSimulator = None  # type: ignore

# Initialize system online/offline state from environment.
set_offline_mode_state(OFFLINE_MODE_DEFAULT)
if ONLINE_MODE_LOCKED and get_offline_mode_state():
    set_offline_mode_state(False)
logger.info(
    "Startup mode: %s (online_lock=%s)",
    "offline" if get_offline_mode_state() else "online",
    ONLINE_MODE_LOCKED,
)

# Start camera simulator on app startup
simulator = None
def start_simulator():
    if DISABLE_SIMULATOR:
        logger.info("[SIM] Simulator disabled by DISABLE_SIMULATOR env")
        return
    if CameraSimulator is None:
        logger.info("[SIM] Simulator skipped (CameraSimulator unavailable in FAST_BOOT)")
        return
    global simulator
    if simulator is None:
        simulator = CameraSimulator(camera_ids=DEFAULT_CAMERAS, video_dir=VIDEO_DIR, rotation_interval=5, violence_probability=0.15)
        simulator.start()
        logger.info("[SIM] CameraSimulator started.")

    # Force initial camera states if empty (guarantee frontend always gets cameras)
    if not camera_states.all():
        logger.info("[SIM] Forcing initial camera states...")
        video_root = Path(__file__).parent.parent / "Videos"
        video_files = []
        for subfolder in video_root.iterdir():
            if subfolder.is_dir():
                video_files += list(subfolder.glob("*.mp4"))
                video_files += list(subfolder.glob("*.MP4"))
        for idx, cid in enumerate(DEFAULT_CAMERAS):
            chosen_video = video_files[idx % len(video_files)] if video_files else None
            rel_path = f"{chosen_video.parent.name}/{chosen_video.name}" if chosen_video else None
            camera_states.set(cid, {
                "camera_id": cid,
                "status": "online",
                "video": rel_path,
                "event": "none",
                "confidence": 0.0,
                "last_update": None
            })
        logger.info("[SIM] Initial camera states set.")

start_simulator()

@app.route('/api/live-status', methods=['GET'])
def live_status():
    # live_status endpoint should simply return the current state from camera_states
    # which is being updated by the simulator thread.
    all_states_dict = camera_states.all()
    states = []
    
    for cid in DEFAULT_CAMERAS:
        import time
        from backend.services.camera_manager import rotate_camera_video
        state = all_states_dict.get(cid)
        if not state:
            # Fallback if simulator hasn't initialized this camera yet
            state = {
                "camera_id": cid,
                "status": "online",
                "video": rotate_camera_video(cid) or "",
                "event": "none", 
                "confidence": 0.0,
                "last_video_rot": time.time()
            }
            camera_states.set(cid, state)
        elif not state.get("video") or (time.time() - state.get("last_video_rot", 0) > 5):
            state["video"] = rotate_camera_video(cid) or ""
            state["status"] = "online"
            state["last_video_rot"] = time.time()
            camera_states.set(cid, state)
            
        states.append(state)

    return jsonify({"cameras": states})

@app.route('/api/system-stats', methods=['GET'])
def system_stats():
    global _LAST_NET_TOTAL, _LAST_NET_TS

    def _fmt_uptime(seconds_total: float) -> str:
        seconds_total = max(0, int(seconds_total))
        days, rem = divmod(seconds_total, 86400)
        hours, rem = divmod(rem, 3600)
        minutes, _ = divmod(rem, 60)
        if days > 0:
            return f"{days}d {hours}h {minutes}m"
        return f"{hours}h {minutes}m"

    try:
        route_start = time.perf_counter()

        # Hardware Metrics
        cpu_usage = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory()
        disk_root = Path.cwd().anchor or "C:\\"
        disk = psutil.disk_usage(disk_root)

        # Real DB latency and status
        db_ok = True
        db_latency_ms = 0.0
        try:
            Session = get_session()
            db_start = time.perf_counter()
            with Session() as session:
                session.execute(text("SELECT 1"))
            db_latency_ms = round((time.perf_counter() - db_start) * 1000.0, 1)
        except Exception:
            db_ok = False

        # Real network throughput (delta since last sample)
        net = psutil.net_io_counters()
        net_total = (net.bytes_sent or 0) + (net.bytes_recv or 0)
        now_ts = time.time()
        if _LAST_NET_TOTAL is None or _LAST_NET_TS is None:
            network_mbps = 0.0
        else:
            dt = max(now_ts - _LAST_NET_TS, 1e-6)
            delta_bytes = max(0, net_total - _LAST_NET_TOTAL)
            network_mbps = round((delta_bytes * 8.0) / (dt * 1_000_000.0), 3)
        _LAST_NET_TOTAL = net_total
        _LAST_NET_TS = now_ts

        # Real model counters from incidents table
        from backend.db.models import Incident
        violence_count = 0
        crash_count = 0
        total_incidents = 0
        try:
            Session = get_session()
            with Session() as session:
                violence_count = session.query(func.count(Incident.id)).filter(Incident.type == "violence").scalar() or 0
                crash_count = session.query(func.count(Incident.id)).filter(Incident.type == "crash").scalar() or 0
                total_incidents = session.query(func.count(Incident.id)).scalar() or 0
        except Exception:
            pass

        # Real service state snapshot
        all_states_dict = camera_states.all()
        active_streams = sum(1 for st in all_states_dict.values() if st.get("video"))
        uptime_str = _fmt_uptime(time.time() - _SYSTEM_START_TS)
        api_latency_ms = round((time.perf_counter() - route_start) * 1000.0, 1)

        snapshot = {
            "metrics": {
                "cpu": round(cpu_usage, 1),
                "memory": round(mem.percent, 1),
                "disk": round(disk.percent, 1),
                "latency": api_latency_ms,
                "dbLatency": db_latency_ms,
                "networkMbps": network_mbps,
                "uptime": uptime_str,
            },
            "sampledAt": datetime.utcnow().isoformat() + "Z",
            "models": [
                _build_model_metric("Violence Detection", "v8.1.0", violence_count, "violence", active_streams),
                _build_model_metric("Crash Detection", "v3.1.2", crash_count, "crash", active_streams),
            ],
            "services": [
                {"name": "API Gateway", "status": "online", "uptime": uptime_str, "responseTime": f"{api_latency_ms}ms"},
                {"name": "Detection Engine", "status": "online" if active_streams > 0 else "offline", "uptime": uptime_str, "responseTime": f"{api_latency_ms}ms"},
                {"name": "Database", "status": "online" if db_ok else "offline", "uptime": uptime_str, "responseTime": f"{db_latency_ms}ms" if db_ok else "n/a"},
            ],
            "counts": {
                "activeStreams": active_streams,
                "incidentsTotal": total_incidents,
            }
        }
        history = _persist_ai_metrics_snapshot(snapshot)

        return jsonify({
            **snapshot,
            "historyCount": len(history),
            "history": history[-12:],
        })
    except Exception as e:
        logger.error(f"Error fetching system stats: {e}")
        return jsonify({"error": str(e)}), 500



@app.route('/auth/login', methods=['POST'])
def auth_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get('email', '')).strip().lower()
    password = str(data.get('password', '')).strip()
    role = data.get('role', '') # The frontend sends this

    if not email or not password:
        return jsonify({'message': 'Please enter email and password'}), 400
    
    from backend.db.models import User
    import werkzeug.security
    Session = get_session()
    with Session() as session:
        user = session.query(User).filter_by(email=email).first()
        if user and werkzeug.security.check_password_hash(user.password_hash, password):
            if role and user.role.lower() != role.lower():
                return jsonify({'message': f'You are not authorized to login as {role}'}), 403
            
            token = f'auth-token-{user.id}'
            user.last_login = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            session.commit()
            return jsonify({'token': token, 'role': user.role.lower(), 'user': user.name})

    fallback_user = getattr(app, 'users', {}).get(email)
    if fallback_user and fallback_user.get('password') == password:
        if role and fallback_user.get('role', '').lower() != role.lower():
            return jsonify({'message': f'You are not authorized to login as {role}'}), 403
        return jsonify({
            'token': f"auth-token-{email}",
            'role': fallback_user.get('role', '').lower(),
            'user': fallback_user.get('name', email),
        })
            
    return jsonify({'message': 'Invalid credentials'}), 401

@app.route('/auth/register', methods=['POST'])
def auth_register():
    data = request.get_json(silent=True) or {}
    email = str(data.get('email', '')).strip().lower()
    password = str(data.get('password', '')).strip()
    role = data.get('role', 'officer').lower()
    name = str(data.get('name', '')).strip()
    phone = str(data.get('phone', '')).strip()
    
    if role == 'admin':
        return jsonify({'error': 'Admin role cannot be created via public signup'}), 403
        
    if not email or not password or not name:
        return jsonify({'error': 'Missing required fields'}), 400
        
    from backend.db.models import User
    import werkzeug.security
    Session = get_session()
    with Session() as session:
        existing_user = session.query(User).filter_by(email=email).first()
        if existing_user:
            return jsonify({'error': 'User already exists'}), 409
            
        new_user = User(
            id=str(uuid.uuid4()),
            name=name,
            email=email,
            password_hash=werkzeug.security.generate_password_hash(password),
            phone=phone,
            role=role,
            status="active"
        )
        session.add(new_user)
        session.commit()
        return jsonify({'success': True, 'email': email, 'role': role, 'name': name})

@app.route('/api/users', methods=['GET'])
def get_users():
    from backend.db.models import User
    Session = get_session()
    with Session() as session:
        users = session.query(User).all()
        payload = [u.to_dict() for u in users]
        existing_emails = {u.email.lower() for u in users if getattr(u, 'email', None)}

        fallback_users = getattr(app, 'users', {})
        for email, info in fallback_users.items():
            if email in existing_emails:
                continue
            payload.append({
                'id': f'default-{email}',
                'name': info.get('name', email),
                'email': email,
                'phone': '',
                'role': info.get('role', 'officer').capitalize(),
                'status': 'active',
                'incidents': 0,
                'lastLogin': 'Never',
                'created_at': datetime.utcnow().isoformat(),
            })

        return jsonify(payload)

@app.route('/api/users', methods=['POST'])
def create_user():
    data = request.get_json(silent=True) or {}
    email = str(data.get('email', '')).strip().lower()
    password = str(data.get('password', '')).strip()
    role = data.get('role', 'officer').lower()
    name = str(data.get('name', '')).strip()
    phone = str(data.get('phone', '')).strip()
    
    if not email or not name or not password:
        return jsonify({'error': 'Missing required fields (email, name, password)'}), 400
        
    from backend.db.models import User
    import werkzeug.security
    Session = get_session()
    with Session() as session:
        existing_user = session.query(User).filter_by(email=email).first()
        if existing_user:
            return jsonify({'error': 'User already exists'}), 409
            
        new_user = User(
            id=str(uuid.uuid4()),
            name=name,
            email=email,
            password_hash=werkzeug.security.generate_password_hash(password),
            phone=phone,
            role=role,
            status="active"
        )
        session.add(new_user)
        session.commit()
        return jsonify(new_user.to_dict()), 201

offline_mode = False

# ...existing code...



# --- Model Retraining Endpoint ---
@app.route('/api/retrain', methods=['POST'])
def api_retrain():
    """
    Trigger model retraining. Accepts optional file upload or data path.
    Example: POST /api/retrain with JSON {"data_path": "..."} or multipart file.
    """
    # Handle file upload (multipart/form-data)
    if 'file' in request.files:
        file = request.files['file']
        if file.filename == '':
            return jsonify({"error": "No file selected"}), 400
        # Save to temp location
        temp_dir = tempfile.mkdtemp()
        try:
            file_path = os.path.join(temp_dir, file.filename)
            file.save(file_path)
            result = retrain_model(training_data_path=file_path)
            return jsonify(result)
        finally:
            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)
    # Handle JSON data (data_path)
    data = request.get_json(silent=True) or {}
    data_path = data.get('data_path')
    result = retrain_model(training_data_path=data_path)
    return jsonify(result)

# Simulator stats endpoint (debug/monitoring)
@app.route("/api/simulator-stats", methods=["GET"])
def simulator_stats():
    """
    Returns camera simulator statistics.
    Useful for monitoring the live demo system.
    """
    if simulator is None:
        return jsonify({"running": False, "message": "simulator not initialized"}), 200
    return jsonify(simulator.get_stats())

# Offline mode endpoints (toggle AI incident creation)
@app.route("/api/offline-mode", methods=["GET"])
def get_offline_mode():
    """Get current offline mode status."""
    offline = get_offline_mode_state()
    return jsonify({
        "offline_mode": offline,
        "status": "offline" if offline else "online"
    })

@app.route("/api/offline-mode", methods=["POST"])
def toggle_offline_mode():
    """Toggle offline mode (prevents incident creation)."""
    data = request.get_json(silent=True) or {}
    
    current = get_offline_mode_state()
    # If explicit state is provided, use it; otherwise toggle
    if "offline_mode" in data:
        new_state = data.get("offline_mode", False)
    else:
        new_state = not current

    if ONLINE_MODE_LOCKED and bool(new_state):
        set_offline_mode_state(False)
        return jsonify({
            "success": False,
            "offline_mode": False,
            "status": "online",
            "message": "ONLINE mode is locked by server configuration"
        }), 409
    
    set_offline_mode_state(new_state)
    
    status_msg = "OFFLINE: AI incident detection PAUSED" if new_state else "ONLINE: AI incident detection ACTIVE"
    logger.info(status_msg)
    
    return jsonify({
        "success": True,
        "offline_mode": new_state,
        "status": "offline" if new_state else "online",
        "message": status_msg
    })

# Demo processing endpoint to simulate AI-triggered incident
@app.route("/api/process-demo", methods=["POST"])
def demo_incident():
    if not DEMO_FEATURES_ENABLED:
        return jsonify({"error": "Demo endpoints are disabled"}), 410
    # In a real system, you'd pass the actual video path per camera
    result = process_video("CAM-01", "demo.mp4")
    return jsonify({"status": "processed", "result": result})

# Batch processing endpoint to simulate multi-camera incidents
@app.route("/api/process-batch", methods=["POST"])
def process_batch():
    if not DEMO_FEATURES_ENABLED:
        return jsonify({"error": "Demo endpoints are disabled"}), 410
    for cam in DEFAULT_CAMERAS:
        process_video(cam, "demo.mp4")
    return jsonify({"status": "batch processed", "cameras": DEFAULT_CAMERAS})

# Process custom video
@app.route("/api/process-video", methods=["POST"])
def process_custom_video():
    data = request.get_json(silent=True) or {}
    video_path = data.get("video_path", "demo.mp4")
    camera_id = data.get("camera_id", "CAM-01")
    
    result = process_video(camera_id, video_path)
    return jsonify({"status": "processed", "camera_id": camera_id, "result": result})

# Stream placeholder endpoint (no real CCTV required)
@app.route("/api/stream/<camera_id>", methods=["GET"])
def stream_placeholder(camera_id):
    return jsonify({
        "camera_id": camera_id,
        "stream_url": "/static/demo_feed.mp4",
        "status": "ready"
    })



# ...existing code...

# Serve video files from the videos/ directory (must be last route!)
@app.route("/videos/<path:filename>", methods=["GET"])
def serve_video(filename):
    """
    Serve video files to frontend from any subfolder in Videos/.
    Robustly handles nested folders and path normalization.
    """
    import os
    print(f"[VIDEO SERVE] Requested: {filename}")
    
    # 1. Resolve base video directory absolute path
    base_dir = VIDEO_DIR.resolve()
    
    # 2. Join requested filename with base dir
    # Note: We strip leading slashes/backslashes manually to prevent join() from treating it as root
    clean_filename = filename.lstrip("/\\")
    requested_path = (base_dir / clean_filename).resolve()
    
    print(f"[VIDEO SERVE] Resolved path: {requested_path}")
    
    # 3. Security Check: Ensure requested path is still inside base_dir
    # commonpath raises ValueError if paths are on different drives, which is good
    try:
        common = os.path.commonpath([base_dir, requested_path])
        if str(common) != str(base_dir):
            print(f"[VIDEO SERVE] Security alert: Path traversal attempted! {requested_path} is outside {base_dir}")
            return jsonify({"error": "Invalid video path"}), 403
    except ValueError:
        print("[VIDEO SERVE] Security alert: Path on different drive?")
        return jsonify({"error": "Invalid video path"}), 403

    # 4. Check existence and serve
    if requested_path.exists() and requested_path.is_file():
        print(f"[VIDEO SERVE] Serving: {requested_path}")
        return send_from_directory(requested_path.parent, requested_path.name)
        
    # 5. Fallback for case-insensitive extension issues (common in mixed Linux/Windows/iOS envs)
    alt_ext = None
    if requested_path.suffix.lower() == ".mp4":
        alt_ext = requested_path.with_suffix(".MP4")
    elif requested_path.suffix.upper() == ".MP4":
        alt_ext = requested_path.with_suffix(".mp4")
        
    if alt_ext and alt_ext.exists() and alt_ext.is_file():
        print(f"[VIDEO SERVE] Serving alternate extension: {alt_ext}")
        return send_from_directory(alt_ext.parent, alt_ext.name)

    print(f"[VIDEO SERVE] File not found: {requested_path}")
    return jsonify({"error": "Video file not found"}), 404



# Get specific incident by ID
@app.route("/api/incidents/<incident_id>", methods=["GET"])
def api_get_incident(incident_id):
    """Get details for a specific incident."""
    incident = get_incident_by_id(incident_id)
    if incident:
        return jsonify(incident)
    else:
        return jsonify({"error": "Incident not found"}), 404

# Resolve incident
@app.route("/api/incidents/<incident_id>/resolve", methods=["POST"])
def api_resolve_incident(incident_id):
    data = request.get_json(silent=True) or {}
    resolution_type = data.get("resolution_type", "resolved")
    
    # Validate resolution type
    if resolution_type not in ["resolved", "not_resolved"]:
        resolution_type = "resolved"

    from backend.services.incident_storage import mark_incident_resolved, get_incident_by_id
    success = mark_incident_resolved(incident_id, resolution_type)
    if success:
        # Emit update
        updated_incident = get_incident_by_id(incident_id)
        if updated_incident:
            emit_incident_update(updated_incident)

        pass
    else:
        return jsonify({"error": "Incident not found"}), 404
    
    return jsonify({"success": True, "id": incident_id, "resolution_type": resolution_type})

# Acknowledge incident
@app.route("/api/incidents/<incident_id>/ack", methods=["POST"])
def api_ack_incident(incident_id):
    import traceback
    try:
        data = request.get_json(silent=True) or {}
        user_id = data.get("user_id", "unknown")
        
        from backend.services.incident_storage import acknowledge_incident, get_incident_by_id
        success = acknowledge_incident(incident_id, user_id)
        if success:
            # Emit update
            updated_incident = get_incident_by_id(incident_id)
            if updated_incident:
                emit_incident_update(updated_incident)
            
            # Do NOT reset simulator video cache here.
            pass
        if success:
            return jsonify({"success": True, "id": incident_id, "ack_by": user_id})
        else:
            return jsonify({"error": "Incident not found"}), 404
    except Exception as e:
        print("[ACK-INCIDENT ERROR]", e)
        traceback.print_exc()
        return jsonify({"error": str(e), "traceback": traceback.format_exc()}), 500


# Submit Feedback (Confirm/Reject - False Alarm)
@app.route("/api/incidents/<incident_id>/feedback", methods=["POST"])
def api_incident_feedback(incident_id):
    try:
        data = request.get_json(silent=True) or {}
        feedback_type = data.get("feedback_type") # 'confirm' or 'reject'
        
        if feedback_type not in ["confirm", "reject"]:
             return jsonify({"error": "Invalid feedback type"}), 400

        from backend.services.incident_storage import save_incident_feedback, get_incident_by_id
        success = save_incident_feedback(incident_id, feedback_type)
        
        if success:
             # Emit update
            updated_incident = get_incident_by_id(incident_id)
            if updated_incident:
                emit_incident_update(updated_incident)
                _append_feedback_log({
                    "id": f"fb-{uuid.uuid4().hex[:12]}",
                    "incident_id": incident_id,
                    "feedback_type": feedback_type,
                    "incident_type": updated_incident.get("type"),
                    "camera_id": updated_incident.get("cameraId"),
                    "confidence": updated_incident.get("confidence"),
                    "status": updated_incident.get("status"),
                    "location": updated_incident.get("location"),
                    "created_at": datetime.utcnow().isoformat() + "Z",
                })
            return jsonify({"success": True, "id": incident_id, "feedback": feedback_type})
        else:
            return jsonify({"error": "Incident not found"}), 404
            
    except Exception as e:
        print(f"[FEEDBACK ERROR] {e}")
        return jsonify({"error": str(e)}), 500


# Dispatch incident to security
@app.route("/api/incidents/<incident_id>/dispatch", methods=["POST"])
def api_dispatch_incident(incident_id):
    import traceback
    try:
        data = request.get_json(silent=True) or {}
        security_id = data.get("security_id", "unknown")
        
        from backend.services.incident_storage import dispatch_incident, get_incident_by_id
        success = dispatch_incident(incident_id, security_id)
        
        if success:
            # Emit update
            updated_incident = get_incident_by_id(incident_id)
            if updated_incident:
                emit_incident_update(updated_incident)
            return jsonify({"success": True, "id": incident_id, "dispatched_to": security_id})
        else:
            return jsonify({"error": "Incident not found"}), 404
    except Exception as e:
        print("[DISPATCH-INCIDENT ERROR]", e)
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

# Acknowledge ALL incidents
@app.route("/api/incidents/ack-all", methods=["POST"])
def api_ack_all_incidents():
    import traceback
    try:
        data = request.get_json(silent=True) or {}
        user_id = data.get("user_id", "unknown")
        count = ack_all_incidents(user_id)
        # Also reset simulator cache so videos can be re-detected
        if simulator:
            simulator.clear_all_processed_videos()
        
        # Emit cleared event
        socketio.emit('incidents_cleared', {'by': user_id})

        return jsonify({"success": True, "count": count, "ack_by": user_id})
    except Exception as e:
        print("[ACK-ALL ERROR]", e)
        traceback.print_exc()
        return jsonify({"error": str(e), "traceback": traceback.format_exc()}), 500

# Dispatch security to incident


# Proxy notifications to incidents feed (unified source)
@app.route("/api/incidents", methods=["GET"])
@app.route("/api/notifications", methods=["GET"])
def api_notifications():
    limit = int(request.args.get("limit", 100))
    return jsonify(get_incidents(limit=limit))

# Security roster
@app.route("/api/security", methods=["GET"])
def api_security_roster():
    return jsonify(list_security_roster())

# Get incident statistics
@app.route("/api/incidents/stats", methods=["GET"])
def api_incident_stats():
    """Get summary statistics for incidents."""
    return jsonify(get_incident_stats())

# Clear all incidents (for testing)
@app.route("/api/incidents/clear", methods=["POST"])
def api_clear_incidents():
    """Clear all stored incidents."""
    clear_incidents()
    # Also reset simulator cache so videos can be re-detected
    if simulator:
        simulator.clear_all_processed_videos()
    
    # Emit cleared event
    socketio.emit('incidents_cleared', {'by': 'system'})
        
    return jsonify({"success": True, "message": "All incidents cleared and detection reset"})

# Save report endpoint
@app.route("/api/reports/save", methods=["POST"])
def save_report():
    """
    Save a report to the backend.
    Expected JSON:
    {
        "name": "December Incident Summary",
        "type": "incidents" | "analytics" | "cameras",
        "format": "pdf" | "csv" | "xls",
        "data": {...}  // Report data/content
    }
    """
    allowed_report_types = {"incidents", "analytics", "cameras"}

    def _range_start(date_range_key: str):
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

    def _build_report_data(report_type: str, options: dict):
        from backend.db.models import Incident, User, DemoRequest

        date_range = (options.get("dateRange") or "").strip().lower()
        range_start = _range_start(date_range)
        range_start_ts = range_start.timestamp() if range_start else None
        include_raw = bool(options.get("includeRawData", False))

        Session = get_session()
        with Session() as session:
            incident_query = session.query(Incident)
            if range_start_ts is not None:
                incident_query = incident_query.filter(Incident.timestamp >= range_start_ts)

            incidents = incident_query.order_by(Incident.timestamp.desc()).all()

            total = len(incidents)
            active = sum(1 for i in incidents if i.status == "active")
            resolved = sum(1 for i in incidents if i.status == "resolved")

            type_counts = {
                "violence": sum(1 for i in incidents if i.type == "violence"),
                "crash": sum(1 for i in incidents if i.type == "crash"),
                "other": sum(1 for i in incidents if i.type not in {"violence", "crash"}),
            }

            camera_counts = {}
            for inc in incidents:
                camera_counts[inc.camera_id] = camera_counts.get(inc.camera_id, 0) + 1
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

        if report_type == "incidents":
            payload["incidents"] = [inc.to_dict() for inc in incidents[:200]]
        elif report_type == "analytics":
            payload["analytics"] = {
                "incidentTrendPoints": len(incidents),
                "distribution": type_counts,
            }
        elif report_type == "cameras":
            payload["cameras"] = [{"cameraId": cid, "incidents": count} for cid, count in cameras_sorted]
        else:
            payload["incidentsPreview"] = [inc.to_dict() for inc in incidents[:20]]

        if include_raw:
            payload["raw"] = {
                "incidents": [inc.to_dict() for inc in incidents[:500]],
            }

        return payload

    try:
        data = request.get_json()
        
        if not data:
            return jsonify({"error": "No data provided"}), 400
        
        report_name = data.get("name", "Untitled Report")
        report_type = str(data.get("type", "incidents")).strip().lower()
        report_format = str(data.get("format", "pdf")).strip().lower()
        requested_options = data.get("data", {}) if isinstance(data.get("data", {}), dict) else {}
        allowed_report_types = {"incidents", "analytics", "cameras"}
        allowed_export_formats = {"pdf", "csv", "xls", "json"}
        if report_type not in allowed_report_types:
            return jsonify({"error": "Unsupported report type. Only incidents, analytics, and cameras are allowed."}), 400
        if report_format not in allowed_export_formats:
            return jsonify({"error": "Unsupported report format. Use pdf, csv, or xls."}), 400
        report_data = _build_report_data(report_type, requested_options)
        
        # Generate unique report ID
        report_id = f"RPT-{datetime.now().strftime('%Y-%m-%d-%H%M%S')}-{str(uuid.uuid4())[:8]}"
        
        # Create report directory if it doesn't exist
        reports_dir = PROJECT_ROOT / "backend" / "reports" / report_type
        reports_dir.mkdir(parents=True, exist_ok=True)
        
        # Create report metadata
        report_metadata = {
            "id": report_id,
            "name": report_name,
            "type": report_type,
            "format": report_format.upper(),
            "generated_date": datetime.now().isoformat(),
            "data": report_data
        }
        
        # Save report as JSON file
        report_file = reports_dir / f"{report_id}.json"
        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(report_metadata, f, indent=2, ensure_ascii=False)

        export_extension = report_format if report_format in {"pdf", "csv", "xls"} else "json"
        export_file = reports_dir / f"{report_id}.{export_extension}"
        _build_export_file(report_metadata, export_extension, export_file)
        
        # Get file size
        file_size = export_file.stat().st_size
        size_kb = file_size / 1024
        
        if size_kb < 1024:
            size_str = f"{size_kb:.1f} KB"
        else:
            size_str = f"{size_kb / 1024:.1f} MB"
        
        return jsonify({
            "success": True,
            "report_id": report_id,
            "file_path": str(export_file.relative_to(PROJECT_ROOT)),
            "json_path": str(report_file.relative_to(PROJECT_ROOT)),
            "format": report_metadata["format"],
            "size": size_str,
            "message": f"Report saved successfully"
        }), 201
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Get all saved reports
@app.route("/api/reports", methods=["GET"])
def get_reports():
    """Get list of all saved reports with optional type filter."""
    try:
        report_type = request.args.get("type")  # Filter by type if provided
        
        reports_dir = PROJECT_ROOT / "backend" / "reports"
        all_reports = []
        
        # Scan all report type directories
        for type_dir in reports_dir.iterdir():
            if type_dir.is_dir():
                # Skip if filtering and doesn't match
                if report_type and type_dir.name != report_type:
                    continue
                
                # Read all JSON files in this directory
                for report_file in type_dir.glob("*.json"):
                    try:
                        with open(report_file, "r", encoding="utf-8") as f:
                            report_data = json.load(f)
                            
                            # Get file size
                            file_size = report_file.stat().st_size
                            size_kb = file_size / 1024
                            
                            if size_kb < 1024:
                                size_str = f"{size_kb:.1f} KB"
                            else:
                                size_str = f"{size_kb / 1024:.1f} MB"
                            
                            all_reports.append({
                                "id": report_data.get("id"),
                                "name": report_data.get("name"),
                                "type": report_data.get("type"),
                                "format": report_data.get("format"),
                                "generated_date": report_data.get("generated_date"),
                                "size": size_str,
                                "status": "completed",
                                "incidents_count": len((report_data.get("data") or {}).get("incidents") or []) if isinstance(report_data.get("data"), dict) else 0,
                                "cameras_count": int(((report_data.get("data") or {}).get("cameraStats") or {}).get("totalCameras") or 0) if isinstance(report_data.get("data"), dict) else 0,
                            })
                    except Exception as e:
                        print(f"Error reading report {report_file}: {e}")
        
        # Sort by generated date (newest first)
        all_reports.sort(key=lambda x: x.get("generated_date", ""), reverse=True)
        
        return jsonify(all_reports)
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# --- Demo Bookings Endpoint ---
@app.route("/api/demo-bookings", methods=["GET"])
def api_get_demo_bookings():
    from backend.services.demo_service import get_demo_requests
    return jsonify(get_demo_requests())

@app.route("/api/demo-bookings", methods=["POST"])
def api_create_demo_booking():
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400
        
    from backend.services.demo_service import save_demo_request
    new_req = save_demo_request(data)
    
    if new_req:
        return jsonify(new_req), 201
    else:
        return jsonify({"error": "Failed to save request"}), 500

@app.route("/api/demo-bookings/<request_id>/status", methods=["PUT"])
def api_update_demo_status(request_id):
    data = request.get_json()
    status = data.get("status")
    scheduled_for = data.get("scheduled_for")
    
    if not status:
        return jsonify({"error": "No status provided"}), 400
        
    from backend.services.demo_service import update_demo_request_status
    success = update_demo_request_status(request_id, status, scheduled_for)
    
    if success:
        return jsonify({"success": True})
    else:
        return jsonify({"error": "Request not found or update failed"}), 404

@app.route("/api/demo-bookings/<request_id>", methods=["DELETE"])
def api_delete_demo(request_id):
    from backend.services.demo_service import delete_demo_request
    success = delete_demo_request(request_id)
    if success:
        return jsonify({"success": True})
    else:
        return jsonify({"error": "Request not found or delete failed"}), 404


# --- User Feedback and Dataset Management ---
FEEDBACK_LOG_FILE = PROJECT_ROOT / "backend" / "data" / "feedback_log.json"
DATASET_DIR = PROJECT_ROOT / "backend" / "data" / "dataset"
FEEDBACK_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
FEEDBACK_LOG_LOCK = threading.Lock()


def _append_feedback_log(entry: dict) -> None:
    with FEEDBACK_LOG_LOCK:
        logs = []
        if FEEDBACK_LOG_FILE.exists():
            try:
                with open(FEEDBACK_LOG_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, list):
                    logs = loaded
            except Exception:
                logs = []

        logs.append(entry)
        with open(FEEDBACK_LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(logs[-1000:], f, indent=2, ensure_ascii=False)



@app.route("/api/feedback", methods=["GET"])
def get_feedback_logs():
    """Get all recorded feedback logs."""
    try:
        file_logs = []
        if FEEDBACK_LOG_FILE.exists():
            with open(FEEDBACK_LOG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                file_logs = data

        if file_logs:
            return jsonify(file_logs)

        # Fallback: derive feedback records from incidents table for older data.
        from backend.db.models import Incident
        Session = get_session()
        derived_logs = []
        with Session() as session:
            incidents = session.query(Incident).order_by(Incident.updated_at.desc()).limit(1000).all()
            for inc in incidents:
                feedback_type = ((inc.extra or {}).get("feedback") if isinstance(inc.extra, dict) else None)
                if feedback_type not in {"confirm", "reject"}:
                    continue
                derived_logs.append({
                    "id": f"fb-derived-{inc.id}",
                    "incident_id": inc.id,
                    "feedback_type": feedback_type,
                    "incident_type": inc.type,
                    "camera_id": inc.camera_id,
                    "confidence": inc.confidence,
                    "status": inc.status,
                    "location": inc.location,
                    "created_at": (inc.updated_at or inc.created_at).isoformat() + "Z",
                })

        return jsonify(derived_logs)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Download a specific report
@app.route("/api/reports/<report_id>", methods=["GET"])
def download_report(report_id):
    """Download a specific report file."""
    try:
        reports_dir = PROJECT_ROOT / "backend" / "reports"
        
        # Search for the report file in all type directories
        for type_dir in reports_dir.iterdir():
            if type_dir.is_dir():
                report_file = type_dir / f"{report_id}.json"
                if report_file.exists():
                    with open(report_file, "r", encoding="utf-8") as f:
                        report_data = json.load(f)
                    return jsonify(report_data)
        
        return jsonify({"error": "Report not found"}), 404
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/reports/<report_id>/download", methods=["GET"])
def download_report_file(report_id):
    """Download the rendered report file for a given report ID."""
    try:
        reports_dir = PROJECT_ROOT / "backend" / "reports"

        for type_dir in reports_dir.iterdir():
            if not type_dir.is_dir():
                continue

            report_file = type_dir / f"{report_id}.json"
            if not report_file.exists():
                continue

            with open(report_file, "r", encoding="utf-8") as f:
                report_data = json.load(f)

            report_format = str(report_data.get("format", "JSON")).strip().lower()
            ext_map = {
                "pdf": ("pdf", "application/pdf"),
                "csv": ("csv", "text/csv; charset=utf-8"),
                "xls": ("xls", "application/vnd.ms-excel"),
                "json": ("json", "application/json"),
            }
            export_ext, mime_type = ext_map.get(report_format, ("json", "application/json"))
            export_file = type_dir / f"{report_id}.{export_ext}"
            if not export_file.exists():
                export_file = report_file
                export_ext = "json"
                mime_type = "application/json"

            return send_from_directory(
                export_file.parent,
                export_file.name,
                as_attachment=True,
                download_name=f"{report_id}.{export_ext}",
            )

        return jsonify({"error": "Report not found"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Global search endpoint

@app.route("/api/search", methods=["GET"])
def global_search():
    """
    Advanced search across incidents, reports, and cameras.
    Query params:
      - q: text query (optional)
      - type: event type (incident, report, camera, violence, car_crash, etc.)
      - camera: camera id (optional)
      - status: incident status (active, resolved, etc.)
      - start: start timestamp (ISO8601, optional)
      - end: end timestamp (ISO8601, optional)
    """
    try:
        query = request.args.get("q", "").lower()
        event_type = request.args.get("type")
        camera_id = request.args.get("camera")
        status = request.args.get("status")
        start = request.args.get("start")
        end = request.args.get("end")
        results = []

        # Helper: parse ISO8601 timestamps
        def parse_time(ts):
            from datetime import datetime
            try:
                return datetime.fromisoformat(ts)
            except Exception:
                return None

        # Search incidents
        incidents = get_incidents()
        for incident in incidents:
            # Filter by type
            if event_type and event_type not in (incident.get("type", "") or incident.get("event", "")):
                continue
            # Filter by camera
            if camera_id and camera_id != incident.get("camera", ""):
                continue
            # Filter by status
            if status and status != incident.get("status", ""):
                continue
            # Filter by time range
            if start or end:
                ts = incident.get("timestamp")
                if ts:
                    t = parse_time(ts) if isinstance(ts, str) else None
                    if start:
                        t0 = parse_time(start)
                        if t and t0 and t < t0:
                            continue
                    if end:
                        t1 = parse_time(end)
                        if t and t1 and t > t1:
                            continue
            # Filter by query
            if query and not (
                query in (incident.get("type", "").lower()) or
                query in (incident.get("location", "").lower()) or
                query in (incident.get("camera", "").lower())
            ):
                continue
            results.append({
                "id": incident.get("id", ""),
                "type": "incident",
                "title": incident.get("type", "Unknown Incident"),
                "subtitle": f"{incident.get('location', 'Unknown')} | {incident.get('camera', 'Unknown')}",
                "timestamp": incident.get("timestamp", ""),
                "severity": incident.get("severity", "")
            })

        # Search reports
        reports_dir = PROJECT_ROOT / "backend" / "reports"
        if reports_dir.exists():
            for report_type_dir in reports_dir.iterdir():
                if report_type_dir.is_dir():
                    for report_file in report_type_dir.glob("*.json"):
                        try:
                            with open(report_file, "r", encoding="utf-8") as f:
                                report = json.load(f)
                            if event_type and event_type != report.get("type", ""):
                                continue
                            if query and not (
                                query in report.get("name", "").lower() or
                                query in report.get("type", "").lower()
                            ):
                                continue
                            results.append({
                                "id": report.get("id", ""),
                                "type": "report",
                                "title": report.get("name", "Unknown Report"),
                                "subtitle": f"{report.get('type', 'Unknown').title()} Report | Generated by {report.get('generated_by', 'Unknown')}",
                                "timestamp": report.get("generated_at", "")
                            })
                        except:
                            pass

        # Search cameras
        camera_states = get_all_camera_states()
        for camera in camera_states:
            cam_id = camera.get("camera_id", "")
            if camera_id and camera_id != cam_id:
                continue
            if event_type and event_type != camera.get("event", ""):
                continue
            if query and query not in cam_id.lower():
                continue
            results.append({
                "id": cam_id,
                "type": "camera",
                "title": cam_id,
                "subtitle": f"Status: {camera.get('event', 'normal').title()} | {camera.get('last_update', '')}",
                "status": camera.get("event", "normal")
            })

        # Limit results to 50
        results = results[:50]
        return jsonify({"results": results, "count": len(results)})
    except Exception as e:
        return jsonify({"error": str(e), "results": []}), 500


# --- WebSocket (SocketIO) Real-Time Events ---
@socketio.on('connect')
def handle_connect():
    print(f"[WebSocket] Client connected: {request.sid}")
    emit('connected', {'message': 'WebSocket connection established'})

@socketio.on('disconnect')
def handle_disconnect():
    print(f"[WebSocket] Client disconnected: {request.sid}")

# Demo: emit incident update
def emit_incident_update(incident):
    socketio.emit('incident_update', incident)

# Demo: emit camera status update
def emit_camera_update(camera_state):
    socketio.emit('camera_update', camera_state)

# Example: Hook into incident creation (add_incident) and camera state update to emit events
# (In production, call emit_incident_update and emit_camera_update in the relevant service logic)

if __name__ == "__main__":
    print("Starting VIGIL Backend on http://127.0.0.1:5000")
    print("Loading video dataset...")
    print("Initializing cameras...")
    print("Starting live camera simulator...")
    start_simulator()
    print("System ready - cameras are now live")
    import sys, os
    print(f"[BOOT] sys.executable={sys.executable}")
    print(f"[BOOT] WERKZEUG_RUN_MAIN={os.getenv('WERKZEUG_RUN_MAIN')}")
    print(f"[BOOT] app.debug={app.debug}")
    socketio.run(app, host="0.0.0.0", port=5000, debug=False, use_reloader=False)

