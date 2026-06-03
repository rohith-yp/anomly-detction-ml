"""add manager_user_id to users

Revision ID: 20260517_13
Revises: 20260516_12
Create Date: 2026-05-17

Introduces an org-chart link between users: an officer's "team" is the set of
users whose ``manager_user_id`` points at that officer. Used to scope officer
permissions to the security users they manage.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260517_13"
down_revision = "20260516_12"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("manager_user_id", sa.String(), nullable=True))
        batch_op.create_foreign_key(
            "fk_users_manager_user_id",
            "users",
            ["manager_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_users_manager_user_id", ["manager_user_id"])


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_index("ix_users_manager_user_id")
        batch_op.drop_constraint("fk_users_manager_user_id", type_="foreignkey")
        batch_op.drop_column("manager_user_id")
