"""swap reserved fire model row for YOLOv8 fire detector

Revision ID: 20260516_12
Revises: 20260510_11
Create Date: 2026-05-16

Replaces the legacy ``MODEL-FIRE-RESERVED`` registry row with the active
``MODEL-FIRE-YOLOV8`` row that ships with the new single-class YOLOv8 fire
detector. Existing incidents that reference the old row are re-pointed at
the new row so the FK stays valid before the legacy row is dropped.

This follows the same Postgres-safe ordering used in the V6->V10 violence
swap: park the legacy row on a placeholder task to free UNIQUE(task), insert
the new row, repoint incidents, then delete the old row.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260516_12"
down_revision = "20260510_11"
branch_labels = None
depends_on = None


_OLD_ID = "MODEL-FIRE-RESERVED"
_NEW_ID = "MODEL-FIRE-YOLOV8"
_NEW_NAME = "Vigil-Fire-YOLOv8"
_NEW_ARTIFACT = "backend/models/fire_detector_yolo.pt"
_NEW_THRESHOLD = 0.40


def upgrade() -> None:
    bind = op.get_bind()

    new_exists = bind.execute(
        sa.text("SELECT 1 FROM model_registry WHERE id = :id"),
        {"id": _NEW_ID},
    ).first()
    old_exists = bind.execute(
        sa.text("SELECT 1 FROM model_registry WHERE id = :id"),
        {"id": _OLD_ID},
    ).first()

    if old_exists and not new_exists:
        bind.execute(
            sa.text(
                "UPDATE model_registry SET task = 'fire_legacy_reserved', enabled = FALSE "
                "WHERE id = :id"
            ),
            {"id": _OLD_ID},
        )

    if not new_exists:
        bind.execute(
            sa.text(
                """
                INSERT INTO model_registry
                    (id, name, task, runtime, artifact_path, config_path,
                     threshold, enabled, health_state, details,
                     created_at, updated_at)
                VALUES
                    (:id, :name, 'fire', 'ultralytics', :artifact, NULL,
                     :threshold, TRUE, 'loaded',
                     :details,
                     CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """
            ),
            {
                "id": _NEW_ID,
                "name": _NEW_NAME,
                "artifact": _NEW_ARTIFACT,
                "threshold": _NEW_THRESHOLD,
                "details": '{"origin": "phase12-fire-yolov8", "primary_detector": true, "classes": ["fire"]}',
            },
        )

    bind.execute(
        sa.text(
            "UPDATE incidents SET model_registry_id = :new WHERE model_registry_id = :old"
        ),
        {"new": _NEW_ID, "old": _OLD_ID},
    )

    bind.execute(
        sa.text("DELETE FROM model_registry WHERE id = :id"),
        {"id": _OLD_ID},
    )


def downgrade() -> None:
    bind = op.get_bind()

    old_exists = bind.execute(
        sa.text("SELECT 1 FROM model_registry WHERE id = :id"),
        {"id": _OLD_ID},
    ).first()
    new_exists = bind.execute(
        sa.text("SELECT 1 FROM model_registry WHERE id = :id"),
        {"id": _NEW_ID},
    ).first()

    if new_exists and not old_exists:
        bind.execute(
            sa.text(
                "UPDATE model_registry SET task = 'fire_legacy_yolov8', enabled = FALSE "
                "WHERE id = :id"
            ),
            {"id": _NEW_ID},
        )
        bind.execute(
            sa.text(
                """
                INSERT INTO model_registry
                    (id, name, task, runtime, artifact_path, config_path,
                     threshold, enabled, health_state, details,
                     created_at, updated_at)
                VALUES
                    (:id, 'Fire Detector (Reserved)', 'fire', 'onnx',
                     'backend/models/fire_detector.onnx', NULL,
                     0.55, FALSE, 'degraded',
                     '{"origin": "phase12-fire-yolov8-downgrade"}',
                     CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """
            ),
            {"id": _OLD_ID},
        )
        bind.execute(
            sa.text(
                "UPDATE incidents SET model_registry_id = :new WHERE model_registry_id = :old"
            ),
            {"new": _OLD_ID, "old": _NEW_ID},
        )
        bind.execute(
            sa.text("DELETE FROM model_registry WHERE id = :id"),
            {"id": _NEW_ID},
        )
