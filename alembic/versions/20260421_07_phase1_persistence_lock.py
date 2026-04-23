"""phase 1 persistence lock

Revision ID: 20260421_07
Revises: 20260419_06
Create Date: 2026-04-21

"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from alembic import op
import sqlalchemy as sa

from backend.db.catalog import (
    default_camera_ids,
    default_camera_row,
    default_model_rows,
    default_stream_source_row,
    model_registry_id_for_incident,
    simulator_source_id,
)


revision = "20260421_07"
down_revision = "20260419_06"
branch_labels = None
depends_on = None


def _table_exists(inspector, table_name: str) -> bool:
    return table_name in inspector.get_table_names()


def _column_names(inspector, table_name: str) -> set[str]:
    return {column.get("name") for column in inspector.get_columns(table_name)}


def _index_names(inspector, table_name: str) -> set[str]:
    return {index.get("name") for index in inspector.get_indexes(table_name)}


def _foreign_key_names(inspector, table_name: str) -> set[str]:
    return {fk.get("name") for fk in inspector.get_foreign_keys(table_name)}


def _create_phase1_tables(inspector) -> None:
    if not _table_exists(inspector, "cameras"):
        op.create_table(
            "cameras",
            sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("location", sa.String(length=255), nullable=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("active_source_id", sa.String(length=64), nullable=True),
            sa.Column("health_status", sa.String(length=32), nullable=False, server_default="unknown"),
            sa.Column("health_summary", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if not _table_exists(inspector, "stream_sources"):
        op.create_table(
            "stream_sources",
            sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column("camera_id", sa.String(length=64), nullable=False),
            sa.Column("label", sa.String(length=120), nullable=False),
            sa.Column("kind", sa.String(length=32), nullable=False),
            sa.Column("uri", sa.String(length=512), nullable=True),
            sa.Column("device_name", sa.String(length=120), nullable=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("state", sa.String(length=32), nullable=False, server_default="idle"),
            sa.Column("restart_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_frame_at", sa.DateTime(), nullable=True),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], name="fk_stream_sources_camera_id_cameras"),
        )
        op.create_index("ix_stream_sources_camera_primary", "stream_sources", ["camera_id", "is_primary"], unique=False)

    if not _table_exists(inspector, "model_registry"):
        op.create_table(
            "model_registry",
            sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("task", sa.String(length=50), nullable=False),
            sa.Column("runtime", sa.String(length=50), nullable=False),
            sa.Column("artifact_path", sa.String(length=512), nullable=False),
            sa.Column("config_path", sa.String(length=512), nullable=True),
            sa.Column("threshold", sa.Float(), nullable=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("health_state", sa.String(length=32), nullable=False, server_default="unknown"),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("task", name="uq_model_registry_task"),
        )
        op.create_index("ix_model_registry_task_enabled", "model_registry", ["task", "enabled"], unique=False)

    if not _table_exists(inspector, "incident_actions"):
        op.create_table(
            "incident_actions",
            sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column("incident_id", sa.String(), nullable=False),
            sa.Column("actor_user_id", sa.String(), nullable=True),
            sa.Column("action_type", sa.String(length=32), nullable=False),
            sa.Column("target_user_id", sa.String(), nullable=True),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], name="fk_incident_actions_incident"),
            sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name="fk_incident_actions_actor"),
            sa.ForeignKeyConstraint(["target_user_id"], ["users.id"], name="fk_incident_actions_target_user"),
        )
        op.create_index("ix_incident_actions_incident_created", "incident_actions", ["incident_id", "created_at"], unique=False)
        op.create_index("ix_incident_actions_actor_created", "incident_actions", ["actor_user_id", "created_at"], unique=False)

    if not _table_exists(inspector, "incident_artifacts"):
        op.create_table(
            "incident_artifacts",
            sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column("incident_id", sa.String(), nullable=False),
            sa.Column("artifact_kind", sa.String(length=32), nullable=False),
            sa.Column("storage_path", sa.String(length=512), nullable=False),
            sa.Column("mime_type", sa.String(length=120), nullable=True),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], name="fk_incident_artifacts_incident"),
        )
        op.create_index("ix_incident_artifacts_incident_kind", "incident_artifacts", ["incident_id", "artifact_kind"], unique=False)

    if not _table_exists(inspector, "health_snapshots"):
        op.create_table(
            "health_snapshots",
            sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column("subject_type", sa.String(length=32), nullable=False),
            sa.Column("subject_id", sa.String(length=120), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("summary", sa.String(length=255), nullable=True),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column("sampled_at", sa.DateTime(), nullable=False),
        )
        op.create_index(
            "ix_health_snapshots_subject_sampled",
            "health_snapshots",
            ["subject_type", "subject_id", "sampled_at"],
            unique=False,
        )


def _seed_baseline_catalog(bind) -> None:
    metadata = sa.MetaData()
    incidents = sa.Table("incidents", metadata, autoload_with=bind)
    cameras = sa.Table("cameras", metadata, autoload_with=bind)
    stream_sources = sa.Table("stream_sources", metadata, autoload_with=bind)
    model_registry = sa.Table("model_registry", metadata, autoload_with=bind)

    camera_ids = set(default_camera_ids())
    camera_ids.update(
        camera_id
        for camera_id in bind.execute(sa.select(incidents.c.camera_id).distinct()).scalars()
        if camera_id
    )

    existing_cameras = set(bind.execute(sa.select(cameras.c.id)).scalars())
    now = datetime.utcnow()
    new_cameras = []
    for camera_id in sorted(camera_ids):
        if camera_id in existing_cameras:
            continue
        row = default_camera_row(camera_id)
        row["created_at"] = now
        row["updated_at"] = now
        new_cameras.append(row)
    if new_cameras:
        bind.execute(sa.insert(cameras), new_cameras)

    existing_sources = set(bind.execute(sa.select(stream_sources.c.id)).scalars())
    new_sources = []
    for camera_id in sorted(camera_ids):
        source_id = simulator_source_id(camera_id)
        if source_id in existing_sources:
            continue
        row = default_stream_source_row(camera_id)
        row["created_at"] = now
        row["updated_at"] = now
        new_sources.append(row)
    if new_sources:
        bind.execute(sa.insert(stream_sources), new_sources)

    for camera_id in sorted(camera_ids):
        bind.execute(
            cameras.update()
            .where(cameras.c.id == camera_id)
            .values(active_source_id=simulator_source_id(camera_id))
        )

    repo_root = Path(__file__).resolve().parents[2]
    existing_models = set(bind.execute(sa.select(model_registry.c.id)).scalars())
    new_models = []
    for row in default_model_rows(repo_root=repo_root):
        if row["id"] in existing_models:
            continue
        row["created_at"] = now
        row["updated_at"] = now
        new_models.append(row)
    if new_models:
        bind.execute(sa.insert(model_registry), new_models)


def _extend_incidents(bind, inspector) -> None:
    existing_columns = _column_names(inspector, "incidents")
    existing_foreign_keys = _foreign_key_names(inspector, "incidents")

    needs_alter = any(
        column_name not in existing_columns
        for column_name in [
            "source_id",
            "resolved_by_id",
            "resolved_at",
            "rejected_by_id",
            "rejected_at",
            "closure_note",
            "model_registry_id",
        ]
    ) or any(
        fk_name not in existing_foreign_keys
        for fk_name in [
            "fk_incidents_camera_id_cameras",
            "fk_incidents_source_id_stream_sources",
            "fk_incidents_resolved_by_id_users",
            "fk_incidents_rejected_by_id_users",
            "fk_incidents_model_registry_id",
        ]
    )

    if needs_alter:
        with op.batch_alter_table("incidents", recreate="always" if bind.dialect.name == "sqlite" else "auto") as batch_op:
            if "source_id" not in existing_columns:
                batch_op.add_column(sa.Column("source_id", sa.String(length=64), nullable=True))
            if "resolved_by_id" not in existing_columns:
                batch_op.add_column(sa.Column("resolved_by_id", sa.String(length=120), nullable=True))
            if "resolved_at" not in existing_columns:
                batch_op.add_column(sa.Column("resolved_at", sa.DateTime(), nullable=True))
            if "rejected_by_id" not in existing_columns:
                batch_op.add_column(sa.Column("rejected_by_id", sa.String(length=120), nullable=True))
            if "rejected_at" not in existing_columns:
                batch_op.add_column(sa.Column("rejected_at", sa.DateTime(), nullable=True))
            if "closure_note" not in existing_columns:
                batch_op.add_column(sa.Column("closure_note", sa.Text(), nullable=True))
            if "model_registry_id" not in existing_columns:
                batch_op.add_column(sa.Column("model_registry_id", sa.String(length=64), nullable=True))

            if "fk_incidents_camera_id_cameras" not in existing_foreign_keys:
                batch_op.create_foreign_key("fk_incidents_camera_id_cameras", "cameras", ["camera_id"], ["id"])
            if "fk_incidents_source_id_stream_sources" not in existing_foreign_keys:
                batch_op.create_foreign_key("fk_incidents_source_id_stream_sources", "stream_sources", ["source_id"], ["id"])
            if "fk_incidents_resolved_by_id_users" not in existing_foreign_keys:
                batch_op.create_foreign_key("fk_incidents_resolved_by_id_users", "users", ["resolved_by_id"], ["id"])
            if "fk_incidents_rejected_by_id_users" not in existing_foreign_keys:
                batch_op.create_foreign_key("fk_incidents_rejected_by_id_users", "users", ["rejected_by_id"], ["id"])
            if "fk_incidents_model_registry_id" not in existing_foreign_keys:
                batch_op.create_foreign_key("fk_incidents_model_registry_id", "model_registry", ["model_registry_id"], ["id"])

    refreshed = sa.inspect(bind)
    existing_indexes = _index_names(refreshed, "incidents")
    if "ix_incidents_source_timestamp" not in existing_indexes:
        op.create_index("ix_incidents_source_timestamp", "incidents", ["source_id", "timestamp"], unique=False)
    if "ix_incidents_model_timestamp" not in existing_indexes:
        op.create_index("ix_incidents_model_timestamp", "incidents", ["model_registry_id", "timestamp"], unique=False)

    if _table_exists(refreshed, "demo_requests"):
        demo_indexes = _index_names(refreshed, "demo_requests")
        if "ix_demo_requests_status_created" not in demo_indexes:
            op.create_index("ix_demo_requests_status_created", "demo_requests", ["status", "created_at"], unique=False)


def _coerce_json(value):
    if value is None or isinstance(value, dict):
        return value
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def _stable_backfill_id(prefix: str, *parts: object, suffix: str | None = None) -> str:
    payload = "::".join("" if part is None else str(part) for part in parts)
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16].upper()
    tokens = [prefix, digest]
    if suffix:
        tokens.append(str(suffix).upper())
    return "-".join(tokens)


def _backfill_incident_links(bind) -> None:
    metadata = sa.MetaData()
    incidents = sa.Table("incidents", metadata, autoload_with=bind)

    rows = bind.execute(
        sa.select(
            incidents.c.id,
            incidents.c.camera_id,
            incidents.c.source_id,
            incidents.c.type,
            incidents.c.model,
            incidents.c.model_registry_id,
            incidents.c.status,
            incidents.c.ack_by_id,
            incidents.c.resolved_by_id,
            incidents.c.resolved_at,
            incidents.c.updated_at,
            incidents.c.closure_note,
            incidents.c.extra,
        )
    ).mappings()

    for row in rows:
        updates = {}
        if not row["source_id"]:
            updates["source_id"] = simulator_source_id(row["camera_id"])
        if not row["model_registry_id"]:
            model_registry_id = model_registry_id_for_incident(row["type"], row["model"])
            if model_registry_id:
                updates["model_registry_id"] = model_registry_id
        if row["status"] == "resolved" and row["resolved_at"] is None:
            updates["resolved_at"] = row["updated_at"] or datetime.utcnow()
        if row["status"] == "resolved" and not row["resolved_by_id"] and row["ack_by_id"]:
            updates["resolved_by_id"] = row["ack_by_id"]
        extra = _coerce_json(row["extra"]) or {}
        if not row["closure_note"] and extra.get("resolution_type"):
            updates["closure_note"] = str(extra["resolution_type"])

        if updates:
            bind.execute(
                incidents.update()
                .where(incidents.c.id == row["id"])
                .values(**updates)
            )


def _backfill_incident_artifacts(bind) -> None:
    metadata = sa.MetaData()
    incidents = sa.Table("incidents", metadata, autoload_with=bind)
    incident_artifacts = sa.Table("incident_artifacts", metadata, autoload_with=bind)

    existing = {
        (row["incident_id"], row["artifact_kind"], row["storage_path"])
        for row in bind.execute(
            sa.select(
                incident_artifacts.c.incident_id,
                incident_artifacts.c.artifact_kind,
                incident_artifacts.c.storage_path,
            )
        ).mappings()
    }

    to_insert = []
    for row in bind.execute(
        sa.select(incidents.c.id, incidents.c.video_url, incidents.c.created_at)
    ).mappings():
        storage_path = row["video_url"]
        if not storage_path:
            continue
        key = (row["id"], "video", storage_path)
        if key in existing:
            continue
        to_insert.append(
            {
                "id": _stable_backfill_id("ART", row["id"], "video", storage_path, suffix="VIDEO"),
                "incident_id": row["id"],
                "artifact_kind": "video",
                "storage_path": storage_path,
                "mime_type": "video/mp4" if str(storage_path).lower().endswith(".mp4") else None,
                "details": {"backfilled": True},
                "created_at": row["created_at"] or datetime.utcnow(),
            }
        )
        existing.add(key)

    if to_insert:
        bind.execute(sa.insert(incident_artifacts), to_insert)


def _backfill_incident_actions(bind) -> None:
    metadata = sa.MetaData()
    incidents = sa.Table("incidents", metadata, autoload_with=bind)
    dispatches = sa.Table("incident_dispatches", metadata, autoload_with=bind)
    actions = sa.Table("incident_actions", metadata, autoload_with=bind)

    existing_keys = {
        (
            row["incident_id"],
            row["action_type"],
            row["target_user_id"] or "",
            row["created_at"],
        )
        for row in bind.execute(
            sa.select(
                actions.c.incident_id,
                actions.c.action_type,
                actions.c.target_user_id,
                actions.c.created_at,
            )
        ).mappings()
    }

    to_insert = []

    for row in bind.execute(
        sa.select(
            incidents.c.id,
            incidents.c.acknowledged,
            incidents.c.ack_by_id,
            incidents.c.status,
            incidents.c.resolved_by_id,
            incidents.c.resolved_at,
            incidents.c.closure_note,
            incidents.c.created_at,
            incidents.c.updated_at,
            incidents.c.extra,
        )
    ).mappings():
        base_created_at = row["updated_at"] or row["created_at"] or datetime.utcnow()
        if row["acknowledged"] and row["ack_by_id"]:
            key = (row["id"], "acknowledge", "", base_created_at)
            if key not in existing_keys:
                to_insert.append(
                    {
                        "id": _stable_backfill_id(
                            "ACT",
                            row["id"],
                            "acknowledge",
                            row["ack_by_id"],
                            base_created_at,
                            suffix="ACK",
                        ),
                        "incident_id": row["id"],
                        "actor_user_id": row["ack_by_id"],
                        "action_type": "acknowledge",
                        "target_user_id": None,
                        "note": None,
                        "details": {"backfilled": True},
                        "created_at": base_created_at,
                    }
                )
                existing_keys.add(key)

        if row["status"] == "resolved" or row["resolved_at"] is not None:
            resolved_created_at = row["resolved_at"] or base_created_at
            key = (row["id"], "resolve", "", resolved_created_at)
            if key not in existing_keys:
                to_insert.append(
                    {
                        "id": _stable_backfill_id(
                            "ACT",
                            row["id"],
                            "resolve",
                            row["resolved_by_id"] or row["ack_by_id"],
                            resolved_created_at,
                            suffix="RES",
                        ),
                        "incident_id": row["id"],
                        "actor_user_id": row["resolved_by_id"] or row["ack_by_id"],
                        "action_type": "resolve",
                        "target_user_id": None,
                        "note": row["closure_note"],
                        "details": {"backfilled": True},
                        "created_at": resolved_created_at,
                    }
                )
                existing_keys.add(key)

        extra = _coerce_json(row["extra"]) or {}
        feedback = extra.get("feedback")
        if feedback in {"confirm", "reject"}:
            key = (row["id"], "feedback-label", "", base_created_at)
            if key not in existing_keys:
                to_insert.append(
                    {
                        "id": _stable_backfill_id(
                            "ACT",
                            row["id"],
                            "feedback-label",
                            feedback,
                            base_created_at,
                            suffix="FDBK",
                        ),
                        "incident_id": row["id"],
                        "actor_user_id": row["ack_by_id"],
                        "action_type": "feedback-label",
                        "target_user_id": None,
                        "note": str(feedback),
                        "details": {"backfilled": True},
                        "created_at": base_created_at,
                    }
                )
                existing_keys.add(key)

    for row in bind.execute(
        sa.select(
            dispatches.c.id,
            dispatches.c.incident_id,
            dispatches.c.user_id,
            dispatches.c.dispatched_by_id,
            dispatches.c.assigned_at,
        )
    ).mappings():
        key = (row["incident_id"], "dispatch", row["user_id"] or "", row["assigned_at"])
        if key in existing_keys:
            continue
        to_insert.append(
            {
                "id": _stable_backfill_id(
                    "ACT",
                    row["id"],
                    row["incident_id"],
                    "dispatch",
                    row["user_id"],
                    row["assigned_at"],
                    suffix="DSP",
                ),
                "incident_id": row["incident_id"],
                "actor_user_id": row["dispatched_by_id"],
                "action_type": "dispatch",
                "target_user_id": row["user_id"],
                "note": None,
                "details": {"backfilled": True, "dispatch_id": row["id"]},
                "created_at": row["assigned_at"] or datetime.utcnow(),
            }
        )
        existing_keys.add(key)

    if to_insert:
        bind.execute(sa.insert(actions), to_insert)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    _create_phase1_tables(inspector)
    _seed_baseline_catalog(bind)
    _extend_incidents(bind, sa.inspect(bind))
    _backfill_incident_links(bind)
    _backfill_incident_artifacts(bind)
    _backfill_incident_actions(bind)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if _table_exists(inspector, "incidents"):
        with op.batch_alter_table("incidents", recreate="always" if bind.dialect.name == "sqlite" else "auto") as batch_op:
            for constraint_name in [
                "fk_incidents_camera_id_cameras",
                "fk_incidents_source_id_stream_sources",
                "fk_incidents_resolved_by_id_users",
                "fk_incidents_rejected_by_id_users",
                "fk_incidents_model_registry_id",
            ]:
                try:
                    batch_op.drop_constraint(constraint_name, type_="foreignkey")
                except Exception:
                    pass

            for column_name in [
                "source_id",
                "resolved_by_id",
                "resolved_at",
                "rejected_by_id",
                "rejected_at",
                "closure_note",
                "model_registry_id",
            ]:
                if column_name in _column_names(inspector, "incidents"):
                    batch_op.drop_column(column_name)

    refreshed = sa.inspect(bind)
    if _table_exists(refreshed, "incidents"):
        for index_name in ["ix_incidents_source_timestamp", "ix_incidents_model_timestamp"]:
            if index_name in _index_names(refreshed, "incidents"):
                op.drop_index(index_name, table_name="incidents")

    if _table_exists(refreshed, "demo_requests") and "ix_demo_requests_status_created" in _index_names(refreshed, "demo_requests"):
        op.drop_index("ix_demo_requests_status_created", table_name="demo_requests")

    for table_name in [
        "health_snapshots",
        "incident_artifacts",
        "incident_actions",
        "model_registry",
        "stream_sources",
        "cameras",
    ]:
        if _table_exists(sa.inspect(bind), table_name):
            op.drop_table(table_name)
