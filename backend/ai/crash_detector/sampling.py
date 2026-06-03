import numpy as np


def sample_frame_indices(num_total_frames: int, num_frames: int) -> np.ndarray:
    """Deterministic stride sampling for inference.

    Random sampling is appropriate during training but produces
    non-reproducible incident evidence at inference time, so the
    runtime path uses evenly spaced indices via `np.linspace`.
    """
    if num_total_frames <= 0:
        return np.zeros(num_frames, dtype=np.int64)
    if num_total_frames == 1:
        return np.zeros(num_frames, dtype=np.int64)
    return np.linspace(0, num_total_frames - 1, num_frames).astype(np.int64)
