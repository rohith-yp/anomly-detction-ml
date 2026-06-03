"""Quick benchmark for the three production detectors.

Runs violence / crash / fire inference across the labeled retraining clips
and the bundled demo media, then reports per-clip results, confusion matrix,
and latency stats.
"""

from __future__ import annotations

import argparse
import glob
import os
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _unique_sorted(paths: list[str]) -> list[str]:
    """Deduplicate by basename across mirrored directories."""
    seen: set[str] = set()
    out: list[str] = []
    for p in sorted(paths):
        b = os.path.basename(p).lower()
        if b in seen:
            continue
        seen.add(b)
        out.append(p)
    return out


def _collect() -> dict[str, list[str]]:
    violence_pos = _unique_sorted(
        glob.glob(str(ROOT / "backend/data/retraining/true_positives/violence_*"))
    )
    violence_fp = _unique_sorted(
        glob.glob(str(ROOT / "backend/data/retraining/false_positives/violence_*"))
    )
    crash_pos = _unique_sorted(
        glob.glob(str(ROOT / "backend/data/retraining/true_positives/crash_*"))
    )
    bundled_violence = _unique_sorted(
        [
            p
            for p in glob.glob(str(ROOT / "backend/media/violence/*.mp4"))
            if "violence_" not in os.path.basename(p).lower()
        ]
    )
    bundled_crash = _unique_sorted(
        [
            p
            for p in glob.glob(str(ROOT / "backend/media/crash/*.mp4"))
            if "crash_" not in os.path.basename(p).lower()
        ]
    )
    return {
        "violence_positives_labeled": violence_pos,
        "violence_false_positives": violence_fp,
        "violence_bundled_unlabeled": bundled_violence,
        "crash_positives_labeled": crash_pos,
        "crash_bundled_unlabeled": bundled_crash,
    }


def _label(name: str) -> str:
    return os.path.basename(name)


def _section(title: str) -> None:
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def _stats(values: list[float]) -> str:
    if not values:
        return "no samples"
    mean = statistics.mean(values)
    p50 = statistics.median(values)
    p95 = sorted(values)[max(0, int(0.95 * len(values)) - 1)] if len(values) > 1 else values[0]
    return f"n={len(values):3d}  min={min(values):.0f}  p50={p50:.0f}  mean={mean:.0f}  p95={p95:.0f}  max={max(values):.0f}"


def bench_violence(clips: dict[str, list[str]]) -> None:
    from backend.ai.violence_detector import detect_violence, model_paths

    mp, cp = model_paths()
    _section("VIOLENCE DETECTOR -- Violence.pt (V11)")
    print(f"model   : {mp.name}    exists={mp.exists()}")
    print(f"config  : {cp.name}    exists={cp.exists()}")

    sets = [
        ("violence_positives_labeled", "violence", "Labeled true positives"),
        ("violence_false_positives", "normal", "Labeled false positives (must not fire)"),
        ("crash_positives_labeled", "normal", "Crash clips (should not fire violence)"),
        ("violence_bundled_unlabeled", None, "Bundled demo media (unlabeled)"),
    ]

    overall_tp = overall_fn = overall_tn = overall_fp = 0
    latency_all: list[float] = []

    for key, expected, label in sets:
        paths = clips[key]
        if not paths:
            continue
        print()
        print(f"--- {label} ({len(paths)} clips) ---")
        scores: list[float] = []
        latencies: list[float] = []
        for p in paths:
            t0 = time.time()
            r = detect_violence(p, model_name="mobilenet")
            dt = (time.time() - t0) * 1000
            score = float(r.get("score", 0))
            event = r.get("event", "?")
            threshold = float(r.get("threshold", 0.44))
            scores.append(score)
            latencies.append(dt)
            latency_all.append(dt)

            marker = " "
            if expected == "violence":
                if event == "violence":
                    overall_tp += 1
                    marker = "TP"
                else:
                    overall_fn += 1
                    marker = "FN"
            elif expected == "normal":
                if event == "violence":
                    overall_fp += 1
                    marker = "FP"
                else:
                    overall_tn += 1
                    marker = "TN"
            print(f"  [{marker}] score={score:.3f} thr={threshold:.2f} -> {event:9s} ({dt:5.0f}ms) {_label(p)[:60]}")
        if scores:
            print(f"      score   min={min(scores):.3f} mean={sum(scores)/len(scores):.3f} max={max(scores):.3f}")
            print(f"      latency {_stats(latencies)}")

    print()
    print("--- Violence summary (labeled clips only) ---")
    total_pos = overall_tp + overall_fn
    total_neg = overall_tn + overall_fp
    print(f"  Labeled positives : TP={overall_tp}  FN={overall_fn}   recall={overall_tp / max(1, total_pos):.1%}")
    print(f"  Labeled negatives : TN={overall_tn}  FP={overall_fp}   specificity={overall_tn / max(1, total_neg):.1%}")
    if (overall_tp + overall_fp) > 0:
        print(f"  Precision         : {overall_tp / (overall_tp + overall_fp):.1%}")
    if (total_pos + total_neg) > 0:
        print(f"  Accuracy          : {(overall_tp + overall_tn) / (total_pos + total_neg):.1%}")
    print(f"  Latency (all)     : {_stats(latency_all)} ms")


