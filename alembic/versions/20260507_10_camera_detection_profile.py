"""phase 10 camera detection profile + officer access + incident counts

Revision ID: 20260507_10
Revises: 20260421_09
Create Date: 2026-05-07

Adds:
- cameras.detection_profile, cameras.site_id, cameras.owner_user_id
- incidents.people_peak_count / people_unique_count / vehicle_* indexed columns
- officer_camera_access table for per-officer camera scoping

Backfills detection_profile from the legacy hardcoded VIOLENCE_CAMERAS /
CRASH_CAMERAS lists so existing rows route correctly without code changes.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260507_10"
down_revision = "20260421_09"
branch_labels = None
depends_on = None


_LEGACY_VIOLENCE_CAMERAS = ("CAM-042", "CAM-128", "CAM-089", "CAM-156")
_LEGACY_CRASH_CAMERAS = ("CAM-283", "CAM-074", "CAM-195", "CAM-267")


def _add_column_if_missing(table: str, column: sa.Column) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {col["name"] for col in inspector.get_columns(table)}
    if column.name in existing:
        return
    with op.batch_alter_table(table) as batch_op:
        batch_op.add_column(column)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    _add_column_if_missing(
        "cameras",
        sa.Column("detection_profile", sa.String(length=32), nullable=False, server_default="all"),
    )
    _add_column_if_missing("cameras", sa.Column("site_id", sa.String(length=64), nullable=True))
    _add_column_if_missing("cameras", sa.Column("owner_user_id", sa.String(), nullable=True))

    op.execute(sa.text("UPDATE cameras SET detection_profile = 'violence' WHERE id IN :ids").bindparams(
        sa.bindparam("ids", expanding=True)
    ).bindparams(ids=list(_LEGACY_VIOLENCE_CAMERAS)))
    op.execute(sa.text("UPDATE cameras SET detection_profile = 'crash' WHERE id IN :ids").bindparams(
        sa.bindparam("ids", expanding=True)
    ).bindparams(ids=list(_LEGACY_CRASH_CAMERAS)))

    incident_columns = {col["name"] for col in inspector.get_columns("incidents")}
    new_incident_columns = [
        sa.Column("people_peak_count", sa.Integer(), nullable=True),
        sa.Column("people_unique_count", sa.Integer(), nullable=True),
        sa.Column("vehicle_count", sa.Integer(), nullable=True),
        sa.Column("vehicle_peak_count", sa.Integer(), nullable=True),
        sa.Column("vehicle_unique_count", sa.Integer(), nullable=True),
    ]
    pending = [col for col in new_incident_columns if col.name not in incident_columns]
    if pending:
        with op.batch_alter_table("incidents") as batch_op:
            for col in pending:
                batch_op.add_column(col)

    if "officer_camera_access" not in set(inspector.get_table_names()):
        op.create_table(
            "officer_camera_access",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("camera_id", sa.String(length=64), sa.ForeignKey("cameras.id"), nullable=False),
            sa.Column("scope", sa.String(length=32), nullable=False, server_default="view"),
            sa.Column("granted_by_id", sa.String(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        )
        op.create_index("ix_officer_camera_access_user", "officer_camera_access", ["user_id"])
        op.create_index("ix_officer_camera_access_camera", "officer_camera_access", ["camera_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "officer_camera_access" in set(inspector.get_table_names()):
        op.drop_index("ix_officer_camera_access_camera", table_name="officer_camera_access")
        op.drop_index("ix_officer_camera_access_user", table_name="officer_camera_access")
        op.drop_table("officer_camera_access")

    incident_columns = {col["name"] for col in inspector.get_columns("incidents")}
    drop_incident = [
        name for name in (
            "people_peak_count",
            "people_unique_count",
            "vehicle_count",
            "vehicle_peak_count",
            "vehicle_unique_count",
        ) if name in incident_columns
    ]
    if drop_incident:
        with op.batch_alter_table("incidents") as batch_op:
            for name in drop_incident:
                batch_op.drop_column(name)

    camera_columns = {col["name"] for col in inspector.get_columns("cameras")}
    drop_camera = [name for name in ("detection_profile", "site_id", "owner_user_id") if name in camera_columns]
    if drop_camera:
        with op.batch_alter_table("cameras") as batch_op:
            for name in drop_camera:
                batch_op.drop_column(name)
