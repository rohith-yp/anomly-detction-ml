from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from backend.config import (
    BENCHMARKS_DIR,
    CRASH_CAMERAS,
    PEOPLE_COUNT_CAMERAS,
    PEOPLE_COUNT_SAMPLE_EVERY,
    VIOLENCE_CAMERAS,
)
from backend.db import ModelRegistry, get_session
from backend.db.catalog import default_model_rows

HEALTH_STATES = {"loaded", "warming", "active", "degraded", "failed"}
HEALTH_STATE_ALIASES = {
    "ready": "loaded",
    "missing": "failed",
    "offline": "degraded",
    "online": "active",
    "unknown": "degraded",
}
_MISSING = object()


def _normalized_health_state(value: str | None, fallback: str = "degraded") -> str:
    raw = (value or "").strip().lower()
    if raw in HEALTH_STATES:
        return raw
    if raw in HEALTH_STATE_ALIASES:
        return HEALTH_STATE_ALIASES[raw]
    return fallback


def _event_name(task: str, raw_event: str | None) -> str:
    event = (raw_event or "").strip().lower()
    if not event:
        return task
    if event in {"traffic", "car_crash"}:
        return "crash"
    return event


def _is_incident(task: str, event: str, confidence: float, threshold: float | None) -> bool:
    if task == "people_count":
        return False
    if task == "crash":
        return event == "crash" and confidence >= float(threshold or 0.0)
    return event == task and confidence >= float(threshold or 0.0)


@dataclass(frozen=True)
class ModelDescriptor:
    id: str
    name: str
    task: str
    runtime: str
    artifact_path: Path
    artifact_ref: str
    config_path: Path | None
    config_ref: str | None
    threshold: float | None
    enabled: bool
    health_state: str
    details: dict[str, Any]


class DetectorAdapter:
    task = "unknown"
    supports_artifact_contract = True

    def validation_errors(self, descriptor: ModelDescriptor) -> list[str]:
        errors: list[str] = []
        if not descriptor.artifact_path.exists():
            errors.append(f"Missing model artifact: {descriptor.artifact_path}")
        return errors

    def warm(self, descriptor: ModelDescriptor) -> None:
        del descriptor

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        raise NotImplementedError


class ViolenceDetectorAdapter(DetectorAdapter):
    task = "violence"

    def validation_errors(self, descriptor: ModelDescriptor) -> list[str]:
        errors = super().validation_errors(descriptor)
        if descriptor.config_path and not descriptor.config_path.exists():
            errors.append(f"Missing model config: {descriptor.config_path}")
        return errors

    def warm(self, descriptor: ModelDescriptor) -> None:
        del descriptor
        from backend.ai.violence_detector import load_violence_model

        load_violence_model("mobilenet")

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        del descriptor
        from backend.ai.violence_detector import detect_violence

        return detect_violence(video_path, model_name="mobilenet")


class CrashDetectorAdapter(DetectorAdapter):
    task = "crash"

    def warm(self, descriptor: ModelDescriptor) -> None:
        del descriptor
        from backend.ai.crash_detector import load_crash_model

        load_crash_model("cpu")

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        del descriptor
        from backend.ai.crash_detector import detect_crash

        return detect_crash(video_path)


class PeopleCountDetectorAdapter(DetectorAdapter):
    task = "people_count"

    def warm(self, descriptor: ModelDescriptor) -> None:
        del descriptor
        from backend.ai.people_counter import load_yolo_model

        load_yolo_model()

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        del descriptor
        from backend.ai.people_counter import detect_people_count

        return detect_people_count(video_path)


class FireDetectorAdapter(DetectorAdapter):
    task = "fire"
    supports_artifact_contract = False

    def validation_errors(self, descriptor: ModelDescriptor) -> list[str]:
        if not descriptor.artifact_path.exists():
            return [f"Missing fire model artifact contract: {descriptor.artifact_path}"]
        return [
            (
                "Fire model artifact exists but the runtime contract is not implemented yet. "
                "Keep ENABLE_FIRE_MODEL disabled until a supported artifact contract is supplied."
            )
        ]

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        del video_path, descriptor
        return {
            "event": "error",
            "confidence": 0.0,
            "latency_ms": 0,
            "timestamp": time.time(),
            "error": "Fire detector is reserved until a supported artifact contract is provided.",
        }


