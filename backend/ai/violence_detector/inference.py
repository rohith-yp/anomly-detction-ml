"""TorchScript violence inference for the V11 production model bundle."""

from __future__ import annotations

__all__ = ["run_inference"]

import json
import os
import time
from pathlib import Path
from typing import Dict, Iterable

import cv2
import numpy as np
import torch

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_DIR = PROJECT_ROOT / "backend" / "models"

DEFAULT_MODEL_PATH = MODEL_DIR / "Violence.pt"
DEFAULT_CONFIG_PATH = MODEL_DIR / "Violence_config.json"
DEFAULT_THRESHOLD = 0.44
DEFAULT_PROFILE = "balanced"
DEFAULT_CLIP_LEN = 16
DEFAULT_FRAME_SIZE = 224

# CPU default keeps backend stable on Windows dev machines.
DEVICE = torch.device(os.getenv("VIOLENCE_DEVICE", "cpu"))

_MODEL_CACHE: Dict[str, torch.jit.ScriptModule] = {}
_CONFIG_CACHE: Dict[str, Dict] = {}


def _resolve_model_name(model_name: str) -> str:
    normalized = (model_name or "").strip().lower()
    aliases = {
        "mobilenet": "v11",
        "mobilenet_clip": "v11",
        "v11": "v11",
        "violence": "v11",
        "violence_v11": "v11",
        # Backward-compat aliases for callers naming earlier versions.
        "v10": "v11",
        "violence_v10": "v11",
        "v6": "v11",
        "violence_v6": "v11",
        "x3d": "v11",
    }
    if normalized not in aliases:
        raise ValueError(f"Unknown model: {model_name}")
    return aliases[normalized]


def _load_json(path: Path) -> Dict:
    key = str(path.resolve())
    if key not in _CONFIG_CACHE:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                _CONFIG_CACHE[key] = json.load(f)
        else:
            _CONFIG_CACHE[key] = {}
    return _CONFIG_CACHE[key]


def _model_paths() -> tuple[Path, Path]:
    model_path = Path(os.getenv("VIOLENCE_MODEL_TS", str(DEFAULT_MODEL_PATH)))
    config_path = Path(os.getenv("VIOLENCE_EXPORT_CONFIG", str(DEFAULT_CONFIG_PATH)))
    return model_path, config_path


def _patch_cuda_constants(module: torch.jit.ScriptModule) -> None:
    # The TorchScript bundle was traced on GPU and hardcodes device=cuda:0 inside
    # the LSTM hidden-state init. Rewrite every Device constant in the IR to
    # cpu so the bundle runs on CPU-only hosts (and on the demo laptop).
    target = DEVICE.type if DEVICE.type != "cuda" else f"cuda:{DEVICE.index or 0}"

    def visit(mod: torch.jit.ScriptModule) -> None:
        try:
            graph = mod.graph
        except Exception:
            graph = None
        if graph is not None:
            for node in graph.nodes():
                if node.kind() != "prim::Constant":
                    continue
                if str(node.output().type()) != "Device":
                    continue
                for attr in node.attributeNames():
                    if node.kindOf(attr) != "s":
                        continue
                    value = node.s(attr)
                    if value != target:
                        node.s_(attr, target)
        for child in mod.children():
            visit(child)

    visit(module)


def _load_model(model_name: str) -> torch.jit.ScriptModule:
    canonical = _resolve_model_name(model_name)
    if canonical in _MODEL_CACHE:
        return _MODEL_CACHE[canonical]

    model_path, _ = _model_paths()
    if not model_path.exists():
        raise FileNotFoundError(f"Model not found: {model_path}")

    model = torch.jit.load(str(model_path), map_location=DEVICE)
    _patch_cuda_constants(model)
    model.eval()
    _MODEL_CACHE[canonical] = model
    return model


def _sample_indices(total_frames: int, clip_len: int) -> np.ndarray:
    if total_frames <= 0:
        return np.zeros(clip_len, dtype=int)
    if total_frames == 1:
        return np.zeros(clip_len, dtype=int)
    return np.linspace(0, total_frames - 1, clip_len, dtype=int)


