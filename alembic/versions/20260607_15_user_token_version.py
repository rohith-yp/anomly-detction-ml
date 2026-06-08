"""add token_version to users for token revocation

Revision ID: 20260607_15
Revises: 20260518_14
Create Date: 2026-06-07

Adds ``users.token_version`` so outstanding auth tokens can be revoked. A token
embeds the version it was minted with; the API rejects any token whose version
no longer matches the row. Bumping the column (suspend/deactivate, role change,
password change, logout-all) invalidates every previously issued token for that
user. Existing rows default to 0, which matches freshly issued tokens.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260607_15"
down_revision = "20260518_14"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column(
                "token_version",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("token_version")
