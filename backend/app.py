from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

from flask import Flask, abort, g, request, send_from_directory
from flask_cors import CORS
from flask_socketio import SocketIO
from prometheus_client import CollectorRegistry, Counter, Summary

from backend.ai.model_registry_service import ModelRegistryService
from backend.api.auth_routes import auth_bp
from backend.api.camera_routes import camera_bp
from backend.api.common import register_error_handlers
from backend.api.demo_request_routes import demo_bp
from backend.api.incident_routes import incident_bp
from backend.api.logging_context import (
    begin_request_context,
    configure_logging,
    current_request_id,
    log_extra,
    request_elapsed_ms,
)
from backend.api.model_routes import model_bp
from backend.api.report_routes import report_bp
from backend.api.socket_events import register_socket_events
from backend.api.stream_routes import stream_bp
from backend.api.system_routes import system_bp
from backend.config import DEFAULT_CAMERAS, MEDIA_ROOT
from backend.db import Base, get_engine
from backend.runtime_profiles import resolve_runtime_profile
from backend.runtime_security import (
    get_customer_auth_secret_error,
    get_forbidden_auth_secret_error,
)
from backend.services.camera_manager import get_offline_mode_state, set_offline_mode_state
from backend.services.camera_source_service import CameraSourceService
from backend.services.demo_seed_service import ensure_demo_users
from backend.services.health_service import HealthService
from backend.services.report_service import ReportService

logger = configure_logging()

_METRICS_REGISTRY = CollectorRegistry()
REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
    registry=_METRICS_REGISTRY,
)
REQUEST_LATENCY = Summary(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["path"],
    registry=_METRICS_REGISTRY,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VIDEO_DIR = PROJECT_ROOT / "Videos"
SYSTEM_START_TS = time.time()
RUNTIME_BOOT_ID = uuid.uuid4().hex


def _parse_cors_origins() -> list[str] | str:
    raw = os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5000,http://127.0.0.1:5000",
    ).strip()
    if raw == "*":
        return "*"
    return [item.strip() for item in raw.split(",") if item.strip()]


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


PROFILE = resolve_runtime_profile(default="customer_local")
RUNTIME_MODE = PROFILE.name
os.environ.setdefault("VIGIL_MODE", RUNTIME_MODE)

ALLOWED_ORIGINS = _parse_cors_origins()
FAST_BOOT = _bool_env("FAST_BOOT", False) or _bool_env("UNIT_TEST", False)
LEGACY_DISABLE_SIMULATOR = _bool_env("DISABLE_SIMULATOR", False)
OFFLINE_MODE_DEFAULT = _bool_env("OFFLINE_MODE_DEFAULT", PROFILE.offline_mode_default)
ONLINE_MODE_LOCKED = _bool_env("ONLINE_MODE_LOCKED", PROFILE.online_mode_locked)
DEMO_MODE = _bool_env("DEMO_MODE", PROFILE.demo_mode)
SEED_DEMO_USERS = _bool_env("SEED_DEMO_USERS", PROFILE.seed_demo_users)
ALLOW_SELF_REGISTER = _bool_env("ALLOW_SELF_REGISTER", PROFILE.allow_self_register)
PROTECT_DEMO_BOOKING_CREATE = _bool_env(
    "PROTECT_DEMO_BOOKING_CREATE",
    PROFILE.protect_demo_booking_create,
)
AUTH_TOKEN_TTL_SECONDS = _int_env("AUTH_TOKEN_TTL_SECONDS", 60 * 60 * 8)
DEMO_FEATURES_ENABLED = _bool_env("DEMO_FEATURES_ENABLED", PROFILE.demo_features_enabled)
DEMO_AUTH_ENABLED = _bool_env("DEMO_AUTH_ENABLED", PROFILE.demo_auth_enabled)
SIMULATOR_ENABLED = _bool_env("SIMULATOR_ENABLED", PROFILE.simulator_enabled) and not LEGACY_DISABLE_SIMULATOR
AUTO_START_SOURCES = _bool_env("AUTO_START_SOURCES", False)
SYNC_BUNDLED_VIDEO_SOURCES = _bool_env(
    "SYNC_BUNDLED_VIDEO_SOURCES",
    not _bool_env("UNIT_TEST", False) and RUNTIME_MODE != "pi_lite",
)