def bench_crash(clips: dict[str, list[str]]) -> None:
    from backend.ai.crash_detector import detect_crash
    from backend.config import ACCIDENT_THRESHOLD

    _section("CRASH DETECTOR -- mobilenetv2_lstm_finetuned.pt")
    print(f"threshold : {ACCIDENT_THRESHOLD}")

    sets = [
        ("crash_positives_labeled", "car_crash", "Labeled crash positives"),
        ("crash_bundled_unlabeled", None, "Bundled crash demo clips (unlabeled, expected positive)"),
        ("violence_positives_labeled", "normal", "Violence clips (should not fire crash)"),
    ]

    tp = fn = tn = fp = 0
    latency_all: list[float] = []
    for key, expected, label in sets:
        paths = clips[key]
        if not paths:
            continue
        print()
        print(f"--- {label} ({len(paths)} clips) ---")
        scores: list[float] = []
        latencies: list[float] = []
        for p in paths:
            t0 = time.time()
            r = detect_crash(p)
            dt = (time.time() - t0) * 1000
            score = float(r.get("score", r.get("confidence", 0)) or 0)
            event = r.get("event", "?")
            scores.append(score)
            latencies.append(dt)
            latency_all.append(dt)

            marker = " "
            if expected == "car_crash":
                if event == "car_crash":
                    tp += 1; marker = "TP"
                else:
                    fn += 1; marker = "FN"
            elif expected == "normal":
                if event == "car_crash":
                    fp += 1; marker = "FP"
                else:
                    tn += 1; marker = "TN"

            print(f"  [{marker}] score={score:.3f} -> {event:10s} ({dt:5.0f}ms) {_label(p)[:60]}")
        if scores:
            print(f"      score   min={min(scores):.3f} mean={sum(scores)/len(scores):.3f} max={max(scores):.3f}")
            print(f"      latency {_stats(latencies)}")

    print()
    print("--- Crash summary (labeled clips only) ---")
    total_pos = tp + fn
    total_neg = tn + fp
    print(f"  Labeled positives : TP={tp}  FN={fn}   recall={tp / max(1, total_pos):.1%}")
    print(f"  Labeled negatives : TN={tn}  FP={fp}   specificity={tn / max(1, total_neg):.1%}")
    print(f"  Latency (all)     : {_stats(latency_all)} ms")


def bench_fire(clips: dict[str, list[str]]) -> None:
    from backend.ai.fire_detector import detect_fire
    from backend.config import FIRE_THRESHOLD

    _section("FIRE DETECTOR -- fire_detector_yolo.pt (YOLOv8)")
    print(f"threshold : {FIRE_THRESHOLD}")
    print("(No labeled fire clips available -- measuring false-positive rate on non-fire footage.)")

    sets = [
        ("violence_positives_labeled", "normal", "Violence clips (negatives for fire)"),
        ("crash_positives_labeled", "normal", "Crash clips (negatives for fire)"),
        ("crash_bundled_unlabeled", None, "Bundled crash clips (unlabeled)"),
    ]

    fp_total = tn_total = 0
    latency_all: list[float] = []
    for key, expected, label in sets:
        paths = clips[key]
        if not paths:
            continue
        print()
        print(f"--- {label} ({len(paths)} clips) ---")
        scores: list[float] = []
        latencies: list[float] = []
        for p in paths:
            t0 = time.time()
            r = detect_fire(p)
            dt = (time.time() - t0) * 1000
            score = float(r.get("score", r.get("confidence", 0)) or 0)
            event = r.get("event", "?")
            scores.append(score)
            latencies.append(dt)
            latency_all.append(dt)

            marker = " "
            if expected == "normal":
                if event == "fire":
                    fp_total += 1; marker = "FP"
                else:
                    tn_total += 1; marker = "TN"

            print(f"  [{marker}] score={score:.3f} -> {event:9s} ({dt:5.0f}ms) {_label(p)[:60]}")
        if scores:
            print(f"      score   min={min(scores):.3f} mean={sum(scores)/len(scores):.3f} max={max(scores):.3f}")
            print(f"      latency {_stats(latencies)}")

    print()
    print("--- Fire summary (negative set only -- no labeled positives) ---")
    total_neg = fp_total + tn_total
    print(f"  False positives : FP={fp_total}  TN={tn_total}   FP-rate={fp_total / max(1, total_neg):.1%}")
    print(f"  Latency (all)   : {_stats(latency_all)} ms")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["violence", "crash", "fire"], help="Run only one detector")
    parser.add_argument("--max-per-set", type=int, default=None, help="Cap clips per set for speed")
    args = parser.parse_args()

    clips = _collect()
    if args.max_per_set:
        for k in list(clips):
            clips[k] = clips[k][: args.max_per_set]

    _section("INVENTORY")
    for k, v in clips.items():
        print(f"  {k:35s} {len(v)}")

    if args.only in (None, "violence"):
        bench_violence(clips)
    if args.only in (None, "crash"):
        bench_crash(clips)
    if args.only in (None, "fire"):
        bench_fire(clips)


if __name__ == "__main__":
    main()
