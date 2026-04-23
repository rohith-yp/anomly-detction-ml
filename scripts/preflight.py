from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from sqlalchemy.engine import make_url

from backend.runtime_security import (
    CUSTOMER_AUTH_SECRET_MIN_LENGTH,
    get_customer_auth_secret_error,
    get_forbidden_auth_secret_error,
)
from backend.runtime_database import (
    default_sqlite_database_url,
    get_customer_database_error,
    normalize_database_url,
)
from backend.runtime_profiles import valid_runtime_modes

REPO_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_ROOT = REPO_ROOT / "frontend"
BACKEND_ROOT = REPO_ROOT / "backend"


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


def _runtime_mode(explicit_mode: str | None) -> str:
    raw = (explicit_mode or os.getenv("VIGIL_MODE") or "").strip().lower()
    if raw in valid_runtime_modes():
        return raw
    if raw:
        return "customer_local"
    if str(os.getenv("DEMO_MODE", "")).strip().lower() in {"1", "true", "yes", "on"}:
        return "demo_local"
    return "customer_local"


def _run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    resolved_args = list(args)
    executable = resolved_args[0]

    if os.name == "nt" and Path(executable).suffix == "":
        for candidate in (executable, f"{executable}.cmd", f"{executable}.exe", f"{executable}.bat"):
            resolved = shutil.which(candidate)
            if resolved:
                resolved_args[0] = resolved
                break

    try:
        return subprocess.run(
            resolved_args,
            cwd=str(cwd or REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        return subprocess.CompletedProcess(
            args=resolved_args,
            returncode=1,
            stdout="",
            stderr=str(exc),
        )


def _local_bin(name: str) -> Path | None:
    bin_dir = FRONTEND_ROOT / "node_modules" / ".bin"
    candidates = [bin_dir / name]
    if os.name == "nt":
        candidates.insert(0, bin_dir / f"{name}.cmd")
        candidates.insert(1, bin_dir / f"{name}.ps1")
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _display_database_url(raw_url: str) -> str:
    normalized = normalize_database_url(raw_url)
    if not normalized:
        return normalized
    try:
        return make_url(normalized).render_as_string(hide_password=True)
    except Exception:
        return normalized


def _check_python() -> CheckResult:
    version = sys.version_info
    if version < (3, 10):
        return CheckResult("python", False, f"Python 3.10+ required, found {sys.version.split()[0]}")
    return CheckResult("python", True, f"{sys.executable} ({sys.version.split()[0]})")


def _check_node() -> list[CheckResult]:
    results: list[CheckResult] = []

    node = _run(["node", "--version"])
    if node.returncode != 0:
        results.append(CheckResult("node", False, "Node.js is not available on PATH"))
        return results

    npm = _run(["npm", "--version"])
    if npm.returncode != 0:
        results.append(CheckResult("node", False, f"node {node.stdout.strip()}, but npm is not available on PATH"))
        return results

    results.append(CheckResult("node", True, f"{node.stdout.strip()} / npm {npm.stdout.strip()}"))
    return results


def _check_ffmpeg() -> CheckResult:
    ffmpeg = _run(["ffmpeg", "-version"])
    if ffmpeg.returncode != 0:
        return CheckResult("ffmpeg", False, "FFmpeg is not available on PATH")
    first_line = (ffmpeg.stdout or ffmpeg.stderr).splitlines()[0].strip()
    return CheckResult("ffmpeg", True, first_line)


def _check_frontend_tooling() -> list[CheckResult]:
    results: list[CheckResult] = []

    if not FRONTEND_ROOT.exists():
        return [CheckResult("frontend", False, f"Frontend directory missing: {FRONTEND_ROOT}")]

    required = {
        "tsc": "TypeScript toolchain is missing. Run npm install in the frontend directory.",
        "eslint": "ESLint toolchain is missing. Run npm install in the frontend directory.",
        "vite": "Vite toolchain is missing. Run npm install in the frontend directory.",
    }
    for binary, failure in required.items():
        path = _local_bin(binary)
        results.append(
            CheckResult(
                f"frontend:{binary}",
                path is not None,
                str(path) if path is not None else failure,
            )
        )

    required_files = [
        FRONTEND_ROOT / "package.json",
        FRONTEND_ROOT / "package-lock.json",
        FRONTEND_ROOT / "tsconfig.json",
        FRONTEND_ROOT / "vite.config.ts",
    ]
    missing = [str(path.relative_to(REPO_ROOT)) for path in required_files if not path.exists()]
    results.append(
        CheckResult(
            "frontend:files",
            not missing,
            "active frontend config present" if not missing else f"Missing frontend files: {', '.join(missing)}",
        )
    )
    return results


def _check_runtime_env(mode: str) -> list[CheckResult]:
    results: list[CheckResult] = [CheckResult("mode", True, mode)]

    secret = (os.getenv("AUTH_SECRET_KEY") or os.getenv("FLASK_SECRET_KEY") or "").strip()
    forbidden_secret_error = get_forbidden_auth_secret_error(secret)
    if forbidden_secret_error:
        results.append(
            CheckResult("auth-secret", False, forbidden_secret_error)
        )
    elif mode in {"customer_local", "pi_lite"}:
        customer_secret_error = get_customer_auth_secret_error(secret)
        if customer_secret_error:
            results.append(CheckResult("auth-secret", False, customer_secret_error))
        else:
            results.append(
                CheckResult(
                    "auth-secret",
                    True,
                    f"AUTH_SECRET_KEY satisfies the non-demo secret policy ({CUSTOMER_AUTH_SECRET_MIN_LENGTH}+ characters).",
                )
            )
    elif mode == "demo_local" and not secret:
        results.append(
            CheckResult(
                "auth-secret",
                True,
                "No AUTH_SECRET_KEY set; demo_local may generate a temporary secret at startup.",
            )
        )
    else:
        results.append(CheckResult("auth-secret", True, "AUTH_SECRET_KEY is set"))

    database_url = (os.getenv("DATABASE_URL") or "").strip()
    if database_url and ("<" in database_url or ">" in database_url):
        results.append(
            CheckResult(
                "database-url",
                False,
                "DATABASE_URL still contains placeholder angle brackets. Remove '<' and '>' and use the real PostgreSQL username/password values.",
            )
        )
        return results

    database_policy_error = get_customer_database_error(mode, database_url)
    if database_policy_error:
        results.append(CheckResult("database-url", False, database_policy_error))
    else:
        fallback_mode = "demo_local" if mode == "demo_local" else mode
        fallback_db = default_sqlite_database_url()
        detail = _display_database_url(database_url) if database_url else f"DATABASE_URL not set; {fallback_mode} will default to {fallback_db}"
        if database_url and any(char in database_url for char in ("#", "@", ":", "/", "?")):
            detail = f"{detail} (If your password contains reserved URL characters, percent-encode it, for example '#' becomes '{quote('#', safe='')}')"
        results.append(CheckResult("database-url", True, detail))
    return results


def _check_db(mode: str) -> CheckResult:
    try:
        from sqlalchemy import text
        from backend.db.engine import get_engine

        previous_mode = os.getenv("VIGIL_MODE")
        os.environ["VIGIL_MODE"] = mode
        try:
            engine = get_engine()
        finally:
            if previous_mode is None:
                os.environ.pop("VIGIL_MODE", None)
            else:
                os.environ["VIGIL_MODE"] = previous_mode

        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return CheckResult("database", True, engine.url.render_as_string(hide_password=True))
    except Exception as exc:
        raw = str(exc).strip()
        lowered = raw.lower()
        database_url = normalize_database_url((os.getenv("DATABASE_URL") or "").strip())

        if "password authentication failed" in lowered:
            detail = (
                "Unable to connect to PostgreSQL: password authentication failed. "
                "Check DATABASE_URL username/password and confirm that the target user can log in."
            )
        elif "connection refused" in lowered or "could not connect to server" in lowered:
            detail = (
                "Unable to connect to PostgreSQL: the server is unreachable or not accepting connections. "
                "Confirm PostgreSQL is running and that DATABASE_URL points to the correct host and port."
            )
        elif "does not exist" in lowered and "database" in lowered:
            detail = (
                "Unable to connect to PostgreSQL: the target database does not exist. "
                "Create the database referenced by DATABASE_URL, then rerun preflight."
            )
        elif database_url.startswith("postgresql+psycopg://"):
            detail = f"Unable to connect to PostgreSQL using DATABASE_URL. {raw}"
        else:
            detail = raw

        return CheckResult("database", False, detail)


def _check_writable_paths() -> list[CheckResult]:
    results: list[CheckResult] = []
    try:
        from backend.config import MEDIA_INCIDENTS_DIR, MEDIA_LIVE_DIR, MEDIA_UPLOADS_DIR

        media_paths = [MEDIA_UPLOADS_DIR, MEDIA_LIVE_DIR, MEDIA_INCIDENTS_DIR]
    except Exception:
        media_paths = [
            BACKEND_ROOT / "media" / "uploads",
            BACKEND_ROOT / "media" / "live",
            BACKEND_ROOT / "media" / "incidents",
        ]
    writable_paths = [
        BACKEND_ROOT / "data",
        BACKEND_ROOT / "reports",
        BACKEND_ROOT / "models" / "retrained",
        *media_paths,
    ]
    for path in writable_paths:
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".preflight-write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            results.append(CheckResult(f"writable:{path.relative_to(REPO_ROOT)}", True, "write test succeeded"))
        except Exception as exc:
            results.append(CheckResult(f"writable:{path.relative_to(REPO_ROOT)}", False, str(exc)))
    return results


def _check_model_artifacts(mode: str) -> list[CheckResult]:
    rows: list[dict] = []
    try:
        from backend.ai.model_registry_service import ModelRegistryService

        service = ModelRegistryService(
            project_root=REPO_ROOT,
            runtime_mode=mode,
            fast_boot=True,
            unit_test=True,
        )
        rows = service.list_models()
    except Exception:
        rows = []

    if not rows:
        try:
            from backend.db.catalog import default_model_rows
        except Exception as exc:
            return [CheckResult("model-config", False, f"Unable to load backend.config: {exc}")]
        rows = default_model_rows(repo_root=REPO_ROOT)

    def _display_path(path: Path) -> str:
        try:
            return str(path.relative_to(REPO_ROOT))
        except ValueError:
            return str(path)

    results: list[CheckResult] = []
    for row in rows:
        artifact_value = row.get("resolved_artifact_path") or row.get("artifact_path") or ""
        artifact_path = Path(artifact_value)
        if not artifact_path.is_absolute():
            artifact_path = (REPO_ROOT / artifact_path).resolve()
        config_value = row.get("resolved_config_path") or row.get("config_path")
        config_path = Path(config_value).resolve() if config_value else None
        enabled = bool(row.get("enabled"))
        validation_errors = [
            str(item).strip()
            for item in (row.get("validation_errors") or [])
            if str(item).strip()
        ]

        if not enabled:
            results.append(
                CheckResult(
                    f"model:{row['task']}",
                    True,
                    f"Disabled in registry; artifact not required for startup ({_display_path(artifact_path)})",
                )
            )
            continue

        if validation_errors:
            results.append(
                CheckResult(
                    f"model:{row['task']}",
                    False,
                    "; ".join(validation_errors),
                )
            )
            if config_path is not None:
                config_exists = config_path.exists() and config_path.is_file()
                config_detail = _display_path(config_path) if config_exists else f"Missing model config: {config_path}"
                results.append(CheckResult(f"model:{row['task']}:config", config_exists, config_detail))
            continue

        artifact_exists = artifact_path.exists() and artifact_path.is_file()
        detail = _display_path(artifact_path) if artifact_exists else f"Missing model artifact: {artifact_path}"
        results.append(CheckResult(f"model:{row['task']}", artifact_exists, detail))

        if config_path is not None:
            config_exists = config_path.exists() and config_path.is_file()
            config_detail = _display_path(config_path) if config_exists else f"Missing model config: {config_path}"
            results.append(CheckResult(f"model:{row['task']}:config", config_exists, config_detail))
    return results


def run_preflight(mode: str) -> int:
    checks: list[CheckResult] = []
    checks.extend(_check_node())
    checks.append(_check_python())
    checks.append(_check_ffmpeg())
    checks.extend(_check_frontend_tooling())
    checks.extend(_check_runtime_env(mode))
    checks.append(_check_db(mode))
    checks.extend(_check_writable_paths())
    checks.extend(_check_model_artifacts(mode))

    print("")
    print("VIGIL Preflight")
    print(f"Repo Root: {REPO_ROOT}")
    print(f"Mode: {mode}")
    print("")

    failures = 0
    for check in checks:
        status = "PASS" if check.ok else "FAIL"
        if not check.ok:
            failures += 1
        print(f"[{status}] {check.name}: {check.detail}")

    print("")
    if failures:
        print(f"Preflight failed with {failures} failing check(s).")
        return 1

    print("Preflight passed.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a local VIGIL runtime before startup.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run all local runtime checks.")
    run_parser.add_argument(
        "--mode",
        choices=list(valid_runtime_modes()),
        help="Override the runtime mode used for secret-validation rules.",
    )

    args = parser.parse_args()
    if args.command == "run":
        return run_preflight(_runtime_mode(args.mode))
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