class ModelRegistryService:
    def __init__(
        self,
        *,
        project_root: Path,
        runtime_mode: str,
        fast_boot: bool = False,
        unit_test: bool = False,
    ) -> None:
        self.project_root = Path(project_root).resolve()
        self.runtime_mode = runtime_mode
        self.fast_boot = bool(fast_boot)
        self.unit_test = bool(unit_test)
        self._lock = threading.RLock()
        self._people_sample_counters: dict[str, int] = {}
        self._adapters: dict[str, DetectorAdapter] = {
            "violence": ViolenceDetectorAdapter(),
            "crash": CrashDetectorAdapter(),
            "people_count": PeopleCountDetectorAdapter(),
            "fire": FireDetectorAdapter(),
        }

    def ensure_registry_rows(self) -> None:
        Session = get_session()
        try:
            with Session() as session:
                existing = {
                    row.id: row
                    for row in session.scalars(select(ModelRegistry)).all()
                }
                dirty = False
                for row_data in default_model_rows(repo_root=self.project_root):
                    row = existing.get(row_data["id"])
                    if row is None:
                        session.add(ModelRegistry(**row_data))
                        dirty = True
                        continue

                    preserve_enabled = bool(row.enabled)
                    row.name = row_data["name"]
                    row.task = row_data["task"]
                    row.runtime = row_data["runtime"]
                    row.artifact_path = row_data["artifact_path"]
                    row.config_path = row_data["config_path"]
                    row.threshold = row_data["threshold"]
                    row.details = {**(row.details or {}), **(row_data.get("details") or {})}
                    row.health_state = _normalized_health_state(
                        row.health_state,
                        fallback=row_data["health_state"],
                    )
                    row.enabled = preserve_enabled if row.enabled is not None else bool(row_data["enabled"])
                    dirty = True

                if dirty:
                    session.commit()
        except OperationalError:
            return

    def list_models(self) -> list[dict[str, Any]]:
        self.ensure_registry_rows()
        Session = get_session()
        latest_report = self.latest_benchmark_report()
        try:
            with Session() as session:
                rows = session.scalars(select(ModelRegistry).order_by(ModelRegistry.name.asc())).all()
                return [self._model_payload_from_row(row, latest_report=latest_report) for row in rows]
        except OperationalError:
            return []

    def get_model(self, identifier: str) -> dict[str, Any] | None:
        self.ensure_registry_rows()
        Session = get_session()
        latest_report = self.latest_benchmark_report()
        try:
            with Session() as session:
                row = self._find_model_row(session, identifier)
                if row is None:
                    return None
                return self._model_payload_from_row(row, latest_report=latest_report)
        except OperationalError:
            return None

    def update_model(
        self,
        identifier: str,
        *,
        enabled: bool | object = _MISSING,
        threshold: float | None | object = _MISSING,
    ) -> dict[str, Any]:
        self.ensure_registry_rows()
        Session = get_session()
        try:
            with Session() as session:
                row = self._find_model_row(session, identifier)
                if row is None:
                    raise KeyError(identifier)

                if enabled is not _MISSING:
                    row.enabled = bool(enabled)
                if threshold is not _MISSING:
                    row.threshold = None if threshold is None else float(threshold)
                if enabled is not _MISSING and not bool(row.enabled):
                    self._set_row_health(
                        row,
                        "degraded",
                        {"validation_errors": [], "loadable": False, "disabled": True},
                    )
                session.commit()
        except OperationalError:
            raise KeyError(identifier) from None

        self.refresh_model_health(strict_load=False)
        payload = self.get_model(identifier)
        if payload is None:
            raise KeyError(identifier)
        return payload

    def is_task_enabled(self, task: str) -> bool:
        row = self._get_model_row(task)
        return bool(row and row.enabled)

    def validate_startup_models(self) -> None:
        self.ensure_registry_rows()
        strict_load = not (self.fast_boot or self.unit_test)
        failures = self.refresh_model_health(strict_load=strict_load)
        if self.runtime_mode != "customer_local":
            return
        if failures:
            joined = "; ".join(failures)
            raise RuntimeError(f"Enabled model artifacts failed validation for customer_local: {joined}")

    def refresh_model_health(self, *, strict_load: bool) -> list[str]:
        Session = get_session()
        failures: list[str] = []
        try:
            with Session() as session:
                rows = session.scalars(select(ModelRegistry).order_by(ModelRegistry.task.asc())).all()
                for row in rows:
                    descriptor = self._descriptor_from_row(row)
                    errors = self._validation_errors(descriptor)
                    if row.enabled and not errors and strict_load:
                        self._set_row_health(row, "warming", {"validation_errors": []})
                        try:
                            self._adapters[descriptor.task].warm(descriptor)
                        except Exception as exc:  # pragma: no cover - defensive load handling
                            errors.append(str(exc))

                    if row.enabled and errors:
                        self._set_row_health(row, "failed", {"validation_errors": errors, "loadable": False})
                        failures.append(f"{row.task}: {', '.join(errors)}")
                    elif errors:
                        self._set_row_health(row, "degraded", {"validation_errors": errors, "loadable": False})
                    else:
                        next_state = "loaded" if row.health_state != "active" else "active"
                        self._set_row_health(row, next_state, {"validation_errors": [], "loadable": True})
                session.commit()
        except OperationalError:
            return failures
        return failures

    def infer_task(self, task: str, video_path: str, *, source: str = "primary") -> dict[str, Any]:
        row = self._get_model_row(task)
        if row is None:
            return self._failure_payload(task, f"Model task '{task}' is not registered.")

        descriptor = self._descriptor_from_row(row)
        errors = self._validation_errors(descriptor)
        if row.enabled and errors:
            self._update_health(task, "failed", {"validation_errors": errors, "loadable": False})
            return self._failure_payload(task, "; ".join(errors), descriptor=descriptor)
        if not row.enabled:
            self._update_health(task, "degraded", {"validation_errors": errors})

        try:
            raw = self._adapters[task].detect(video_path, descriptor)
        except Exception as exc:  # pragma: no cover - defensive adapter failure
            self._update_health(task, "failed", {"runtime_error": str(exc)})
            return self._failure_payload(task, str(exc), descriptor=descriptor)

        payload = self._normalize_payload(task, descriptor, raw, source=source)
        self._update_health(task, "active" if payload["success"] else "degraded", payload["health_details"])
        return payload

    def run_camera_inference(self, video_path: str, camera_id: str | None = None) -> dict[str, Any]:
        primary_task = self._select_primary_task(video_path=video_path, camera_id=camera_id)
        primary = self.infer_task(primary_task, video_path, source="primary")
        candidates = [primary]

        if camera_id and camera_id not in VIOLENCE_CAMERAS and camera_id not in CRASH_CAMERAS:
            secondary_task = "crash" if primary_task == "violence" else "violence"
            secondary = self.infer_task(secondary_task, video_path, source="secondary")
            candidates.append(secondary)
            if secondary["success"] and secondary["is_incident"] and secondary["confidence"] >= primary["confidence"]:
                primary = secondary

        if self.is_task_enabled("fire"):
            fire = self.infer_task("fire", video_path, source="parallel")
            candidates.append(fire)
            if fire["success"] and fire["is_incident"]:
                if (not primary["is_incident"]) or fire["confidence"] >= primary["confidence"]:
                    primary = fire

        incident_candidates = [
            candidate
            for candidate in candidates
            if candidate.get("success") and candidate.get("is_incident")
        ]

        result = {
            "event": primary["event"],
            "confidence": primary["confidence"],
            "model": primary["model_name"],
            "model_id": primary["model_id"],
            "runtime": primary["runtime"],
            "latency_ms": primary["latency_ms"],
            "timestamp": primary["timestamp"],
            "threshold": primary["threshold"],
            "success": primary["success"],
            "task": primary["task"],
            "health_state": primary["health_state"],
            "artifact_path": primary["artifact_path"],
            "detections": primary["detections"],
            "metadata": dict(primary["metadata"]),
            "error": primary["error"],
            "output_version": "phase4.v1",
            "auxiliary": [],
            "candidates": candidates,
            "incident_candidates": incident_candidates,
        }

        if camera_id and camera_id in PEOPLE_COUNT_CAMERAS and self._should_sample_people_count(camera_id):
            auxiliary = self.infer_task("people_count", video_path, source="auxiliary")
            result["auxiliary"].append(auxiliary)
            result["people_count_sampled"] = True
            if auxiliary["success"]:
                result["people_count"] = int(auxiliary["metadata"].get("people_count", 0))
                result["people_confidence"] = auxiliary["confidence"]
                result["people_peak_count"] = int(auxiliary["metadata"].get("peak_people_count", 0))
                result["metadata"]["people_count"] = auxiliary["metadata"]
            else:
                result["people_count_error"] = auxiliary["error"]
        else:
            result["people_count_sampled"] = False

        return result

    def latest_benchmark_report(self) -> str | None:
        benchmark_dir = BENCHMARKS_DIR.resolve()
        if not benchmark_dir.exists():
            return None
        matches = sorted(benchmark_dir.glob("model-benchmark-*.json"), reverse=True)
        if not matches:
            return None
        try:
            return str(matches[0].relative_to(self.project_root)).replace("\\", "/")
        except ValueError:
            return str(matches[0])

    def _select_primary_task(self, *, video_path: str, camera_id: str | None) -> str:
        if camera_id in CRASH_CAMERAS:
            return "crash"
        if camera_id in VIOLENCE_CAMERAS:
            return "violence"

        normalized_path = (video_path or "").strip().lower().replace("\\", "/")
        if "crash" in normalized_path:
            return "crash"
        if "violence" in normalized_path:
            return "violence"
        return "violence"

    def _should_sample_people_count(self, camera_id: str) -> bool:
        with self._lock:
            current = self._people_sample_counters.get(camera_id, 0) + 1
            self._people_sample_counters[camera_id] = current
            return (current - 1) % PEOPLE_COUNT_SAMPLE_EVERY == 0

    def _get_model_row(self, task: str) -> ModelRegistry | None:
        self.ensure_registry_rows()
        Session = get_session()
        with Session() as session:
            return session.scalars(select(ModelRegistry).where(ModelRegistry.task == task)).first()

    def _model_payload_from_row(
        self,
        row: ModelRegistry,
        *,
        latest_report: str | None = None,
    ) -> dict[str, Any]:
        descriptor = self._descriptor_from_row(row)
        errors = self._validation_errors(descriptor)
        item = row.to_dict()
        item["artifact_exists"] = descriptor.artifact_path.exists()
        item["config_exists"] = descriptor.config_path.exists() if descriptor.config_path else None
        item["resolved_artifact_path"] = str(descriptor.artifact_path)
        item["resolved_config_path"] = str(descriptor.config_path) if descriptor.config_path else None
        item["loadable"] = not errors
        item["supported"] = self._adapters[descriptor.task].supports_artifact_contract
        item["validation_errors"] = errors
        item["benchmark_report"] = latest_report if latest_report is not None else self.latest_benchmark_report()
        item["status"] = "disabled" if not row.enabled else item["health_state"]
        return item

    @staticmethod
    def _find_model_row(session, identifier: str) -> ModelRegistry | None:
        row = session.get(ModelRegistry, identifier)
        if row is not None:
            return row
        return session.scalars(select(ModelRegistry).where(ModelRegistry.task == identifier)).first()

    def _validation_errors(self, descriptor: ModelDescriptor) -> list[str]:
        return self._adapters[descriptor.task].validation_errors(descriptor)

    def _normalize_payload(
        self,
        task: str,
        descriptor: ModelDescriptor,
        raw: dict[str, Any],
        *,
        source: str,
    ) -> dict[str, Any]:
        event = _event_name(task, raw.get("event"))
        confidence = float(raw.get("confidence") or 0.0)
        threshold = descriptor.threshold if descriptor.threshold is not None else raw.get("threshold")
        success = not bool(raw.get("error"))
        detections: list[dict[str, Any]] = []
        metadata: dict[str, Any] = {}

        if task == "people_count":
            event = "people_count"
            metadata = {
                "people_count": int(raw.get("count") or 0),
                "peak_people_count": int(raw.get("peak_count") or 0),
                "sampled_frames": int(raw.get("sampled_frames") or 0),
                "processed_frames": int(raw.get("processed_frames") or 0),
                "frame_stride": int(raw.get("frame_stride") or 1),
            }
            detections = [
                {
                    "label": "person",
                    "count": metadata["people_count"],
                    "peak_count": metadata["peak_people_count"],
                    "confidence": confidence,
                }
            ]
        else:
            metadata = {
                key: raw.get(key)
                for key in [
                    "score",
                    "normal_prob",
                    "accident_prob",
                    "frames_sampled",
                    "input_size",
                ]
                if key in raw
            }
            if _is_incident(task, event, confidence, threshold):
                detections = [{"label": event, "confidence": confidence}]

        return {
            "task": task,
            "source": source,
            "event": event,
            "confidence": confidence,
            "threshold": threshold,
            "is_incident": _is_incident(task, event, confidence, threshold),
            "success": success,
            "model_id": descriptor.id,
            "model_name": descriptor.name,
            "runtime": descriptor.runtime,
            "artifact_path": descriptor.artifact_ref,
            "config_path": descriptor.config_ref,
            "health_state": "active" if success else "degraded",
            "latency_ms": int(raw.get("latency_ms") or 0),
            "timestamp": float(raw.get("timestamp") or time.time()),
            "detections": detections,
            "metadata": metadata,
            "error": raw.get("error"),
            "health_details": {
                "last_event": event,
                "last_latency_ms": int(raw.get("latency_ms") or 0),
                "validation_errors": [],
            },
        }

    def _failure_payload(
        self,
        task: str,
        message: str,
        *,
        descriptor: ModelDescriptor | None = None,
    ) -> dict[str, Any]:
        descriptor = descriptor or ModelDescriptor(
            id=f"UNREGISTERED-{task}",
            name=task,
            task=task,
            runtime="unknown",
            artifact_path=Path("."),
            artifact_ref="",
            config_path=None,
            config_ref=None,
            threshold=None,
            enabled=False,
            health_state="failed",
            details={},
        )
        return {
            "task": task,
            "source": "primary",
            "event": "error",
            "confidence": 0.0,
            "threshold": descriptor.threshold,
            "is_incident": False,
            "success": False,
            "model_id": descriptor.id,
            "model_name": descriptor.name,
            "runtime": descriptor.runtime,
            "artifact_path": descriptor.artifact_ref,
            "config_path": descriptor.config_ref,
            "health_state": "failed",
            "latency_ms": 0,
            "timestamp": time.time(),
            "detections": [],
            "metadata": {},
            "error": message,
            "health_details": {"validation_errors": [message]},
        }

    def _descriptor_from_row(self, row: ModelRegistry) -> ModelDescriptor:
        return ModelDescriptor(
            id=row.id,
            name=row.name,
            task=row.task,
            runtime=row.runtime,
            artifact_path=self._resolve_path(row.artifact_path),
            artifact_ref=row.artifact_path,
            config_path=self._resolve_path(row.config_path) if row.config_path else None,
            config_ref=row.config_path,
            threshold=float(row.threshold) if row.threshold is not None else None,
            enabled=bool(row.enabled),
            health_state=_normalized_health_state(row.health_state),
            details=dict(row.details or {}),
        )

    def _resolve_path(self, value: str) -> Path:
        path = Path(value)
        if path.is_absolute():
            return path.resolve()
        return (self.project_root / path).resolve()

    def _update_health(self, task: str, state: str, details: dict[str, Any]) -> None:
        Session = get_session()
        try:
            with Session() as session:
                row = session.scalars(select(ModelRegistry).where(ModelRegistry.task == task)).first()
                if row is None:
                    return
                self._set_row_health(row, state, details)
                session.commit()
        except OperationalError:
            return

    @staticmethod
    def _set_row_health(row: ModelRegistry, state: str, details: dict[str, Any]) -> None:
        row.health_state = _normalized_health_state(state)
        row.details = {**(row.details or {}), **details}
