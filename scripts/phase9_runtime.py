from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any
from urllib.parse import urljoin

import requests
from werkzeug.security import generate_password_hash

REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class ApiResponse:
    status_code: int
    headers: dict[str, str]
    body: bytes
    payload: Any = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    @property
    def text(self) -> str:
        try:
            return self.body.decode("utf-8", errors="replace")
        except Exception:
            return ""

    def json(self) -> Any:
        if self.payload is not None:
            return self.payload
        return json.loads(self.text)


class FlaskClientAdapter:
    def __init__(self, client):
        self.client = client

    def request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json_body: dict | None = None,
        form_data: dict[str, Any] | None = None,
        files: dict[str, tuple[str, bytes, str]] | None = None,
    ) -> ApiResponse:
        request_kwargs: dict[str, Any] = {
            "method": method.upper(),
            "headers": headers or {},
        }
        if files:
            data = dict(form_data or {})
            for field_name, (filename, content, content_type) in files.items():
                data[field_name] = (io.BytesIO(content), filename, content_type)
            request_kwargs["data"] = data
            request_kwargs["content_type"] = "multipart/form-data"
        elif json_body is not None:
            request_kwargs["json"] = json_body
        elif form_data is not None:
            request_kwargs["data"] = form_data

        response = self.client.open(path, **request_kwargs)
        payload = None
        try:
            payload = response.get_json(silent=True)
        except Exception:
            payload = None
        return ApiResponse(
            status_code=response.status_code,
            headers=dict(response.headers),
            body=response.get_data(),
            payload=payload,
        )


class RequestsClientAdapter:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/") + "/"
        self.session = requests.Session()

    def request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json_body: dict | None = None,
        form_data: dict[str, Any] | None = None,
        files: dict[str, tuple[str, bytes, str]] | None = None,
    ) -> ApiResponse:
        url = path if path.startswith("http") else urljoin(self.base_url, path.lstrip("/"))
        requests_files = None
        if files:
            requests_files = {
                name: (filename, io.BytesIO(content), content_type)
                for name, (filename, content, content_type) in files.items()
            }
        response = self.session.request(
            method=method.upper(),
            url=url,
            headers=headers or {},
            json=json_body,
            data=form_data,
            files=requests_files,
            timeout=60,
        )
        payload = None
        try:
            payload = response.json()
        except Exception:
            payload = None
        return ApiResponse(
            status_code=response.status_code,
            headers=dict(response.headers),
            body=response.content,
            payload=payload,
        )


def clear_backend_modules() -> None:
    for name in list(sys.modules):
        if name.startswith("backend"):
            sys.modules.pop(name, None)


def bootstrap_in_process(
    mode: str,
    *,
    temp_root: Path,
    env_overrides: dict[str, str] | None = None,
) -> tuple[Any, FlaskClientAdapter, dict[str, str]]:
    auth_secret = f"phase9-{mode}-validation-secret-123456"
    db_path = temp_root / f"{mode}.db"
    media_root = temp_root / "media"
    reports_root = temp_root / "reports"
    videos_root = temp_root / "Videos"

    for path in (media_root, reports_root, videos_root):
        path.mkdir(parents=True, exist_ok=True)

    env_values = {
        "VIGIL_MODE": mode,
        "AUTH_SECRET_KEY": auth_secret,
        "DATABASE_URL": f"sqlite:///{db_path}",
        "UNIT_TEST": "1",
        "FAST_BOOT": "1",
        "DB_AUTO_CREATE": "1",
        "DISABLE_SIMULATOR": "1",
        "SEED_DEMO_USERS": "1" if mode == "demo_local" else "0",
        "ALLOW_SELF_REGISTER": "0",
        "VIGIL_MEDIA_ROOT": str(media_root),
    }
    if env_overrides:
        env_values.update({key: str(value) for key, value in env_overrides.items()})

    for key, value in env_values.items():
        os.environ[key] = value

    clear_backend_modules()
    module = importlib.import_module("backend.app")

    camera_service = module.app.extensions["vigil"]["camera_service"]
    camera_service.media_root = media_root.resolve()
    camera_service.uploads_dir = (media_root / "uploads").resolve()
    camera_service.live_dir = (media_root / "live").resolve()
    camera_service.incidents_dir = (media_root / "incidents").resolve()
    camera_service.video_dir = videos_root.resolve()
    camera_service.legacy_video_dir = videos_root.resolve()
    camera_service.ensure_media_dirs()

    report_service = module.app.extensions["vigil"]["report_service"]
    report_service.reports_dir = reports_root.resolve()
    report_service.reports_dir.mkdir(parents=True, exist_ok=True)

    module.VIDEO_DIR = videos_root.resolve()
    module.app.extensions["vigil"]["video_dir"] = videos_root.resolve()
    module.app.extensions["vigil"]["media_root"] = media_root.resolve()

    credentials = {
        "email": "admin@vigil.com",
        "password": "admin123",
        "role": "admin",
    }
    if mode != "demo_local":
        credentials = ensure_validation_admin_user(
            module=module,
            email="validator.admin@vigil.local",
            password=auth_secret,
        )

    return module, FlaskClientAdapter(module.app.test_client()), credentials


