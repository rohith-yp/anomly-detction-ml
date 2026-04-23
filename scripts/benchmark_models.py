from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

from backend.ai.model_registry_service import ModelRegistryService
from backend.config import BENCHMARKS_DIR
from backend.runtime_profiles import resolve_runtime_mode

REPO_ROOT = Path(__file__).resolve().parents[1]


def _bool_env(name: str) -> bool:
    return (os.getenv(name) or "").strip().lower() in {"1", "true", "yes", "on"}


def _sample_video_path() -> Path:
    temp_dir = Path(tempfile.mkdtemp(prefix="vigil-benchmark-"))
    return temp_dir / "benchmark-sample.mp4"


def _create_sample_video(path: Path, *, duration_seconds: int = 5) -> None:
    subprocess.run(
        [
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
        ],
        check=True,
        timeout=120,
    )


def _latest_registry_snapshot(service: ModelRegistryService) -> list[dict]:
    return service.list_models()


def _task_target_latency(task: str) -> int:
    if task == "people_count":
        return 1200
    return 1800


def _recommendations(task: str, wall_latency_ms: float, success_rate: float, runtime: str) -> list[str]:
    recommendations: list[str] = []
    if success_rate < 1.0 or wall_latency_ms > _task_target_latency(task):
        recommendations.append("Tune sampling/window/FPS settings first to reduce detector work without changing the model family.")
        if runtime in {"torchscript", "pytorch", "onnx"}:
            recommendations.append("Evaluate a quantized export next if latency remains above target after sampling changes.")
        recommendations.append("Only move to a smaller or replacement model after tuning and quantization options are exhausted.")
    return recommendations


def _benchmark_task(service: ModelRegistryService, task: str, video_path: str, *, runs: int = 3) -> dict:
    timings_wall: list[float] = []
    timings_model: list[float] = []
    statuses: list[str] = []
    errors: list[str] = []
    last_payload: dict | None = None

    for _ in range(runs):
        started = time.perf_counter()
        payload = service.infer_task(task, video_path, source="benchmark")
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        timings_wall.append(round(elapsed_ms, 2))
        timings_model.append(float(payload.get("latency_ms") or 0.0))
        statuses.append("ok" if payload.get("success") else "error")
        if payload.get("error"):
            errors.append(str(payload["error"]))
        last_payload = payload

    success_count = sum(1 for status in statuses if status == "ok")
    success_rate = success_count / max(len(statuses), 1)
    model_runtime = (last_payload or {}).get("runtime") or "unknown"

    return {
        "task": task,
        "runs": runs,
        "success_rate": round(success_rate, 3),
        "mean_wall_latency_ms": round(statistics.mean(timings_wall), 2),
        "median_wall_latency_ms": round(statistics.median(timings_wall), 2),
        "mean_model_latency_ms": round(statistics.mean(timings_model), 2),
        "median_model_latency_ms": round(statistics.median(timings_model), 2),
        "target_latency_ms": _task_target_latency(task),
        "statuses": statuses,
        "runtime": model_runtime,
        "model_id": (last_payload or {}).get("model_id"),
        "model_name": (last_payload or {}).get("model_name"),
        "health_state": (last_payload or {}).get("health_state"),
        "artifact_path": (last_payload or {}).get("artifact_path"),
        "sample_output": last_payload,
        "errors": sorted(set(errors)),
        "recommendations": _recommendations(
            task,
            wall_latency_ms=statistics.mean(timings_wall),
            success_rate=success_rate,
            runtime=model_runtime,
        ),
    }


def _hardware_summary() -> dict:
    memory = psutil.virtual_memory()
    return {
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "cpu": platform.processor() or platform.machine(),
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "memory_gb": round(memory.total / (1024 ** 3), 2),
    }


def _write_report(report: dict, *, stem: str) -> tuple[Path, Path]:
    BENCHMARKS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = BENCHMARKS_DIR / f"{stem}.json"
    md_path = BENCHMARKS_DIR / f"{stem}.md"

    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    lines = [
        "# Model Benchmark",
        "",
        f"- Generated at: {report['generated_at']}",
        f"- Runtime mode: {report['runtime_mode']}",
        f"- Sample video: {report['sample_video']}",
        "",
        "## Hardware",
        "",
    ]
    for key, value in report["hardware"].items():
        lines.append(f"- {key}: {value}")

    lines.extend(["", "## Results", ""])
    for result in report["results"]:
        lines.append(f"### {result['task']}")
        lines.append("")
        lines.append(f"- success_rate: {result['success_rate']}")
        lines.append(f"- mean_wall_latency_ms: {result['mean_wall_latency_ms']}")
        lines.append(f"- mean_model_latency_ms: {result['mean_model_latency_ms']}")
        lines.append(f"- target_latency_ms: {result['target_latency_ms']}")
        lines.append(f"- health_state: {result['health_state']}")
        if result["errors"]:
            lines.append(f"- errors: {' | '.join(result['errors'])}")
        if result["recommendations"]:
            for recommendation in result["recommendations"]:
                lines.append(f"- recommendation: {recommendation}")
        lines.append("")

    md_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return json_path, md_path


def run_benchmark(*, stem: str | None = None) -> int:
    service = ModelRegistryService(
        project_root=REPO_ROOT,
        runtime_mode=resolve_runtime_mode(default="customer_local"),
        fast_boot=_bool_env("FAST_BOOT"),
        unit_test=_bool_env("UNIT_TEST"),
    )
    service.ensure_registry_rows()
    service.refresh_model_health(strict_load=False)

    sample_video = _sample_video_path()
    _create_sample_video(sample_video)

    results = [
        _benchmark_task(service, task, str(sample_video), runs=3)
        for task in ["violence", "crash", "people_count"]
    ]

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "runtime_mode": service.runtime_mode,
        "sample_video": str(sample_video),
        "hardware": _hardware_summary(),
        "registry": _latest_registry_snapshot(service),
        "results": results,
    }

    date_stem = stem or f"model-benchmark-{datetime.now(timezone.utc).date().isoformat()}"
    json_path, md_path = _write_report(report, stem=date_stem)
    print(f"Wrote benchmark report: {json_path}")
    print(f"Wrote benchmark summary: {md_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark the active VIGIL model adapters.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Generate a benchmark report for the active registry.")
    run_parser.add_argument("--stem", help="Optional output filename stem (without extension).")

    args = parser.parse_args()
    if args.command == "run":
        return run_benchmark(stem=args.stem)
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