def _resolve_auth_secret() -> str:
    secret = (os.getenv("AUTH_SECRET_KEY") or os.getenv("FLASK_SECRET_KEY") or "").strip()
    forbidden_secret_error = get_forbidden_auth_secret_error(secret)
    if forbidden_secret_error:
        raise RuntimeError(forbidden_secret_error)

    if not secret:
        if FAST_BOOT or _bool_env("UNIT_TEST", False):
            generated = uuid.uuid4().hex
            logger.warning(
                "AUTH_SECRET_KEY is not set; using a generated temporary secret for FAST_BOOT/UNIT_TEST mode."
            )
            return generated
        if RUNTIME_MODE == "demo_local":
            generated = uuid.uuid4().hex
            logger.warning(
                "AUTH_SECRET_KEY is not set; using a generated temporary secret for demo_local mode."
            )
            return generated
        raise RuntimeError(
            f"AUTH_SECRET_KEY must be set for VIGIL_MODE={RUNTIME_MODE}. "
            "Temporary auth secrets are only allowed in demo_local, FAST_BOOT, or UNIT_TEST mode."
        )

    if PROFILE.requires_persistent_auth_secret:
        customer_secret_error = get_customer_auth_secret_error(secret)
        if customer_secret_error:
            raise RuntimeError(customer_secret_error)
    return secret


AUTH_SECRET_KEY = _resolve_auth_secret()

app = Flask(__name__)
app.config["SECRET_KEY"] = AUTH_SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = _int_env("MAX_UPLOAD_MB", 200) * 1024 * 1024
app.config["AUTH_TOKEN_TTL_SECONDS"] = AUTH_TOKEN_TTL_SECONDS
app.config["VIGIL_RUNTIME_MODE"] = RUNTIME_MODE
app.config["VIGIL_BOOT_ID"] = RUNTIME_BOOT_ID
app.config["VIGIL_SYSTEM_START_TS"] = SYSTEM_START_TS

CORS(app, resources={r"/*": {"origins": ALLOWED_ORIGINS}})
socketio = SocketIO(app, cors_allowed_origins=ALLOWED_ORIGINS, async_mode="threading")


@app.before_request
def _before_request():
    begin_request_context()
    g.current_user = None


@app.after_request
def _after_request(response):
    elapsed_ms = request_elapsed_ms()
    try:
        REQUEST_LATENCY.labels(request.path).observe(max(elapsed_ms / 1000.0, 0.0))
        REQUEST_COUNT.labels(request.method, request.path, response.status_code).inc()
    except Exception:
        pass

    response.headers.setdefault("X-Request-ID", current_request_id())
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")

    logger.info(
        "request_complete method=%s path=%s status=%s duration_ms=%.1f",
        request.method,
        request.path,
        response.status_code,
        elapsed_ms,
        extra=log_extra(),
    )
    return response


ENGINE = get_engine()
DB_AUTO_CREATE = FAST_BOOT
if os.getenv("DB_AUTO_CREATE", "").strip() == "1":
    logger.warning(
        "DB_AUTO_CREATE is ignored in runtime mode. Use Alembic migrations instead to manage schema changes."
    )
if DB_AUTO_CREATE:
    logger.info("FAST_BOOT enabled: applying SQLAlchemy metadata create_all() for test/demo runtime.")
    Base.metadata.create_all(ENGINE)


if SEED_DEMO_USERS and RUNTIME_MODE == "demo_local":
    try:
        seeded = ensure_demo_users()
        logger.info(
            "Demo users ensured (created=%s updated=%s total=%s)",
            seeded["created"],
            seeded["updated"],
            seeded["total"],
        )
    except Exception as exc:
        logger.error("Failed to ensure demo users: %s", exc)
elif SEED_DEMO_USERS:
    logger.warning("SEED_DEMO_USERS is ignored outside demo_local mode.")


