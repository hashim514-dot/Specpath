"""SQLAlchemy 2.0 ORM models matching SDD Section 5 (10 relational tables, pgvector deferred)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class UserModel(Base):
    """SDD Section 5: users table (auth mechanism and roles remain deferred)."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    learner_profile: Mapped[LearnerProfileModel | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    machines: Mapped[list[MachineModel]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    resource_ratings: Mapped[list[ResourceRatingModel]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class LearnerProfileModel(Base):
    """SDD Section 5: learner_profiles table (one profile per user)."""

    __tablename__ = "learner_profiles"
    __table_args__ = (
        CheckConstraint(
            "budget_usd IS NULL OR budget_usd >= 0",
            name="ck_learner_profiles_budget_non_negative",
        ),
        CheckConstraint(
            "hours_per_week IS NULL OR hours_per_week >= 0",
            name="ck_learner_profiles_hours_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    interests: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    skills: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    budget_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    hours_per_week: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped[UserModel] = relationship(back_populates="learner_profile")


class MachineModel(Base):
    """SDD Section 5: machines table (unknown hardware values stay NULL)."""

    __tablename__ = "machines"
    __table_args__ = (
        CheckConstraint("ram_gb IS NULL OR ram_gb > 0", name="ck_machines_ram_positive"),
        CheckConstraint(
            "gpu_vram_gb IS NULL OR gpu_vram_gb >= 0",
            name="ck_machines_vram_non_negative",
        ),
        CheckConstraint(
            "storage_gb IS NULL OR storage_gb > 0",
            name="ck_machines_storage_positive",
        ),
        CheckConstraint(
            "cpu_cores IS NULL OR cpu_cores > 0",
            name="ck_machines_cpu_cores_positive",
        ),
        Index("ix_machines_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    cpu_model: Mapped[str | None] = mapped_column(Text, nullable=True)
    gpu_model: Mapped[str | None] = mapped_column(Text, nullable=True)
    os: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    ram_gb: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    gpu_vram_gb: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    storage_gb: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    cpu_cores: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_gpu: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_device: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    user_edited: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    detected_raw: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[UserModel] = relationship(back_populates="machines")
    feasibility_results: Mapped[list[FeasibilityResultModel]] = relationship(
        back_populates="machine", cascade="all, delete-orphan"
    )


class TrackModel(Base):
    """SDD Section 5: tracks table (UUID primary key + unique readable slug)."""

    __tablename__ = "tracks"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    interest: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    alternatives: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    facts: Mapped[list[FactModel]] = relationship(
        back_populates="track", cascade="all, delete-orphan"
    )
    roadmap_steps: Mapped[list[RoadmapStepModel]] = relationship(
        back_populates="track", cascade="all, delete-orphan"
    )
    feasibility_results: Mapped[list[FeasibilityResultModel]] = relationship(
        back_populates="track", cascade="all, delete-orphan"
    )


class FactModel(Base):
    """SDD Section 5: facts table storing requirement and workaround facts across lifecycle states."""

    __tablename__ = "facts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('proposed', 'validated', 'approved', 'published', 'rejected', 'superseded')",
            name="ck_facts_valid_status",
        ),
        Index("ix_facts_track_status", "track_id", "status"),
        Index(
            "uq_facts_one_published_requirement_per_track_profile",
            "track_id",
            "key",
            "profile_key",
            unique=True,
            postgresql_where=text(
                "status = 'published' AND key = 'hardware_requirement'"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    track_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tracks.id", ondelete="CASCADE"),
        nullable=False,
    )
    key: Mapped[str] = mapped_column(Text, nullable=False)
    profile_key: Mapped[str] = mapped_column(
        Text, nullable=False, default="default", server_default=text("'default'")
    )
    profile_name: Mapped[str] = mapped_column(
        Text, nullable=False, default="Default", server_default=text("'Default'")
    )
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="proposed", server_default=text("'proposed'")
    )
    proposed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    track: Mapped[TrackModel] = relationship(back_populates="facts")
    versions: Mapped[list[FactVersionModel]] = relationship(
        back_populates="fact", cascade="all, delete-orphan"
    )


class FactVersionModel(Base):
    """SDD Section 5: immutable fact_versions history table (rows are never updated)."""

    __tablename__ = "fact_versions"
    __table_args__ = (
        UniqueConstraint("fact_id", "version_no", name="uq_fact_versions_fact_version"),
        CheckConstraint("version_no > 0", name="ck_fact_versions_version_positive"),
        Index("ix_fact_versions_fact_id", "fact_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    fact_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("facts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    change_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    fact: Mapped[FactModel] = relationship(back_populates="versions")


class FeasibilityResultModel(Base):
    """SDD Section 5: feasibility_results table storing authoritative verdicts & fact_version_ids."""

    __tablename__ = "feasibility_results"
    __table_args__ = (
        CheckConstraint(
            "verdict IN ('feasible', 'feasible_with_workaround', 'not_feasible_locally')",
            name="ck_feasibility_results_valid_verdict",
        ),
        Index("ix_feasibility_results_machine_track", "machine_id", "track_id"),
        Index(
            "ix_feasibility_results_machine_track_profile",
            "machine_id",
            "track_id",
            "profile_key",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    machine_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("machines.id", ondelete="CASCADE"),
        nullable=False,
    )
    track_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tracks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    profile_key: Mapped[str] = mapped_column(
        Text, nullable=False, default="default", server_default=text("'default'")
    )
    profile_name: Mapped[str] = mapped_column(
        Text, nullable=False, default="Default", server_default=text("'Default'")
    )
    verdict: Mapped[str] = mapped_column(Text, nullable=False)
    reasons: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    workaround: Mapped[dict | list | None] = mapped_column(JSONB, nullable=True)
    fact_version_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False
    )
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    machine: Mapped[MachineModel] = relationship(back_populates="feasibility_results")
    track: Mapped[TrackModel] = relationship(back_populates="feasibility_results")


class RoadmapStepModel(Base):
    """SDD Section 5: roadmap_steps table."""

    __tablename__ = "roadmap_steps"
    __table_args__ = (
        UniqueConstraint("track_id", "position", name="uq_roadmap_steps_track_position"),
        CheckConstraint("position > 0", name="ck_roadmap_steps_position_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    track_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tracks.id", ondelete="CASCADE"),
        nullable=False,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    track: Mapped[TrackModel] = relationship(back_populates="roadmap_steps")
    resources: Mapped[list[ResourceModel]] = relationship(
        back_populates="step", cascade="all, delete-orphan"
    )


class ResourceModel(Base):
    """SDD Section 5: resources table (embedding vector column deferred until pgvector is installed)."""

    __tablename__ = "resources"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'outdated', 'proposed')",
            name="ck_resources_valid_status",
        ),
        Index("ix_resources_step_id", "step_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    step_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("roadmap_steps.id", ondelete="CASCADE"),
        nullable=False,
    )
    external_id: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    is_free: Mapped[bool] = mapped_column(Boolean, nullable=False)
    default_rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="active", server_default=text("'active'")
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    step: Mapped[RoadmapStepModel] = relationship(back_populates="resources")
    ratings: Mapped[list[ResourceRatingModel]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )


class ResourceRatingModel(Base):
    """SDD Section 5: resource_ratings table (BR-11: one rating per user and resource)."""

    __tablename__ = "resource_ratings"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "resource_id", name="uq_resource_ratings_user_resource"
        ),
        CheckConstraint("score >= 1 AND score <= 5", name="ck_resource_ratings_score_range"),
        Index("ix_resource_ratings_resource_id", "resource_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    resource_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("resources.id", ondelete="CASCADE"),
        nullable=False,
    )
    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[UserModel] = relationship(back_populates="resource_ratings")
    resource: Mapped[ResourceModel] = relationship(back_populates="ratings")
