"""Initial SDD Section 5 relational schema (10 tables, pgvector deferred).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-11
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_table(
        "learner_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "interests",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column(
            "skills",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column("budget_usd", sa.Numeric(10, 2), nullable=True),
        sa.Column("hours_per_week", sa.Numeric(5, 2), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "budget_usd IS NULL OR budget_usd >= 0",
            name="ck_learner_profiles_budget_non_negative",
        ),
        sa.CheckConstraint(
            "hours_per_week IS NULL OR hours_per_week >= 0",
            name="ck_learner_profiles_hours_non_negative",
        ),
    )

    op.create_table(
        "machines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("cpu_model", sa.Text(), nullable=True),
        sa.Column("gpu_model", sa.Text(), nullable=True),
        sa.Column("os", sa.Text(), nullable=True),
        sa.Column("storage_type", sa.Text(), nullable=True),
        sa.Column("ram_gb", sa.Numeric(8, 2), nullable=True),
        sa.Column("gpu_vram_gb", sa.Numeric(8, 2), nullable=True),
        sa.Column("storage_gb", sa.Numeric(10, 2), nullable=True),
        sa.Column("cpu_cores", sa.Integer(), nullable=True),
        sa.Column("has_gpu", sa.Boolean(), nullable=True),
        sa.Column(
            "user_edited",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("detected_raw", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("ram_gb IS NULL OR ram_gb > 0", name="ck_machines_ram_positive"),
        sa.CheckConstraint(
            "gpu_vram_gb IS NULL OR gpu_vram_gb >= 0",
            name="ck_machines_vram_non_negative",
        ),
        sa.CheckConstraint(
            "storage_gb IS NULL OR storage_gb > 0",
            name="ck_machines_storage_positive",
        ),
        sa.CheckConstraint(
            "cpu_cores IS NULL OR cpu_cores > 0",
            name="ck_machines_cpu_cores_positive",
        ),
    )
    op.create_index("ix_machines_user_id", "machines", ["user_id"])

    op.create_table(
        "tracks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.Text(), nullable=False, unique=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("interest", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "alternatives",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_table(
        "facts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "track_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tracks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'proposed'"),
        ),
        sa.Column("proposed_by", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('proposed', 'validated', 'approved', 'published', 'rejected', 'superseded')",
            name="ck_facts_valid_status",
        ),
    )
    op.create_index("ix_facts_track_status", "facts", ["track_id", "status"])
    op.create_index(
        "uq_facts_one_published_requirement_per_track",
        "facts",
        ["track_id", "key"],
        unique=True,
        postgresql_where=sa.text("status = 'published' AND key = 'hardware_requirement'"),
    )

    op.create_table(
        "fact_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "fact_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("facts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column(
            "approved_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("change_note", sa.Text(), nullable=True),
        sa.UniqueConstraint("fact_id", "version_no", name="uq_fact_versions_fact_version"),
        sa.CheckConstraint("version_no > 0", name="ck_fact_versions_version_positive"),
    )
    op.create_index("ix_fact_versions_fact_id", "fact_versions", ["fact_id"])

    op.create_table(
        "feasibility_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "machine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("machines.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "track_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tracks.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("verdict", sa.Text(), nullable=False),
        sa.Column("reasons", postgresql.JSONB(), nullable=False),
        sa.Column("workaround", postgresql.JSONB(), nullable=True),
        sa.Column(
            "fact_version_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            nullable=False,
        ),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "verdict IN ('feasible', 'feasible_with_workaround', 'not_feasible_locally')",
            name="ck_feasibility_results_valid_verdict",
        ),
    )
    op.create_index(
        "ix_feasibility_results_machine_track",
        "feasibility_results",
        ["machine_id", "track_id"],
    )

    op.create_table(
        "roadmap_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "track_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tracks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.UniqueConstraint("track_id", "position", name="uq_roadmap_steps_track_position"),
        sa.CheckConstraint("position > 0", name="ck_roadmap_steps_position_positive"),
    )

    op.create_table(
        "resources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "step_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("roadmap_steps.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_id", sa.Text(), nullable=True, unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("is_free", sa.Boolean(), nullable=False),
        sa.Column("default_rating", sa.Numeric(3, 2), nullable=True),
        sa.Column(
            "status",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'active'"),
        ),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'outdated', 'proposed')",
            name="ck_resources_valid_status",
        ),
    )
    op.create_index("ix_resources_step_id", "resources", ["step_id"])

    op.create_table(
        "resource_ratings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "resource_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("score", sa.SmallInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "user_id", "resource_id", name="uq_resource_ratings_user_resource"
        ),
        sa.CheckConstraint(
            "score >= 1 AND score <= 5",
            name="ck_resource_ratings_score_range",
        ),
    )
    op.create_index("ix_resource_ratings_resource_id", "resource_ratings", ["resource_id"])


def downgrade() -> None:
    op.drop_index("ix_resource_ratings_resource_id", table_name="resource_ratings")
    op.drop_table("resource_ratings")

    op.drop_index("ix_resources_step_id", table_name="resources")
    op.drop_table("resources")

    op.drop_table("roadmap_steps")

    op.drop_index("ix_feasibility_results_machine_track", table_name="feasibility_results")
    op.drop_table("feasibility_results")

    op.drop_index("ix_fact_versions_fact_id", table_name="fact_versions")
    op.drop_table("fact_versions")

    op.drop_index("uq_facts_one_published_requirement_per_track", table_name="facts")
    op.drop_index("ix_facts_track_status", table_name="facts")
    op.drop_table("facts")

    op.drop_table("tracks")

    op.drop_index("ix_machines_user_id", table_name="machines")
    op.drop_table("machines")

    op.drop_table("learner_profiles")
    op.drop_table("users")
