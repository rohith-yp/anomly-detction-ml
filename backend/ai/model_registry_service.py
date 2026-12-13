from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError

from backend.config import (
    BENCHMARKS_DIR,
    CRASH_CAMERAS,
    CRASH_GATE_REQUIRE_PROFILE,
    CRASH_HEADLINE_MIN_CONFIDENCE,
    CRASH_INPUT_SIZE,
    CRASH_SAMPLE_FRAMES,
    DETECTOR_TASK_PRIORITY,
    PEOPLE_COUNT_CAMERAS,
    PEOPLE_COUNT_SAMPLE_EVERY,
    SINGLE_INCIDENT_PER_CLIP,
    VIOLENCE_CAMERAS,
)
from backend.db import Camera, ModelRegistry, get_session
from backend.db.catalog import default_model_rows

_logger = logging.getLogger(__name__)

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
    if task in {"people_count", "vehicle_count"}:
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


def _warm_dummy_forward(label: str, fn) -> None:
    """Run a dummy forward pass so JIT/torch kernels compile before user traffic."""
    try:
        fn()
    except Exception as exc:  # pragma: no cover - defensive warmup
        _logger.warning("dummy warmup forward for %s failed: %s", label, exc)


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
        from backend.ai.violence_detector.inference import (
            DEFAULT_CLIP_LEN,
            DEFAULT_FRAME_SIZE,
            DEVICE,
        )

        model = load_violence_model("mobilenet")
        if model is None:
            return

        def _forward() -> None:
            import torch

            dummy = torch.zeros(
                (1, DEFAULT_CLIP_LEN, 3, DEFAULT_FRAME_SIZE, DEFAULT_FRAME_SIZE),
                dtype=torch.float32,
                device=DEVICE,
            )
            with torch.no_grad():
                model(dummy)

        _warm_dummy_forward("violence", _forward)

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        del descriptor
        from backend.ai.violence_detector import detect_violence

        return detect_violence(video_path, model_name="mobilenet")


class CrashDetectorAdapter(DetectorAdapter):
    task = "crash"

    def warm(self, descriptor: ModelDescriptor) -> None:
        del descriptor
        from backend.ai.crash_detector import load_crash_model

        model = load_crash_model("cpu")
        if model is None:
            return

        def _forward() -> None:
            import torch

            dummy = torch.zeros(
                (1, CRASH_SAMPLE_FRAMES, 3, CRASH_INPUT_SIZE, CRASH_INPUT_SIZE),
                dtype=torch.float32,
            )
            with torch.no_grad():
                model(dummy)

        _warm_dummy_forward("crash", _forward)

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        del descriptor
        from backend.ai.crash_detector import detect_crash

        return detect_crash(video_path)


def _warm_yolo(label: str, model: Any) -> None:
    if model is None:
        return

    def _forward() -> None:
        import numpy as np

        dummy_frame = np.zeros((640, 640, 3), dtype=np.uint8)
        # ultralytics YOLO accepts numpy frames directly; verbose=False keeps
        # the boot log clean.
        model.predict(dummy_frame, verbose=False, imgsz=640)

    _warm_dummy_forward(label, _forward)


class PeopleCountDetectorAdapter(DetectorAdapter):
    task = "people_count"

    def warm(self, descriptor: ModelDescriptor) -> None:
        del descriptor
        from backend.ai.people_counter import load_yolo_model

        _warm_yolo("people_count", load_yolo_model())

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        del descriptor
        from backend.ai.people_counter import detect_people_count

        return detect_people_count(video_path)


class VehicleCountDetectorAdapter(DetectorAdapter):
    task = "vehicle_count"

    def warm(self, descriptor: ModelDescriptor) -> None:
        del descriptor
        from backend.ai.people_counter import load_yolo_model

        _warm_yolo("vehicle_count", load_yolo_model())

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        del descriptor
        from backend.ai.people_counter import detect_vehicle_count

        return detect_vehicle_count(video_path)


