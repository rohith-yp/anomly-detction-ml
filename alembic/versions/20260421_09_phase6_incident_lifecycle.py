"""phase 6 incident lifecycle

Revision ID: 20260421_09
Revises: 20260421_08
Create Date: 2026-04-21

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260421_09"
down_revision = "20260421_08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    op.execute("UPDATE incidents SET status = 'rejected' WHERE status IN ('dismissed', 'not_resolved')")
    op.execute("UPDATE incidents SET status = 'active' WHERE status = 'confirmed'")
    op.execute("UPDATE incidents SET status = 'detected' WHERE status = 'pending_review'")

    with op.batch_alter_table("incidents", recreate="always" if bind.dialect.name == "sqlite" else "auto") as batch_op:
        batch_op.drop_constraint("ck_incidents_status_enum", type_="check")
        batch_op.create_check_constraint(
            "ck_incidents_status_enum",
            "status IN ('detected', 'active', 'acknowledged', 'dispatched', 'resolved', 'rejected')",
        )
        batch_op.alter_column(
            "status",
            existing_type=sa.String(length=32),
            nullable=False,
            server_default="detected",
        )


def downgrade() -> None:
    bind = op.get_bind()

    op.execute("UPDATE incidents SET status = 'active' WHERE status = 'detected'")
    op.execute("UPDATE incidents SET status = 'active' WHERE status = 'rejected'")

    with op.batch_alter_table("incidents", recreate="always" if bind.dialect.name == "sqlite" else "auto") as batch_op:
        batch_op.drop_constraint("ck_incidents_status_enum", type_="check")
        batch_op.create_check_constraint(
            "ck_incidents_status_enum",
            "status IN ('active', 'acknowledged', 'dispatched', 'resolved')",
        )
        batch_op.alter_column(
            "status",
            existing_type=sa.String(length=32),
            nullable=False,
            server_default="active",
        )
