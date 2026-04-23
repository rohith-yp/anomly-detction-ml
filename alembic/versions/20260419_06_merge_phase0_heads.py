"""merge Phase 0 migration heads

Revision ID: 20260419_06
Revises: 20260412_05, 9b3419546980
Create Date: 2026-04-19

"""

from __future__ import annotations

revision = "20260419_06"
down_revision = ("20260412_05", "9b3419546980")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Merge the incident-audit and demo-request branches."""


def downgrade() -> None:
    """Unmerge the Phase 0 migration branches."""