def teardown_in_process(module: Any | None = None) -> None:
    try:
        if module is not None:
            state = module.app.extensions.get("vigil", {})
            camera_service = state.get("camera_service")
            if camera_service is not None:
                for source in list(camera_service.list_sources()):
                    source_id = source.get("id")
                    if source_id:
                        try:
                            camera_service.stop_source(str(source_id), silent=True)
                        except Exception:
                            pass
    except Exception:
        pass

    try:
        from backend.db import get_engine

        get_engine().dispose()
    except Exception:
        pass

    try:
        from backend.db.engine import _engine_for_url, _sessionmaker_for_url

        _sessionmaker_for_url.cache_clear()
        _engine_for_url.cache_clear()
    except Exception:
        pass

    clear_backend_modules()


def ensure_validation_admin_user(module: Any, *, email: str, password: str) -> dict[str, str]:
    from backend.db import User, get_session

    Session = get_session()
    with Session() as session:
        user = session.query(User).filter_by(email=email).first()
        if user is None:
            user = User(
                id="phase9-validation-admin",
                name="Phase 9 Validation Admin",
                email=email,
                password_hash=generate_password_hash(password),
                role="admin",
                status="active",
            )
            session.add(user)
        else:
            user.name = "Phase 9 Validation Admin"
            user.password_hash = generate_password_hash(password)
            user.role = "admin"
            user.status = "active"
        session.commit()

    return {
        "email": email,
        "password": password,
        "role": "admin",
    }


def login(adapter: FlaskClientAdapter | RequestsClientAdapter, credentials: dict[str, str]) -> tuple[str, dict[str, str], dict]:
    response = adapter.request(
        "POST",
        "/auth/login",
        json_body={
            "email": credentials["email"],
            "password": credentials["password"],
            "role": credentials["role"],
        },
    )
    if response.status_code != 200:
        raise RuntimeError(f"Login failed: HTTP {response.status_code} {response.text}")
    payload = response.json()
    token = str(payload["token"])
    return token, {"Authorization": f"Bearer {token}"}, payload


def generate_test_video(path: Path, *, duration_seconds: int = 4) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=640x360:rate=15",
        "-t",
        str(duration_seconds),
        "-pix_fmt",
        "yuv420p",
        str(path),
    ]
    subprocess.run(command, check=True, timeout=90)
    return path


def wait_for(predicate, *, timeout_seconds: float = 20.0, poll_seconds: float = 0.5):
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(poll_seconds)
    return None


def write_json_report(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


@contextlib.contextmanager
def managed_temp_dir(prefix: str):
    """Tempdir context that disposes SQLAlchemy engines and tolerates Windows
    file-locking quirks so SQLite WAL files don't crash teardown.
    """
    tmp = tempfile.mkdtemp(prefix=prefix)
    try:
        yield tmp
    finally:
        try:
            from backend.db.engine import dispose_engine_cache

            dispose_engine_cache()
        except Exception:
            pass
        try:
            shutil.rmtree(tmp, ignore_errors=True)
        except Exception:
            pass
