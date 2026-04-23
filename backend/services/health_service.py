from __future__ import annotations

from collections import Counter
import json
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import psutil
from sqlalchemy import func, select, text

from backend.db import HealthSnapshot, Incident, IncidentAction, ModelRegistry, StreamSource, get_session

ACTIVE_INCIDENT_STATUSES = {"detected", "active", "acknowledged", "dispatched"}


class HealthService:
    def __init__(self, *, project_root: Path, system_start_ts: float):
        self.project_root = Path(project_root)
        self.system_start_ts = system_start_ts
        self._last_net_total = None
        self._last_net_ts = None
        self._lock = threading.Lock()
        self.history_limit = 288

    def health_payload(self, *, runtime_mode: str, demo_auth_enabled: bool, allow_self_register: bool) -> tuple[dict, int]:
        db_status = self._database_status()
        summary = {
            "sources": {
                "total": 0,
                "active": 0,
                "degraded": 0,
                "restartCountTotal": 0,
                "errorCountTotal": 0,
                "byState": {},
                "byKind": {},
            },
            "models": {
                "total": 0,
                "enabled": 0,
                "degraded": 0,
                "failed": 0,
                "byHealthState": {},
            },
            "incidents": {
                "total": 0,
                "active": 0,
                "activeByType": {},
                "byStatus": {},
            },
            "inference": {
                "averageLatencyMs": 0.0,
                "maxLatencyMs": 0.0,
                "sampleCount": 0,
            },
        }

        try:
            Session = get_session()
            with Session() as session:
                total_incidents, _model_counts, model_rows, source_rows, incident_status_counts, active_by_type = (
                    self._load_operational_rows(session)
                )
                source_summary = self._build_source_summary(source_rows)
                incident_summary = self._build_incident_summary(
                    total_incidents=total_incidents,
                    incident_status_counts=incident_status_counts,
                    active_by_type=active_by_type,
                )
                summary = {
                    "sources": self._compact_source_summary(source_summary),
                    "models": self._build_model_summary(model_rows),
                    "incidents": incident_summary,
                    "inference": self._compact_inference_summary(
                        self._build_inference_summary(camera_states={}, model_rows=model_rows)
                    ),
                }
        except Exception:
            pass

        payload = {
            "ok": bool(db_status["ok"]),
            "db": bool(db_status["ok"]),
            "database": db_status,
            "runtime_mode": runtime_mode,
            "auth": {
                "login_enabled": True,
                "demo_auth_enabled": demo_auth_enabled,
                "self_register_enabled": allow_self_register,
            },
            "summary": summary,
        }
        return payload, 200 if db_status["ok"] else 503

    def _count_retraining_samples(self, kind: str, label: str) -> int:
        folder = self.project_root / "backend" / "data" / "retraining" / kind
        if not folder.exists():
            return 0
        return sum(1 for path in folder.glob("*") if path.is_file() and path.name.lower().startswith(label.lower()))

    def _build_model_metric(self, row: ModelRegistry, incidents_count: int) -> dict:
        label = str(row.task or "").strip().lower()
        true_positives = self._count_retraining_samples("true_positives", label)
        false_positives = self._count_retraining_samples("false_positives", label)
        sample_total = true_positives + false_positives
        accuracy = round((true_positives / sample_total) * 100.0, 1) if sample_total else None
        details = dict(row.details or {})
        validation_errors = details.get("validation_errors") or []
        status = "disabled" if not row.enabled else str(row.health_state or "degraded").lower()

        return {
            "id": row.id,
            "task": row.task,
            "name": row.name,
            "version": str(details.get("version") or row.runtime),
            "status": status,
            "enabled": bool(row.enabled),
            "accuracy": accuracy,
            "totalPredictions": incidents_count,
            "falsePositives": false_positives,
            "trainingDataSize": sample_total,
            "runtime": row.runtime,
            "threshold": row.threshold,
            "healthState": row.health_state,
            "validationErrors": validation_errors,
            "lastUpdated": row.updated_at.strftime("%Y-%m-%d %H:%M UTC"),
        }

    def _build_history_signature(self, snapshot: dict) -> str:
        return json.dumps(
            {
                "db": snapshot.get("db", {}),
                "models": snapshot.get("models", []),
                "modelHealth": snapshot.get("modelHealth", {}),
                "metrics": snapshot.get("metrics", {}),
                "counts": snapshot.get("counts", {}),
                "sources": self._compact_source_summary(snapshot.get("sources", {})),
                "incidents": snapshot.get("incidents", {}),
                "inference": self._compact_inference_summary(snapshot.get("inference", {})),
            },
            sort_keys=True,
            default=str,
        )

    def _persist_snapshot(self, snapshot: dict) -> list[dict]:
        signature = self._build_history_signature(snapshot)
        Session = get_session()

        with self._lock:
            with Session() as session:
                last = session.scalars(
                    select(HealthSnapshot)
                    .where(HealthSnapshot.subject_type == "system")
                    .where(HealthSnapshot.subject_id == "runtime")
                    .order_by(HealthSnapshot.sampled_at.desc())
                    .limit(1)
                ).first()

                last_signature = None
                if last and isinstance(last.details, dict):
                    last_signature = last.details.get("signature")

                if signature != last_signature:
                    session.add(
                        HealthSnapshot(
                            id=f"HLTH-{uuid.uuid4().hex[:14].upper()}",
                            subject_type="system",
                            subject_id="runtime",
                            status="online",
                            summary="Runtime health snapshot",
                            details={
                                "sampledAt": snapshot.get("sampledAt"),
                                "db": snapshot.get("db", {}),
                                "metrics": snapshot.get("metrics", {}),
                                "models": snapshot.get("models", []),
                                "modelHealth": snapshot.get("modelHealth", {}),
                                "counts": snapshot.get("counts", {}),
                                "sources": self._compact_source_summary(snapshot.get("sources", {})),
                                "incidents": snapshot.get("incidents", {}),
                                "inference": self._compact_inference_summary(snapshot.get("inference", {})),
                                "signature": signature,
                            },
                        )
                    )
                    session.commit()

                history_rows = list(
                    session.scalars(
                        select(HealthSnapshot)
                        .where(HealthSnapshot.subject_type == "system")
                        .where(HealthSnapshot.subject_id == "runtime")
                        .order_by(HealthSnapshot.sampled_at.desc())
                        .limit(self.history_limit)
                    ).all()
                )

                overflow_rows = list(
                    session.scalars(
                        select(HealthSnapshot)
                        .where(HealthSnapshot.subject_type == "system")
                        .where(HealthSnapshot.subject_id == "runtime")
                        .order_by(HealthSnapshot.sampled_at.desc())
                        .offset(self.history_limit)
                    ).all()
                )
                if overflow_rows:
                    for row in overflow_rows:
                        session.delete(row)
                    session.commit()

        payload = []
        for row in reversed(history_rows):
            details = dict(row.details or {})
            details.pop("signature", None)
            payload.append(details)
        return payload

    def system_stats(self, *, camera_states: dict) -> dict:
        route_start = time.perf_counter()

        cpu_usage = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory()
        disk_root = Path.cwd().anchor or "C:\\"
        disk = psutil.disk_usage(disk_root)
        db_status = self._database_status()
        db_ok = bool(db_status["ok"])
        db_latency_ms = float(db_status.get("latencyMs") or 0.0)

        net = psutil.net_io_counters()
        net_total = (net.bytes_sent or 0) + (net.bytes_recv or 0)
        now_ts = time.time()
        if self._last_net_total is None or self._last_net_ts is None:
            network_mbps = 0.0
        else:
            dt = max(now_ts - self._last_net_ts, 1e-6)
            delta_bytes = max(0, net_total - self._last_net_total)
            network_mbps = round((delta_bytes * 8.0) / (dt * 1_000_000.0), 3)
        self._last_net_total = net_total
        self._last_net_ts = now_ts

        total_incidents = 0
        model_metrics: list[dict] = []
        model_rows: list[ModelRegistry] = []
        source_rows: list[StreamSource] = []
        incident_status_counts: dict[str, int] = {}
        active_incidents_by_type: dict[str, int] = {}
        try:
            Session = get_session()
            with Session() as session:
                total_incidents, model_counts, model_rows, source_rows, incident_status_counts, active_incidents_by_type = (
                    self._load_operational_rows(session)
                )
                model_metrics = [
                    self._build_model_metric(row, int(model_counts.get(row.id, 0)))
                    for row in model_rows
                ]
        except Exception:
            pass

        source_summary = self._build_source_summary(source_rows)
        model_summary = self._build_model_summary(model_rows)
        incident_summary = self._build_incident_summary(
            total_incidents=total_incidents,
            incident_status_counts=incident_status_counts,
            active_by_type=active_incidents_by_type,
        )
        inference_summary = self._build_inference_summary(camera_states=camera_states, model_rows=model_rows)

        active_streams = int(source_summary["active"])
        degraded_sources = int(source_summary["degraded"])
        active_incidents = int(incident_summary["active"])
        uptime_seconds = time.time() - self.system_start_ts
        uptime_str = self.format_uptime(uptime_seconds)
        api_latency_ms = round((time.perf_counter() - route_start) * 1000.0, 1)
        detector_status = (
            "online"
            if any(model.get("status") in {"active", "loaded", "warming"} for model in model_metrics)
            else "degraded"
            if any(model.get("status") in {"degraded", "failed"} for model in model_metrics)
            else "offline"
        )

        snapshot = {
            "metrics": {
                "cpu": round(cpu_usage, 1),
                "memory": round(mem.percent, 1),
                "disk": round(disk.percent, 1),
                "latency": api_latency_ms,
                "dbLatency": db_latency_ms,
                "networkMbps": network_mbps,
                "uptime": uptime_str,
                "inferenceLatency": inference_summary["averageLatencyMs"],
                "inferenceLatencyMax": inference_summary["maxLatencyMs"],
            },
            "sampledAt": datetime.utcnow().isoformat() + "Z",
            "db": db_status,
            "models": model_metrics,
            "modelHealth": model_summary,
            "services": [
                {"name": "API Gateway", "status": "online", "uptime": uptime_str, "responseTime": f"{api_latency_ms}ms"},
                {
                    "name": "Source Orchestrator",
                    "status": "online" if active_streams > 0 and degraded_sources == 0 else "degraded" if degraded_sources > 0 else "offline",
                    "uptime": uptime_str,
                    "responseTime": f"{db_latency_ms}ms" if db_ok else "n/a",
                },
                {
                    "name": "Detection Engine",
                    "status": detector_status if active_streams > 0 or model_metrics else "offline",
                    "uptime": uptime_str,
                    "responseTime": f"{inference_summary['averageLatencyMs']}ms",
                },
                {"name": "Database", "status": "online" if db_ok else "offline", "uptime": uptime_str, "responseTime": f"{db_latency_ms}ms" if db_ok else "n/a"},
            ],
            "sources": source_summary,
            "incidents": incident_summary,
            "inference": inference_summary,
            "counts": {
                "activeStreams": active_streams,
                "incidentsTotal": total_incidents,
                "activeIncidents": active_incidents,
                "degradedSources": degraded_sources,
                "enabledModels": model_summary["enabled"],
                "failedModels": model_summary["failed"],
            },
        }

        history = self._persist_snapshot(snapshot)
        return {
            **snapshot,
            "historyCount": len(history),
            "history": history[-12:],
        }

    def list_feedback(self, *, limit: int = 1000) -> list[dict]:
        Session = get_session()
        with Session() as session:
            rows = session.scalars(
                select(IncidentAction)
                .where(IncidentAction.action_type == "feedback-label")
                .order_by(IncidentAction.created_at.desc())
                .limit(limit)
            ).all()

            payload = []
            for row in rows:
                incident = row.incident
                payload.append(
                    {
                        "id": row.id,
                        "incident_id": row.incident_id,
                        "feedback_type": row.note,
                        "incident_type": incident.type if incident else None,
                        "camera_id": incident.camera_id if incident else None,
                        "confidence": incident.confidence if incident else None,
                        "status": incident.status if incident else None,
                        "location": incident.location if incident else None,
                        "created_at": row.created_at.isoformat() + "Z",
                    }
                )
            return payload

    @staticmethod
    def format_uptime(seconds_total: float) -> str:
        seconds_total = max(0, int(seconds_total))
        days, rem = divmod(seconds_total, 86400)
        hours, rem = divmod(rem, 3600)
        minutes, _ = divmod(rem, 60)
        if days > 0:
            return f"{days}d {hours}h {minutes}m"
        return f"{hours}h {minutes}m"

    @staticmethod
    def _database_status() -> dict:
        status = {
            "ok": True,
            "latencyMs": 0.0,
            "driver": None,
            "error": None,
        }
        try:
            Session = get_session()
            db_start = time.perf_counter()
            with Session() as session:
                bind = session.get_bind()
                status["driver"] = getattr(getattr(bind, "dialect", None), "name", None)
                session.execute(text("SELECT 1"))
            status["latencyMs"] = round((time.perf_counter() - db_start) * 1000.0, 1)
        except Exception as exc:
            status["ok"] = False
            status["error"] = str(exc)
        return status

    @staticmethod
    def _load_operational_rows(session) -> tuple[int, dict[str | None, int], list[ModelRegistry], list[StreamSource], dict[str, int], dict[str, int]]:
        total_incidents = session.query(func.count(Incident.id)).scalar() or 0
        model_counts = {
            model_id: count
            for model_id, count in session.execute(
                select(Incident.model_registry_id, func.count(Incident.id))
                .group_by(Incident.model_registry_id)
            ).all()
        }
        model_rows = list(session.scalars(select(ModelRegistry).order_by(ModelRegistry.name.asc())).all())
        source_rows = list(session.scalars(select(StreamSource).order_by(StreamSource.camera_id.asc(), StreamSource.id.asc())).all())
        incident_status_counts = {
            str(status or "unknown"): int(count)
            for status, count in session.execute(
                select(Incident.status, func.count(Incident.id))
                .group_by(Incident.status)
            ).all()
        }
        active_by_type = {
            str(event_type or "unknown"): int(count)
            for event_type, count in session.execute(
                select(Incident.type, func.count(Incident.id))
                .where(Incident.status.in_(ACTIVE_INCIDENT_STATUSES))
                .group_by(Incident.type)
            ).all()
        }
        return total_incidents, model_counts, model_rows, source_rows, incident_status_counts, active_by_type

    @staticmethod
    def _build_source_summary(source_rows: list[StreamSource]) -> dict:
        state_counts = Counter(str(row.state or "unknown") for row in source_rows)
        kind_counts = Counter(str(row.kind or "unknown") for row in source_rows)
        enabled_count = sum(1 for row in source_rows if bool(row.enabled))
        active_count = sum(1 for row in source_rows if str(row.state or "").lower() == "running")
        degraded_count = sum(1 for row in source_rows if bool(row.degraded))
        restart_count_total = sum(int(row.restart_count or 0) for row in source_rows)
        error_count_total = sum(int(row.error_count or 0) for row in source_rows)
        items = [
            {
                "id": row.id,
                "cameraId": row.camera_id,
                "label": row.label,
                "kind": row.kind,
                "state": row.state,
                "enabled": bool(row.enabled),
                "degraded": bool(row.degraded),
                "restartCount": int(row.restart_count or 0),
                "errorCount": int(row.error_count or 0),
                "lastFrameAt": row.last_frame_at.isoformat() + "Z" if row.last_frame_at else None,
                "lastError": row.last_error,
                "lastExitCode": row.last_exit_code,
            }
            for row in source_rows
        ]
        return {
            "total": len(source_rows),
            "enabled": enabled_count,
            "active": active_count,
            "degraded": degraded_count,
            "restartCountTotal": restart_count_total,
            "errorCountTotal": error_count_total,
            "byState": dict(sorted(state_counts.items())),
            "byKind": dict(sorted(kind_counts.items())),
            "items": items,
        }

    @staticmethod
    def _compact_source_summary(source_summary: dict) -> dict:
        payload = dict(source_summary or {})
        payload.pop("items", None)
        return payload

    @staticmethod
    def _build_model_summary(model_rows: list[ModelRegistry]) -> dict:
        state_counts = Counter(
            "disabled" if not bool(row.enabled) else str(row.health_state or "unknown").lower()
            for row in model_rows
        )
        return {
            "total": len(model_rows),
            "enabled": sum(1 for row in model_rows if bool(row.enabled)),
            "degraded": int(state_counts.get("degraded", 0)),
            "failed": int(state_counts.get("failed", 0)),
            "byHealthState": dict(sorted(state_counts.items())),
        }

    @staticmethod
    def _build_incident_summary(
        *,
        total_incidents: int,
        incident_status_counts: dict[str, int],
        active_by_type: dict[str, int],
    ) -> dict:
        active_total = sum(int(count) for count in (active_by_type or {}).values())
        return {
            "total": int(total_incidents or 0),
            "active": active_total,
            "activeByType": dict(sorted((active_by_type or {}).items())),
            "byStatus": dict(sorted((incident_status_counts or {}).items())),
        }

    @staticmethod
    def _build_inference_summary(*, camera_states: dict, model_rows: list[ModelRegistry]) -> dict:
        camera_latencies = [
            float(state.get("latency_ms") or 0.0)
            for state in (camera_states or {}).values()
            if float(state.get("latency_ms") or 0.0) > 0
        ]
        model_latency_by_task: dict[str, float] = {}
        for row in model_rows:
            details = dict(row.details or {})
            latency = details.get("last_latency_ms")
            if isinstance(latency, (int, float)) and float(latency) > 0:
                model_latency_by_task[str(row.task)] = round(float(latency), 1)

        all_latencies = camera_latencies + list(model_latency_by_task.values())
        sample_count = len(all_latencies)
        average_latency = round(sum(all_latencies) / sample_count, 1) if sample_count else 0.0
        max_latency = round(max(all_latencies), 1) if all_latencies else 0.0
        return {
            "averageLatencyMs": average_latency,
            "maxLatencyMs": max_latency,
            "sampleCount": sample_count,
            "cameraLatencyMs": {
                "average": round(sum(camera_latencies) / len(camera_latencies), 1) if camera_latencies else 0.0,
                "max": round(max(camera_latencies), 1) if camera_latencies else 0.0,
                "sampleCount": len(camera_latencies),
            },
            "modelLatencyMs": {
                "average": round(sum(model_latency_by_task.values()) / len(model_latency_by_task), 1) if model_latency_by_task else 0.0,
                "max": round(max(model_latency_by_task.values()), 1) if model_latency_by_task else 0.0,
                "byTask": dict(sorted(model_latency_by_task.items())),
            },
        }

    @staticmethod
    def _compact_inference_summary(inference_summary: dict) -> dict:
        payload = dict(inference_summary or {})
        if "cameraLatencyMs" in payload and isinstance(payload["cameraLatencyMs"], dict):
            payload["cameraLatencyMs"] = {
                key: payload["cameraLatencyMs"].get(key)
                for key in ("average", "max", "sampleCount")
            }
        if "modelLatencyMs" in payload and isinstance(payload["modelLatencyMs"], dict):
            payload["modelLatencyMs"] = {
                "average": payload["modelLatencyMs"].get("average"),
                "max": payload["modelLatencyMs"].get("max"),
                "taskCount": len((payload["modelLatencyMs"].get("byTask") or {})),
            }
        return payload
