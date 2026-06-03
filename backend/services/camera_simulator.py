"""Background camera simulator for demo/live status endpoints."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Optional

from backend.ai.inference import run_inference
from backend.config import ACCIDENT_THRESHOLD, DEFAULT_CAMERAS, FIRE_THRESHOLD, VIOLENCE_THRESHOLD
from backend.services.camera_manager import (
    get_offline_mode_state,
    rotate_camera_video,
    update_camera_inference,
)
from backend.services.incident_storage import add_incident


class CameraSimulator:
    def __init__(self, camera_ids, video_dir, rotation_interval=120, violence_probability=0.10):
        self.camera_ids = list(camera_ids)
        self.video_dir = Path(video_dir)
        self.rotation_interval = float(rotation_interval)
        self.violence_probability = float(violence_probability)

        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.lock = threading.Lock()

        self.inference_count = 0
        self.blocked_until: dict[str, dict[str, float]] = {
            "violence": {},
            "crash": {},
            "fire": {},
        }
        self.last_video_rotation: dict[str, float] = {}
        self.processed_incident_keys: set[tuple[str, str]] = set()

        self.video_rotation_duration = self.rotation_interval
        self.event_cooldowns = {
            "violence": 40,
            "crash": 40,
            "fire": 40,
        }

        self.camera_states = {cid: self._initial_state(cid) for cid in self.camera_ids}

    def _initial_state(self, camera_id: str) -> dict:
        rel_path = rotate_camera_video(camera_id)
        return {
            "camera_id": camera_id,
            "status": "online",
            "video": rel_path,
            "event": "none",
            "confidence": 0.0,
            "last_update": None,
        }

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._simulation_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)

    def _ensure_video(self, camera_id: str) -> str:
        now = time.time()
        state = self.camera_states.setdefault(camera_id, self._initial_state(camera_id))
        current_video = state.get("video")
        last_rot = self.last_video_rotation.get(camera_id, 0.0)

        if not current_video or (now - last_rot) >= self.video_rotation_duration:
            current_video = rotate_camera_video(camera_id)
            state["video"] = current_video
            self.last_video_rotation[camera_id] = now

        return current_video or ""

    def _simulation_loop(self):
        while self.running:
            for camera_id in self.camera_ids:
                if not self.running:
                    break

                try:
                    rel_video_path = self._ensure_video(camera_id)
                    if not rel_video_path:
                        continue

                    video_path = str((self.video_dir / rel_video_path).resolve())
                    result = run_inference(video_path, camera_id=camera_id)

                    result.update(
                        {
                            "camera_id": camera_id,
                            "status": "online",
                            "video": rel_video_path,
                            "last_update": time.time(),
                        }
                    )

                    with self.lock:
                        self.camera_states.setdefault(camera_id, {}).update(result)
                        update_camera_inference(camera_id, result)
                        self.inference_count += 1

                    try:
                        from backend.app import emit_camera_update
                        from backend.services.camera_manager import camera_states as global_camera_states
                        state_to_emit = global_camera_states.get(camera_id)
                        if state_to_emit:
                            emit_camera_update(state_to_emit)
                    except Exception:
                        pass


                    self._maybe_create_incident(
                        camera_id=camera_id,
                        rel_video_path=rel_video_path,
                        abs_video_path=video_path,
                        result=result,
                    )

                except Exception as exc:
                    print(f"[SIM] Error processing {camera_id}: {exc}")

            time.sleep(self.rotation_interval)

    @staticmethod
    def _incident_candidates(result: dict) -> list[dict]:
        candidates = result.get("incident_candidates")
        if isinstance(candidates, list) and candidates:
            return [item for item in candidates if isinstance(item, dict)]
        if not isinstance(result, dict):
            return []
        return [result]

    @staticmethod
    def _threshold_for_event(event: str) -> float:
        if event == "violence":
            return float(VIOLENCE_THRESHOLD)
        if event == "crash":
            return float(ACCIDENT_THRESHOLD)
        if event == "fire":
            return float(FIRE_THRESHOLD)
        return 1.1

    def _maybe_create_incident(self, camera_id: str, rel_video_path: str, abs_video_path: str, result: dict):
        if get_offline_mode_state():
            return

        now = time.time()
        for candidate in self._incident_candidates(result):
            event = (candidate.get("event") or candidate.get("task") or "").lower()
            if event in {"car_crash", "traffic"}:
                event = "crash"
            if event not in {"violence", "crash", "fire"}:
                continue

            confidence = float(candidate.get("confidence", 0.0) or 0.0)
            threshold = candidate.get("threshold")
            try:
                threshold_value = float(threshold) if threshold is not None else self._threshold_for_event(event)
            except (TypeError, ValueError):
                threshold_value = self._threshold_for_event(event)
            if not candidate.get("is_incident") and confidence < threshold_value:
                continue

            blocked_until = self.blocked_until.setdefault(event, {}).get(camera_id, 0.0)
            incident_key = (abs_video_path, event)
            if now < blocked_until or incident_key in self.processed_incident_keys:
                continue

            extra = {
                "origin": "simulator",
                "label": (
                    "Possible fire detected"
                    if event == "fire"
                    else "Car crash detected"
                    if event == "crash"
                    else "Violence incident detected"
                ),
                "timestamp": candidate.get("timestamp") or result.get("timestamp"),
                "model_id": candidate.get("model_id"),
                "runtime": candidate.get("runtime"),
            }
            if event == "violence":
                people = int(
                    result.get("people_peak_count")
                    or result.get("people_unique_count")
                    or result.get("people_count")
                    or 0
                )
                if people:
                    extra["people_count"] = people
                    extra["people_peak_count"] = int(result.get("people_peak_count") or people)
                    extra["people_unique_count"] = int(result.get("people_unique_count") or 0)
                    person_word = "person" if people == 1 else "people"
                    extra["label"] = f"Violence incident involving {people} {person_word}"
            elif event == "crash":
                vehicles = int(
                    result.get("vehicle_unique_count")
                    or result.get("vehicle_peak_count")
                    or result.get("vehicle_count")
                    or 0
                )
                if vehicles:
                    extra["vehicle_count"] = vehicles
                    extra["vehicle_peak_count"] = int(result.get("vehicle_peak_count") or vehicles)
                    extra["vehicle_unique_count"] = int(result.get("vehicle_unique_count") or 0)
                    vehicle_word = "vehicle" if vehicles == 1 else "vehicles"
                    extra["label"] = f"Crash incident involving {vehicles} {vehicle_word}"

            add_incident(
                camera_id=camera_id,
                event_type=event,
                confidence=confidence,
                video_path=rel_video_path,
                model=candidate.get("model_name") or candidate.get("model") or result.get("model", "unknown"),
                extra=extra,
            )

            self.processed_incident_keys.add(incident_key)
            self.blocked_until.setdefault(event, {})[camera_id] = now + self.event_cooldowns[event]

    def get_stats(self) -> dict:
        with self.lock:
            return {
                "running": self.running,
                "inferences_run": self.inference_count,
                "rotation_interval": self.rotation_interval,
                "violence_probability": self.violence_probability,
                "violence_cooldown_s": self.event_cooldowns["violence"],
                "crash_cooldown_s": self.event_cooldowns["crash"],
                "fire_cooldown_s": self.event_cooldowns["fire"],
                "cameras_monitored": len(self.camera_ids),
            }


_simulator: Optional[CameraSimulator] = None
_simulator_lock = threading.Lock()


def get_simulator() -> CameraSimulator:
    global _simulator

    if _simulator is None:
        with _simulator_lock:
            if _simulator is None:
                project_root = Path(__file__).resolve().parents[2]
                _simulator = CameraSimulator(
                    camera_ids=DEFAULT_CAMERAS,
                    video_dir=project_root / "Videos",
                    rotation_interval=1.0,
                    violence_probability=0.15,
                )

    return _simulator


def start_camera_simulator():
    simulator = get_simulator()
    if not simulator.running:
        simulator.start()


def stop_camera_simulator():
    if _simulator and _simulator.running:
        _simulator.stop()
