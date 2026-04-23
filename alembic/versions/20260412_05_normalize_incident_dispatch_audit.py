"""normalize incident dispatch/audit fields

Revision ID: 20260412_05
Revises: 20260401_04
Create Date: 2026-04-12

"""

from alembic import op
import sqlalchemy as sa

revision = "20260412_05"
down_revision = "20260401_04"
branch_labels = None
depends_on = None


def _resolve_user_reference(existing_columns: set[str], users_table_exists: bool, preferred: str, legacy: str) -> str:
    if preferred in existing_columns:
        return preferred

    if legacy not in existing_columns:
        return "NULL"

    if not users_table_exists:
        return "NULL"

    return (
        f"CASE "
        f"WHEN {legacy} IS NULL OR TRIM({legacy}) = '' THEN NULL "
        f"WHEN EXISTS (SELECT 1 FROM users WHERE id = {legacy}) THEN {legacy} "
        f"ELSE (SELECT id FROM users WHERE name = {legacy} LIMIT 1) "
        f"END"
    )


def _rebuild_incidents_with_constraints(bind, inspector):
    existing_columns = {col.get("name") for col in inspector.get_columns("incidents")}
    users_table_exists = "users" in inspector.get_table_names()

    if "incidents_temp" in inspector.get_table_names():
        op.drop_table("incidents_temp")

    op.create_table(
        "incidents_temp",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("incident_number", sa.Integer(), autoincrement=True, nullable=True, unique=True),
        sa.Column("type", sa.String(length=50), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("camera_id", sa.String(length=50), nullable=False),
        sa.Column("timestamp", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("acknowledged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ack_by_id", sa.String(length=120), nullable=True),
        sa.Column("assigned_security_id", sa.String(length=120), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("video_url", sa.String(length=512), nullable=True),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("extra", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["ack_by_id"], ["users.id"], name="fk_incidents_ack_by_id_users"),
        sa.ForeignKeyConstraint(["assigned_security_id"], ["users.id"], name="fk_incidents_assigned_security_id_users"),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 100", name="ck_incidents_confidence_range"),
        sa.CheckConstraint("acknowledged IN (0, 1)", name="ck_incidents_acknowledged_bool"),
        sa.CheckConstraint(
            "status IN ('active', 'acknowledged', 'dispatched', 'resolved')",
            name="ck_incidents_status_enum",
        ),
    )

    select_projection = {
        "id": "id" if "id" in existing_columns else "lower(hex(randomblob(16)))",
        "incident_number": "incident_number" if "incident_number" in existing_columns else "NULL",
        "type": "type" if "type" in existing_columns else "'unknown'",
        "severity": "severity" if "severity" in existing_columns else "'medium'",
        "location": "location" if "location" in existing_columns else "NULL",
        "camera_id": "camera_id" if "camera_id" in existing_columns else "'unknown-camera'",
        "timestamp": "timestamp" if "timestamp" in existing_columns else "0",
        "status": (
            "CASE "
            "WHEN status IN ('active', 'acknowledged', 'dispatched', 'resolved') THEN status "
            "WHEN status IN ('confirmed', 'pending_review') THEN 'active' "
            "WHEN status = 'dismissed' THEN 'resolved' "
            "ELSE 'active' END"
            if "status" in existing_columns
            else "'active'"
        ),
        "acknowledged": (
            "CASE WHEN acknowledged IN (1, '1', 'true', 'TRUE') THEN 1 ELSE 0 END"
            if "acknowledged" in existing_columns
            else "0"
        ),
        "ack_by_id": _resolve_user_reference(existing_columns, users_table_exists, "ack_by_id", "ack_by"),
        "assigned_security_id": _resolve_user_reference(
            existing_columns, users_table_exists, "assigned_security_id", "assigned_security"
        ),
        "description": "description" if "description" in existing_columns else "NULL",
        "confidence": "confidence" if "confidence" in existing_columns else "0.0",
        "video_url": "video_url" if "video_url" in existing_columns else "NULL",
        "model": "model" if "model" in existing_columns else "NULL",
        "extra": "extra" if "extra" in existing_columns else "NULL",
        "created_at": "created_at" if "created_at" in existing_columns else "CURRENT_TIMESTAMP",
        "updated_at": "updated_at" if "updated_at" in existing_columns else "CURRENT_TIMESTAMP",
    }

    target_columns = ", ".join(select_projection.keys())
    source_columns = ", ".join(f"{expr} AS {column}" for column, expr in select_projection.items())
    op.execute(f"INSERT INTO incidents_temp ({target_columns}) SELECT {source_columns} FROM incidents")
    op.drop_table("incidents")
    op.rename_table("incidents_temp", "incidents")
    op.create_index(op.f("ix_incidents_timestamp"), "incidents", ["timestamp"])
    op.create_index(op.f("ix_incidents_camera_timestamp"), "incidents", ["camera_id", "timestamp"])
    op.create_index(op.f("ix_incidents_status_timestamp"), "incidents", ["status", "timestamp"])
    op.create_index(op.f("ix_incidents_type_timestamp"), "incidents", ["type", "timestamp"])


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "incidents" in inspector.get_table_names():
        if bind.dialect.name == "sqlite":
            _rebuild_incidents_with_constraints(bind, inspector)
        else:
            if "ack_by_id" not in [col.get("name") for col in inspector.get_columns("incidents")]:
                op.add_column("incidents", sa.Column("ack_by_id", sa.String(length=120), nullable=True))
            if "assigned_security_id" not in [col.get("name") for col in inspector.get_columns("incidents")]:
                op.add_column("incidents", sa.Column("assigned_security_id", sa.String(length=120), nullable=True))

            op.create_foreign_key(
                "fk_incidents_ack_by_id_users",
                "incidents",
                "users",
                ["ack_by_id"],
                ["id"],
            )
            op.create_foreign_key(
                "fk_incidents_assigned_security_id_users",
                "incidents",
                "users",
                ["assigned_security_id"],
                ["id"],
            )

    if "incident_dispatches" not in inspector.get_table_names():
        op.create_table(
            "incident_dispatches",
            sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column("incident_id", sa.String(length=255), nullable=False),
            sa.Column("user_id", sa.String(length=255), nullable=False),
            sa.Column("dispatched_by_id", sa.String(length=255), nullable=True),
            sa.Column("assigned_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], name="fk_dispatch_incident"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_dispatch_user"),
            sa.ForeignKeyConstraint(["dispatched_by_id"], ["users.id"], name="fk_dispatch_by_user"),
        )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "incident_dispatches" in inspector.get_table_names():
        op.drop_table("incident_dispatches")

    if "incidents" in inspector.get_table_names():
        if bind.dialect.name != "sqlite":
            try:
                op.drop_constraint("fk_incidents_ack_by_id_users", "incidents", type_="foreignkey")
            except Exception:
                pass
            try:
                op.drop_constraint("fk_incidents_assigned_security_id_users", "incidents", type_="foreignkey")
            except Exception:
                pass
        try:
            op.drop_column("incidents", "ack_by_id")
        except Exception:
            pass
        try:
            op.drop_column("incidents", "assigned_security_id")
        except Exception:
            pass