def _warn_if_no_admin_in_customer_local() -> None:
    """Catch the most embarrassing first-login footgun in production mode.

    `customer_local` does NOT seed demo users, so a clean DB has zero admin
    accounts. The login screen then returns a generic "invalid credentials"
    error which looks like a broken deploy. Surface a loud warning at boot
    so the operator knows to run `scripts/user_admin.py create`.
    """
    if RUNTIME_MODE != "customer_local" or FAST_BOOT or _bool_env("UNIT_TEST", False):
        return
    try:
        from sqlalchemy import func, select
        from backend.db import User, get_session
        Session = get_session()
        with Session() as session:
            admin_count = session.scalar(
                select(func.count()).select_from(User).where(User.role == "admin")
            )
        if not admin_count:
            logger.warning(
                "customer_local has zero admin users — first login will fail. "
                "Run `python -m scripts.user_admin create` to provision one."
            )
    except Exception as exc:
        logger.debug("Admin-user precheck skipped: %s", exc)


_warn_if_no_admin_in_customer_local()


if not FAST_BOOT:
    from backend.ai.inference import run_inference
    from backend.services.incident_service import process_video
else:
    def run_inference(*args, **kwargs):
        return {
            "event": "none",
            "confidence": 0.0,
            "model": "mock",
            "latency_ms": 1,
            "timestamp": time.time(),
        }

    def process_video(camera_id: str, video_path: str, **kwargs):
        return run_inference(video_path, camera_id=camera_id)


camera_service = CameraSourceService(
    project_root=PROJECT_ROOT,
    video_dir=VIDEO_DIR,
    default_cameras=DEFAULT_CAMERAS,
    runtime_mode=RUNTIME_MODE,
    simulator_enabled=SIMULATOR_ENABLED,
    auto_start_sources=AUTO_START_SOURCES and not FAST_BOOT,
)
health_service = HealthService(project_root=PROJECT_ROOT, system_start_ts=SYSTEM_START_TS)
report_service = ReportService(project_root=PROJECT_ROOT)
model_registry_service = ModelRegistryService(
    project_root=PROJECT_ROOT,
    runtime_mode=RUNTIME_MODE,
    fast_boot=FAST_BOOT,
    unit_test=_bool_env("UNIT_TEST", False),
)

app.extensions["vigil"] = {
    "profile": PROFILE,
    "runtime_mode": RUNTIME_MODE,
    "flags": {
        "demo_mode": DEMO_MODE,
        "demo_features_enabled": DEMO_FEATURES_ENABLED,
        "demo_auth_enabled": DEMO_AUTH_ENABLED,
        "seed_demo_users": SEED_DEMO_USERS,
        "allow_self_register": ALLOW_SELF_REGISTER,
        "protect_demo_booking_create": PROTECT_DEMO_BOOKING_CREATE,
        "offline_mode_default": OFFLINE_MODE_DEFAULT,
        "online_mode_locked": ONLINE_MODE_LOCKED,
        "simulator_enabled": SIMULATOR_ENABLED,
        "sync_bundled_video_sources": SYNC_BUNDLED_VIDEO_SOURCES,
    },
    "project_root": PROJECT_ROOT,
    "video_dir": VIDEO_DIR,
    "media_root": MEDIA_ROOT,
    "camera_service": camera_service,
    "health_service": health_service,
    "report_service": report_service,
    "model_registry_service": model_registry_service,
    "process_video": process_video,
    "run_inference": run_inference,
    "metrics_registry": _METRICS_REGISTRY,
    "socketio": socketio,
    "simulator": None,
}

model_registry_service.ensure_registry_rows()
model_registry_service.validate_startup_models()
camera_service.ensure_catalog_rows()
if SYNC_BUNDLED_VIDEO_SOURCES:
    bundled_video_sync = camera_service.sync_bundled_video_sources(limit=len(DEFAULT_CAMERAS))
    logger.info(
        "Bundled repo videos synced (videos_found=%s assigned=%s created=%s updated=%s)",
        bundled_video_sync["videos_found"],
        bundled_video_sync["assigned"],
        bundled_video_sync["created"],
        bundled_video_sync["updated"],
    )
camera_service.ensure_runtime_states()
camera_service.ensure_media_dirs()
camera_service.boot_sources()

set_offline_mode_state(OFFLINE_MODE_DEFAULT)
if ONLINE_MODE_LOCKED and get_offline_mode_state():
    set_offline_mode_state(False)
