"""swap violence V6 model registry row for V10

Revision ID: 20260510_11
Revises: 20260507_10
Create Date: 2026-05-10

Replaces the legacy ``MODEL-VIOLENCE-V6`` registry row with the production
``MODEL-VIOLENCE-V10`` row that ships with the new MobileNetV2-BiLSTM-Attn
TorchScript bundle. Existing incidents that reference the old row are
re-pointed at V10 so the FK stays valid before the legacy row is dropped.

This is a forward-only data migration; downgrade restores the legacy row
shell with the V6 artifact paths but leaves incidents pointing at V10
because the V6 weights may no longer exist on disk.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260510_11"
down_revision = "20260507_10"
branch_labels = None
depends_on = None


_OLD_ID = "MODEL-VIOLENCE-V6"
_NEW_ID = "MODEL-VIOLENCE-V10"
_NEW_NAME = "Vigil-Violence-V10-TorchScript"
_NEW_ARTIFACT = "backend/models/violence_detector_v10_ts.pt"
_NEW_CONFIG = "backend/models/violence_detector_v10_config.json"
_NEW_THRESHOLD = 0.50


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
    # Fresh installs seed the current active violence model directly via the
    # phase1 catalog (currently V11). When that happens, neither V6 nor V10
    # are present and the V10 INSERT below would collide on the UNIQUE
    # task='violence' slot. Detect that case and short-circuit -- the active
    # row already represents a newer model than this migration would install.
    active_violence_id = bind.execute(
        sa.text(
            "SELECT id FROM model_registry WHERE task = 'violence' LIMIT 1"
        )
    ).scalar()
    if active_violence_id and active_violence_id not in (_OLD_ID, _NEW_ID):
        return

    # Ordering matters: model_registry.task has a UNIQUE constraint and
    # incidents.model_registry_id is a non-cascading FK into model_registry.id.
    # On Postgres the FK is checked immediately, so we cannot re-point incidents
    # before V10 exists, and we cannot insert V10 while V6 still owns
    # task='violence'. The sequence below threads that needle:
    #   1. Park the V6 row on a placeholder task to free the UNIQUE slot.
    #   2. Insert V10 with task='violence'.
    #   3. Re-point incidents from V6 to V10.
    #   4. Drop the V6 row.
    if old_exists and not new_exists:
        bind.execute(
            sa.text(
                "UPDATE model_registry SET task = 'violence_legacy_v6', enabled = FALSE "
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
                "details": '{"origin": "phase11-v10-swap", "primary_detector": true}',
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
                    (:id, 'Vigil-Violence-V6-TorchScript', 'violence',
                     'torchscript', 'backend/models/violence_detector_v6_ts.pt',
                     'backend/models/violence_detector_v6_config.json',
                     0.315, TRUE, 'degraded',
                     '{"origin": "phase11-v10-swap-downgrade"}',
                     CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """
            ),
            {"id": _OLD_ID},
        )
