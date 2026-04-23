"""phase 3 media pipeline

Revision ID: 20260421_08
Revises: 20260421_07
Create Date: 2026-04-21

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260421_08"
down_revision = "20260421_07"
branch_labels = None
depends_on = None


def _column_names(inspector, table_name: str) -> set[str]:
    return {column.get("name") for column in inspector.get_columns(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_columns = _column_names(inspector, "stream_sources")

    with op.batch_alter_table("stream_sources", recreate="always" if bind.dialect.name == "sqlite" else "auto") as batch_op:
        if "degraded" not in existing_columns:
            batch_op.add_column(sa.Column("degraded", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "hls_manifest_path" not in existing_columns:
            batch_op.add_column(sa.Column("hls_manifest_path", sa.String(length=512), nullable=True))
        if "last_started_at" not in existing_columns:
            batch_op.add_column(sa.Column("last_started_at", sa.DateTime(), nullable=True))
        if "last_stopped_at" not in existing_columns:
            batch_op.add_column(sa.Column("last_stopped_at", sa.DateTime(), nullable=True))
        if "last_exit_code" not in existing_columns:
            batch_op.add_column(sa.Column("last_exit_code", sa.Integer(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_columns = _column_names(inspector, "stream_sources")

    with op.batch_alter_table("stream_sources", recreate="always" if bind.dialect.name == "sqlite" else "auto") as batch_op:
        for column_name in [
            "last_exit_code",
            "last_stopped_at",
            "last_started_at",
            "hls_manifest_path",
            "degraded",
        ]:
            if column_name in existing_columns:
                batch_op.drop_column(column_name)