logger.info(
    "Startup mode: %s (runtime=%s, simulator_enabled=%s, online_lock=%s)",
    "offline" if get_offline_mode_state() else "online",
    RUNTIME_MODE,
    SIMULATOR_ENABLED,
    ONLINE_MODE_LOCKED,
)
logger.info(
    "SINGLE-INSTANCE MODE: rate-limit, smoothing and SocketIO state are "
    "process-local. Run exactly one task with gunicorn --workers 1 (scale with "
    "--threads). Do NOT enable autoscaling until this state moves to Redis."
)


def start_simulator():
    camera_service.ensure_runtime_states()
    if not SIMULATOR_ENABLED:
        logger.info("[SIM] Simulator disabled for runtime profile %s.", RUNTIME_MODE)
        return None
    if FAST_BOOT:
        logger.info("[SIM] Simulator skipped in FAST_BOOT/UNIT_TEST mode.")
        return None

    simulator = app.extensions["vigil"].get("simulator")
    if simulator is None:
        from backend.services.camera_simulator import CameraSimulator

        simulator = CameraSimulator(
            camera_ids=DEFAULT_CAMERAS,
            video_dir=VIDEO_DIR,
            rotation_interval=5,
            violence_probability=0.15,
        )
        app.extensions["vigil"]["simulator"] = simulator

    if not simulator.running:
        simulator.start()
        logger.info("[SIM] CameraSimulator started.")
    return simulator


def emit_incident_update(incident):
    socketio.emit("incident_update", incident)


def emit_camera_update(camera_state):
    socketio.emit("camera_update", camera_state)


for blueprint in (
    system_bp,
    auth_bp,
    camera_bp,
    stream_bp,
    incident_bp,
    report_bp,
    demo_bp,
    model_bp,
):
    app.register_blueprint(blueprint)

register_socket_events(socketio, logger)
register_error_handlers(app, logger)

FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
_RESERVED_API_PREFIXES = ("api", "auth", "videos", "socket.io", "metrics")


def register_frontend_routes(flask_app: Flask, dist_dir: Path | None = None) -> None:
    """Serve the built React SPA from Flask on the same origin when frontend/dist exists."""

    def _dist_root() -> Path:
        configured = flask_app.config.get("FRONTEND_DIST_DIR")
        if configured:
            return Path(configured)
        return dist_dir or FRONTEND_DIST_DIR

    @flask_app.route("/", defaults={"asset_path": ""}, methods=["GET"])
    @flask_app.route("/<path:asset_path>", methods=["GET"])
    def serve_frontend(asset_path: str):
        normalized = asset_path.lstrip("/")
        first_segment = normalized.split("/", 1)[0]
        if first_segment in _RESERVED_API_PREFIXES:
            abort(404)

        root = _dist_root()
        index_file = root / "index.html"
        if not index_file.is_file():
            abort(404)

        if normalized:
            candidate = (root / normalized).resolve()
            try:
                candidate.relative_to(root.resolve())
            except ValueError:
                abort(404)
            if candidate.is_file():
                return send_from_directory(root, normalized)

        return send_from_directory(root, "index.html")


register_frontend_routes(app)


if __name__ == "__main__":
    print("Starting VIGIL Backend on http://127.0.0.1:5000")
    print(f"Runtime profile: {RUNTIME_MODE}")
    print("Initializing camera/source catalog...")
    camera_service.ensure_catalog_rows()
    if SYNC_BUNDLED_VIDEO_SOURCES:
        bundled_video_sync = camera_service.sync_bundled_video_sources(limit=len(DEFAULT_CAMERAS))
        print(
            "Bundled repo videos synced: "
            f"{bundled_video_sync['assigned']} camera source(s) from {bundled_video_sync['videos_found']} video file(s)."
        )
    camera_service.ensure_runtime_states()
    camera_service.ensure_media_dirs()
    camera_service.boot_sources()
    if SIMULATOR_ENABLED:
        print("Simulator sources may be started explicitly through /api/sources.")
    else:
        print("Simulator sources are disabled for this profile.")
    print("System ready")
    socketio.run(
        app,
        host="0.0.0.0",
        port=5000,
        debug=False,
        use_reloader=False,
        allow_unsafe_werkzeug=True,
    )
