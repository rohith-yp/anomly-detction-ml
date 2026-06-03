"""Export analyst-labeled incidents as a training dataset.

Bundles incident clips that have been confirmed or rejected (via the
`feedback-label` incident action) into a labeled directory tree:

    out/
      <task>/
        true_positive/
          INC-XXXX_<camera>_<timestamp>.mp4
        false_positive/
          INC-XXXX_<camera>_<timestamp>.mp4
        manifest.json

This is the only "retraining" surface the runtime exposes. It does not
modify or replace any model artifacts.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from backend.config import MEDIA_ROOT
from backend.db import Incident, IncidentAction, IncidentArtifact, get_session

LABEL_CONFIRM = "confirm"
LABEL_REJECT = "reject"


def _resolve_clip(incident: Incident) -> Path | None:
    candidates: list[str] = []
    for artifact in incident.artifacts or []:
        if artifact.artifact_kind in {"clip", "video"} and artifact.storage_path:
            candidates.append(artifact.storage_path)
    if incident.video_url:
        candidates.append(incident.video_url)

    for raw in candidates:
        rel = str(raw).replace("\\", "/").lstrip("/")
        for prefix in ("api/media/", "videos/"):
            if rel.startswith(prefix):
                rel = rel[len(prefix):]
        for root in (MEDIA_ROOT, MEDIA_ROOT.parent.parent):
            candidate = (root / rel).resolve()
            if candidate.exists() and candidate.is_file():
                return candidate
    return None


def _label_for_incident(incident: Incident) -> str | None:
    actions = sorted(incident.actions or [], key=lambda a: a.created_at or datetime.min)
    label: str | None = None
    for action in actions:
        if action.action_type == "feedback-label":
            note = (action.note or "").strip().lower()
            if note in {LABEL_CONFIRM, LABEL_REJECT}:
                label = note
        elif action.action_type == "resolve":
            label = LABEL_CONFIRM
        elif action.action_type == "reject":
            label = LABEL_REJECT
    return label


def export_dataset(output_dir: Path, *, include_unlabeled: bool = False) -> dict:
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, dict[str, int]] = defaultdict(lambda: {"true_positive": 0, "false_positive": 0, "skipped": 0})
    manifest: dict[str, list[dict]] = defaultdict(list)

    Session = get_session()
    with Session() as session:
        incidents = session.scalars(select(Incident).order_by(Incident.timestamp.asc())).unique().all()

    for incident in incidents:
        task = (incident.type or "unknown").lower()
        label = _label_for_incident(incident)
        clip = _resolve_clip(incident)

        if not label and not include_unlabeled:
            counts[task]["skipped"] += 1
            continue
        if clip is None:
            counts[task]["skipped"] += 1
            continue

        bucket = "true_positive" if label == LABEL_CONFIRM else "false_positive" if label == LABEL_REJECT else "unlabeled"
        target_dir = output_dir / task / bucket
        target_dir.mkdir(parents=True, exist_ok=True)
        target_name = f"{incident.id}_{incident.camera_id}_{int(incident.timestamp or 0)}{clip.suffix.lower() or '.mp4'}"
        target_path = target_dir / target_name
        shutil.copy2(clip, target_path)

        manifest[task].append({
            "incident_id": incident.id,
            "camera_id": incident.camera_id,
            "timestamp": incident.timestamp,
            "label": label or "unlabeled",
            "confidence": incident.confidence,
            "source_path": str(clip),
            "target_path": str(target_path.relative_to(output_dir)),
        })
        if bucket in counts[task]:
            counts[task][bucket] += 1

    for task, entries in manifest.items():
        manifest_path = output_dir / task / "manifest.json"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps({"task": task, "entries": entries}, indent=2), encoding="utf-8")

    summary = {
        "exported_at": datetime.utcnow().isoformat(),
        "output_dir": str(output_dir),
        "tasks": dict(counts),
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export labeled incidents as training data.")
    parser.add_argument("--out", type=Path, required=True, help="Output directory")
    parser.add_argument("--include-unlabeled", action="store_true", help="Also export incidents that have no feedback label")
    args = parser.parse_args(argv)

    summary = export_dataset(args.out, include_unlabeled=args.include_unlabeled)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
