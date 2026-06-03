"""swap violence V10 model registry row for V11 (Violence.pt)

Revision ID: 20260518_14
Revises: 20260517_13
Create Date: 2026-05-18

Replaces the ``MODEL-VIOLENCE-V10`` registry row with the production
``MODEL-VIOLENCE-V11`` row that ships with the ``Violence.pt`` TorchScript
bundle (MobileNetV2-BiLSTM-Attn with embedded sigmoid + Platt calibration).
Existing incidents referencing the old row are re-pointed at the new row
before the legacy row is dropped, so the FK stays valid.

Same Postgres-safe sequence as the V6 -> V10 swap: park the V10 row on a
placeholder task to free UNIQUE(task), insert V11, re-point incidents,
then drop the V10 row.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260518_14"
down_revision = "20260517_13"
branch_labels = None
depends_on = None


_OLD_ID = "MODEL-VIOLENCE-V10"
_NEW_ID = "MODEL-VIOLENCE-V11"
_NEW_NAME = "Vigil-Violence-V11"
_NEW_ARTIFACT = "backend/models/Violence.pt"
_NEW_CONFIG = "backend/models/Violence_config.json"
_NEW_THRESHOLD = 0.44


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
    active_violence_id = bind.execute(
        sa.text("SELECT id FROM model_registry WHERE task = 'violence' LIMIT 1")
    ).scalar()
    # If a newer violence model is already active (not the one this migration
    # swaps in or out), do nothing -- the future-state row already represents
    # what we'd otherwise install.
    if active_violence_id and active_violence_id not in (_OLD_ID, _NEW_ID):
        return

    if old_exists and not new_exists:
        bind.execute(
            sa.text(
                "UPDATE model_registry SET task = 'violence_legacy_v10', enabled = FALSE "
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
                    (:id, :name, 'violence', 'torchscript', :artifact, :config,
                     :threshold, TRUE, 'loaded',
                     :details,
                     CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """
            ),
            {
                "id": _NEW_ID,
                "name": _NEW_NAME,
                "artifact": _NEW_ARTIFACT,
                "config": _NEW_CONFIG,
                "threshold": _NEW_THRESHOLD,
                "details": '{"origin": "phase14-v11-swap", "primary_detector": true}',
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

    if not old_exists:
        bind.execute(
            sa.text(
                """
                INSERT INTO model_registry
                    (id, name, task, runtime, artifact_path, config_path,
                     threshold, enabled, health_state, details,
                     created_at, updated_at)
                VALUES
                    (:id, 'Vigil-Violence-V10-TorchScript', 'violence',
                     'torchscript', 'backend/models/violence_detector_v10_ts.pt',
                     'backend/models/violence_detector_v10_config.json',
                     0.50, TRUE, 'degraded',
                     '{"origin": "phase14-v11-swap-downgrade"}',
                     CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """
            ),
            {"id": _OLD_ID},
        )
