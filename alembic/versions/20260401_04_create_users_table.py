"""create users table

Revision ID: 20260401_04
Revises: 20260301_03
Create Date: 2026-04-01

"""

from alembic import op
import sqlalchemy as sa

revision = "20260401_04"
down_revision = "20260301_03"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=120), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="officer"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("incidents", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("last_login", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id")
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)


def downgrade():
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