def _extract_frames(video_path: str, clip_len: int, frame_size: int) -> np.ndarray:
    """Sample `clip_len` frames evenly across the video via a single sequential pass.

    Random seeking with cv2.CAP_PROP_POS_FRAMES is slow on H.264/VP8 because
    every seek walks back to the nearest keyframe and re-decodes forward; on a
    2-4 second webcam clip this dominates inference cost. Reading sequentially
    and picking off frames whose index hits a target keeps the decoder going
    forward only.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")

    try:
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    except (TypeError, ValueError):
        total_frames = 0

    frames: list[np.ndarray] = []

    def _resize_rgb(raw: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(raw, cv2.COLOR_BGR2RGB)
        return cv2.resize(rgb, (frame_size, frame_size), interpolation=cv2.INTER_LINEAR)

    if total_frames > 0:
        # Deterministic linspace sampling — same indices we used to seek to.
        target_indices = _sample_indices(total_frames, clip_len)
        target_set = sorted(set(int(idx) for idx in target_indices))
        target_iter = iter(target_set)
        next_target = next(target_iter, None)
        current_index = 0
        decoded: dict[int, np.ndarray] = {}

        while next_target is not None:
            ok, raw = cap.read()
            if not ok or raw is None:
                break
            if current_index == next_target:
                decoded[current_index] = _resize_rgb(raw)
                next_target = next(target_iter, None)
            current_index += 1

        # Rebuild the frame list in the original (possibly-duplicate) order so
        # callers see the same sampling pattern they got before this change.
        for idx in target_indices:
            frame = decoded.get(int(idx))
            if frame is not None:
                frames.append(frame)
    else:
        # Container did not report a frame count (some webcam recordings).
        # Fall back to reading the first `clip_len` frames sequentially — this
        # is still cheaper than seeking and avoids ValueError loops.
        while len(frames) < clip_len:
            ok, raw = cap.read()
            if not ok or raw is None:
                break
            frames.append(_resize_rgb(raw))

    cap.release()

    if not frames:
        raise ValueError(f"No frames extracted from {video_path}")

    # Pad short clips by repeating the last decoded frame. Symmetric padding
    # (head + tail) would be nicer for some models, but the V11 backbone is
    # order-sensitive — duplicating the tail matches the pre-existing
    # behaviour and keeps test parity.
    while len(frames) < clip_len:
        frames.append(frames[-1].copy())

    return np.stack(frames[:clip_len], axis=0)


def _preprocess(frames: np.ndarray, mean: tuple, std: tuple) -> torch.Tensor:
    tensor = frames.astype(np.float32) / 255.0
    mean_arr = np.array(mean, dtype=np.float32)
    std_arr = np.array(std, dtype=np.float32)
    tensor = (tensor - mean_arr) / std_arr
    tensor = np.transpose(tensor, (0, 3, 1, 2))  # T, C, H, W
    tensor = np.expand_dims(tensor, axis=0)  # 1, T, C, H, W
    return torch.from_numpy(tensor).to(DEVICE)


def _iter_tensors(payload: object) -> Iterable[torch.Tensor]:
    if torch.is_tensor(payload):
        yield payload
    elif isinstance(payload, dict):
        for value in payload.values():
            yield from _iter_tensors(value)
    elif isinstance(payload, (list, tuple)):
        for value in payload:
            yield from _iter_tensors(value)


def _to_probability(value: float) -> float:
    if 0.0 <= value <= 1.0:
        return float(value)
    return float(torch.sigmoid(torch.tensor(value)).item())


def _extract_violence_probability(raw_output: object) -> float:
    # V11 wrapper already emits a sigmoid+Platt-calibrated probability in [0, 1].
    tensor = next(iter(_iter_tensors(raw_output)), None)
    if tensor is None:
        raise RuntimeError("Model output did not contain a tensor")

    data = tensor.detach().float().cpu()

    if data.shape and data.shape[-1] == 2:
        # Legacy two-class fallback. Max-pool the violence probability across
        # frames so a short burst that occupies only part of the clip isn't
        # averaged away by the calmer frames around it.
        probs = torch.softmax(data, dim=-1)[..., 1]
        return float(probs.max().item())

    if data.numel() == 1:
        # V11 normal path: the wrapper already pooled to one calibrated score.
        return _to_probability(float(data.item()))

    # Multi-element output without an explicit class axis: max-pool so the most
    # violent moment in the clip drives the verdict (reduces detection latency
    # on localized bursts vs. mean-pooling).
    return _to_probability(float(data.max().item()))


def _threshold_from_config(config: Dict) -> float:
    profile = os.getenv("TH_PROFILE", DEFAULT_PROFILE)
    profiles = config.get("threshold_profiles", {}) if isinstance(config, dict) else {}
    if isinstance(profiles, dict) and profile in profiles:
        return float(profiles[profile])
    if "deploy_threshold" in config:
        return float(config["deploy_threshold"])
    return DEFAULT_THRESHOLD


def _normalization(config: Dict) -> tuple[tuple, tuple]:
    norm = config.get("normalization") if isinstance(config, dict) else None
    if isinstance(norm, dict):
        mean = tuple(norm.get("mean", (0.485, 0.456, 0.406)))
        std = tuple(norm.get("std", (0.229, 0.224, 0.225)))
        return mean, std
    return (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


def run_inference(video_path: str, model_name: str = "mobilenet") -> Dict:
    """Run violence detection inference for a single video clip."""
    started = time.time()
    model_path, config_path = _model_paths()
    config = _load_json(config_path)
    clip_len = int(config.get("clip_len", DEFAULT_CLIP_LEN))
    frame_size = int(config.get("frame_size", DEFAULT_FRAME_SIZE))
    threshold = _threshold_from_config(config)
    mean, std = _normalization(config)

    try:
        frames = _extract_frames(video_path, clip_len=clip_len, frame_size=frame_size)
        inputs = _preprocess(frames, mean=mean, std=std)
        model = _load_model(model_name)

        with torch.no_grad():
            raw_output = model(inputs)

        violence_prob = _extract_violence_probability(raw_output)
        event = "violence" if violence_prob >= threshold else "normal"
        confidence = violence_prob if event == "violence" else (1.0 - violence_prob)

        return {
            "event": event,
            "confidence": round(float(confidence), 3),
            "score": round(float(violence_prob), 3),
            "threshold": round(float(threshold), 3),
            "model": f"violence_v11_ts:{model_path.name}",
            "latency_ms": int((time.time() - started) * 1000),
            "timestamp": time.time(),
        }
    except Exception as exc:
        return {
            "event": "error",
            "confidence": 0.0,
            "score": 0.0,
            "threshold": round(float(threshold), 3),
            "model": f"violence_v11_ts:{model_path.name}",
            "latency_ms": int((time.time() - started) * 1000),
            "timestamp": time.time(),
            "error": str(exc),
        }


if __name__ == "__main__":
    test_video = "demo.mp4"
    if Path(test_video).exists():
        print(run_inference(test_video))
    else:
        print(f"Test video not found: {test_video}")