class FireDetectorAdapter(DetectorAdapter):
    task = "fire"

    def validation_errors(self, descriptor: ModelDescriptor) -> list[str]:
        if not descriptor.artifact_path.exists():
            return [f"Missing fire model artifact: {descriptor.artifact_path}"]
        return []

    def warm(self, descriptor: ModelDescriptor) -> None:
        del descriptor
        from backend.ai.fire_detector import load_fire_model

        _warm_yolo("fire", load_fire_model())

    def detect(self, video_path: str, descriptor: ModelDescriptor) -> dict[str, Any]:
        del descriptor
        from backend.ai.fire_detector import detect_fire

        return detect_fire(video_path)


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
            "vehicle_count": VehicleCountDetectorAdapter(),
            "fire": FireDetectorAdapter(),
        }

    def ensure_registry_rows(self) -> None:
        Session = get_session()
        try:
            with Session() as session:
                all_rows = session.scalars(select(ModelRegistry)).all()
                existing = {row.id: row for row in all_rows}
                # `task` is UNIQUE, so also index by task: a row with the same
                # task but a different id (e.g. a model-swap migration left the
                # previous version's id) must be UPDATED in place, never inserted
                # again — inserting would trip the UNIQUE(task) constraint and
                # crash boot. Keeping this idempotent by task makes re-seeding
                # safe across migrations and repeated boots.
                existing_by_task = {}
                for row in all_rows:
                    existing_by_task.setdefault(row.task, row)
                dirty = False
                for row_data in default_model_rows(repo_root=self.project_root):
                    row = existing.get(row_data["id"]) or existing_by_task.get(row_data["task"])
                    if row is None:
                        session.add(ModelRegistry(**row_data))
                        dirty = True
                        continue
                    # Matched by id or task. Don't touch the primary key here:
                    # incidents.model_registry_id is an FK to it, and a proper id
                    # swap is handled by the dedicated model-swap migrations.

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
                    try:
                        session.commit()
                    except IntegrityError:
                        # The rows already exist (seeded by another boot/
                        # connection, or a stale read missed them). "ensure" is
                        # idempotent by contract, so a UNIQUE(task) clash means
                        # the registry is already populated — roll back and treat
                        # it as success rather than crashing startup.
                        session.rollback()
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

    def run_camera_inference(
        self,
        video_path: str,
        camera_id: str | None = None,
        *,
        skip_auxiliary: bool = False,
        only_task: str | None = None,
    ) -> dict[str, Any]:
        # only_task pins the orchestrator to a single detector and skips every
        # secondary/parallel model. The live webcam demo passes only_task=
        # "violence" so each clip runs ONE fast model — no crash/fire detectors
        # stealing the verdict or adding seconds of latency per clip.
        if only_task:
            primary_task = only_task
        else:
            primary_task = self._select_primary_task(video_path=video_path, camera_id=camera_id)
        primary = self.infer_task(primary_task, video_path, source="primary")
        candidates = [primary]

        profile = self._camera_detection_profile(camera_id) if camera_id else None
        run_both = (
            only_task is None
            and profile in {None, "all"}
            and (camera_id is None or (camera_id not in VIOLENCE_CAMERAS and camera_id not in CRASH_CAMERAS))
        )
        if run_both:
            secondary_task = "crash" if primary_task == "violence" else "violence"
            secondary = self.infer_task(secondary_task, video_path, source="secondary")
            candidates.append(secondary)

        # Fire only runs when no single task is pinned AND the camera profile
        # allows it. A "violence" profile (or only_task="violence") never pays
        # the fire detector's ~2-3s/clip cost.
        fire_allowed = only_task is None and profile in {None, "all", "fire"}
        if fire_allowed and self.is_task_enabled("fire"):
            fire = self.infer_task("fire", video_path, source="parallel")
            candidates.append(fire)

        # Headline selection. Do NOT compare raw confidences across detectors —
        # the violence/crash/fire models are independently trained and not
        # calibrated against each other (the crash model emits ~0.9 on fight
        # footage, which used to outscore violence's ~0.59 and mislabel violence
        # clips as crash). Pick the headline incident by task priority, using
        # confidence only to break ties within the same priority tier. When no
        # detector fired we keep the originally selected primary's normal/none
        # verdict.
        fired = [c for c in candidates if c.get("success") and c.get("is_incident")]

        # Hard gate on the miscalibrated crash detector (see config notes). Drop
        # crash incidents unless crash is genuinely expected on this source and
        # nothing else (violence) explains the clip. This stops crash from
        # firing phantom incidents on ordinary violence/motion footage on
        # non-crash cameras.
        if fired:
            crash_explicit = only_task == "crash"
            crash_profile = (
                crash_explicit
                or profile == "crash"
                or (camera_id in CRASH_CAMERAS)
            )
            violence_fired = any(c.get("task") == "violence" for c in fired)

            def _crash_allowed(candidate: dict) -> bool:
                if candidate.get("task") != "crash":
                    return True
                if violence_fired:
                    return False
                if CRASH_GATE_REQUIRE_PROFILE and not crash_profile:
                    return False
                return float(candidate.get("confidence") or 0.0) >= CRASH_HEADLINE_MIN_CONFIDENCE

            fired = [c for c in fired if _crash_allowed(c)]

        if fired:
            primary = max(
                fired,
                key=lambda c: (
                    DETECTOR_TASK_PRIORITY.get(c.get("task"), 0),
                    float(c.get("confidence") or 0.0),
                ),
            )

        # By default emit a single incident per clip (the headline), so a
        # violence clip never also files a phantom crash incident from the
        # over-eager crash model. Set SINGLE_INCIDENT_PER_CLIP=0 to record every
        # detector that crossed its own threshold as a separate candidate.
        if fired and SINGLE_INCIDENT_PER_CLIP:
            incident_candidates = [primary]
        else:
            incident_candidates = fired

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
            # Reflect the gated decision: an incident is raised only when a
            # candidate survived gating/arbitration above. A raw crash detection
            # that the hard gate dropped must NOT count as an incident here, or
            # the route layer would re-persist it from the headline.
            "is_incident": bool(incident_candidates),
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
            "tracking": None,
        }

        tracking_payload: dict[str, Any] | None = None
        if (
            not skip_auxiliary
            and not self.fast_boot
            and not self.unit_test
            and self.is_task_enabled("people_count")
            and Path(video_path).is_file()
        ):
            try:
                from backend.ai.people_counter import track_video_objects

                timeline = track_video_objects(video_path)
                if timeline.get("available"):
                    tracking_payload = {
                        "source": "yolov8",
                        "width": timeline.get("width", 0),
                        "height": timeline.get("height", 0),
                        "fps": timeline.get("fps", 0.0),
                        "duration_s": timeline.get("duration_s", 0.0),
                        "frames": timeline.get("frames", []),
                        "latest_objects": timeline.get("latest_objects", []),
                    }
            except Exception as exc:
                _logger.debug("Spatial object tracking skipped for %s: %s", video_path, exc)

        fire_candidate = next(
            (c for c in candidates if c.get("task") == "fire" and c.get("tracking")),
            None,
        )
        if fire_candidate:
            fire_tracking = fire_candidate["tracking"]
            fire_frames = fire_tracking.get("frames") or []
            if fire_frames:
                if tracking_payload is None:
                    tracking_payload = {
                        "source": "fire_yolo",
                        "width": fire_tracking.get("width", 0),
                        "height": fire_tracking.get("height", 0),
                        "fps": 25.0,
                        "duration_s": fire_frames[-1].get("time_s", 0.0),
                        "frames": fire_frames,
                        "latest_objects": fire_tracking.get("latest_objects", []),
                    }
                else:
                    fire_objects_nonempty = [
                        obj for frame in fire_frames for obj in (frame.get("objects") or [])
                    ]
                    if fire_objects_nonempty:
                        # Attach localized fire boxes to nearest timeline frames without altering person/vehicle severity.
                        for f_frame in fire_frames:
                            f_objs = f_frame.get("objects") or []
                            if not f_objs or not tracking_payload["frames"]:
                                continue
                            nearest = min(
                                tracking_payload["frames"],
                                key=lambda item: abs(
                                    float(item.get("time_s", 0.0)) - float(f_frame.get("time_s", 0.0))
                                ),
                            )
                            nearest["objects"] = [*(nearest.get("objects") or []), *f_objs]
                        tracking_payload["latest_objects"] = (
                            tracking_payload["frames"][-1].get("objects", [])
                            if tracking_payload["frames"]
                            else []
                        )

        result["tracking"] = tracking_payload

        has_violence_incident = any(
            candidate.get("task") == "violence" and candidate.get("is_incident")
            for candidate in incident_candidates
        )
        has_crash_incident = any(
            candidate.get("task") == "crash" and candidate.get("is_incident")
            for candidate in incident_candidates
        )
        # The live webcam demo asks us to skip auxiliary models so the
        # primary verdict returns immediately — people / vehicle counts
        # then come back via a follow-up SocketIO event after this call.
        should_sample_people_count = (
            not skip_auxiliary
            and self.is_task_enabled("people_count")
            and (
                has_violence_incident
                or bool(camera_id and camera_id in PEOPLE_COUNT_CAMERAS and self._should_sample_people_count(camera_id))
            )
        )

        if should_sample_people_count:
            auxiliary = self.infer_task("people_count", video_path, source="auxiliary")
            result["auxiliary"].append(auxiliary)
            result["people_count_sampled"] = True
            if auxiliary["success"]:
                result["people_count"] = int(auxiliary["metadata"].get("people_count", 0))
                result["people_confidence"] = auxiliary["confidence"]
                result["people_peak_count"] = int(auxiliary["metadata"].get("peak_people_count", 0))
                result["people_unique_count"] = int(auxiliary["metadata"].get("unique_count", 0))
                result["metadata"]["people_count"] = auxiliary["metadata"]
            else:
                result["people_count_error"] = auxiliary["error"]
        else:
            result["people_count_sampled"] = False

        should_sample_vehicle_count = (
            not skip_auxiliary
            and self.is_task_enabled("vehicle_count")
            and has_crash_incident
        )
        if should_sample_vehicle_count:
            auxiliary = self.infer_task("vehicle_count", video_path, source="auxiliary")
            result["auxiliary"].append(auxiliary)
            result["vehicle_count_sampled"] = True
            if auxiliary["success"]:
                result["vehicle_count"] = int(auxiliary["metadata"].get("vehicle_count", 0))
                result["vehicle_confidence"] = auxiliary["confidence"]
                result["vehicle_peak_count"] = int(auxiliary["metadata"].get("peak_vehicle_count", 0))
                result["vehicle_unique_count"] = int(auxiliary["metadata"].get("unique_count", 0))
                result["metadata"]["vehicle_count"] = auxiliary["metadata"]
            else:
                result["vehicle_count_error"] = auxiliary["error"]
        else:
            result["vehicle_count_sampled"] = False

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
        profile = self._camera_detection_profile(camera_id) if camera_id else None
        if profile == "violence":
            return "violence"
        if profile == "crash":
            return "crash"
        if profile == "fire":
            return "fire"

        # Profile is "all" or unknown — fall back to legacy hints, then path heuristics.
        if camera_id in CRASH_CAMERAS:
            return "crash"
        if camera_id in VIOLENCE_CAMERAS:
            return "violence"

        normalized_path = (video_path or "").strip().lower().replace("\\", "/")
        if "crash" in normalized_path or "accident" in normalized_path:
            return "crash"
        if "violence" in normalized_path or "fight" in normalized_path:
            return "violence"
        if "fire" in normalized_path:
            return "fire"
        return "violence"

    def _camera_detection_profile(self, camera_id: str) -> str | None:
        Session = get_session()
        try:
            with Session() as session:
                row = session.get(Camera, camera_id)
                if row is None:
                    return None
                value = (row.detection_profile or "").strip().lower()
                return value or "all"
        except OperationalError:
            return None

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
                "unique_count": int(raw.get("unique_count") or 0),
                "sampled_frames": int(raw.get("sampled_frames") or 0),
                "processed_frames": int(raw.get("processed_frames") or 0),
                "frame_stride": int(raw.get("frame_stride") or 1),
                "breakdown": raw.get("breakdown") or {},
            }
            detections = [
                {
                    "label": "person",
                    "count": metadata["people_count"],
                    "peak_count": metadata["peak_people_count"],
                    "unique_count": metadata["unique_count"],
                    "confidence": confidence,
                }
            ]
        elif task == "vehicle_count":
            event = "vehicle_count"
            metadata = {
                "vehicle_count": int(raw.get("count") or 0),
                "peak_vehicle_count": int(raw.get("peak_count") or 0),
                "unique_count": int(raw.get("unique_count") or 0),
                "sampled_frames": int(raw.get("sampled_frames") or 0),
                "processed_frames": int(raw.get("processed_frames") or 0),
                "frame_stride": int(raw.get("frame_stride") or 1),
                "breakdown": raw.get("breakdown") or {},
            }
            detections = [
                {
                    "label": "vehicle",
                    "count": metadata["vehicle_count"],
                    "peak_count": metadata["peak_vehicle_count"],
                    "unique_count": metadata["unique_count"],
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

        tracking = None
        if isinstance(raw.get("frames"), list):
            tracking = {
                "width": int(raw.get("frame_width") or 0),
                "height": int(raw.get("frame_height") or 0),
                "frames": raw.get("frames") or [],
                "latest_objects": raw.get("latest_objects") or [],
            }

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
            "tracking": tracking,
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
