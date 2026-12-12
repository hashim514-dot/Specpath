"""PostgreSQL implementation of FactRepository with transactional fact lifecycle support."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import FactModel, FactVersionModel, TrackModel
from app.domain.models import FactStatus, HardwareRequirement, Track, Workaround
from app.domain.repositories import FactRepository

HARDWARE_REQUIREMENT_KEY = "hardware_requirement"
WORKAROUND_KEY = "workaround"

_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    FactStatus.PROPOSED.value: {FactStatus.VALIDATED.value, FactStatus.REJECTED.value},
    FactStatus.VALIDATED.value: {FactStatus.APPROVED.value, FactStatus.REJECTED.value},
}


class FactLifecycleError(ValueError):
    """Raised when an invalid knowledge fact lifecycle transition is attempted."""


def _parse_uuid(raw: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(raw)
    except (ValueError, TypeError):
        return None


class PostgresFactRepository(FactRepository):
    """PostgreSQL-backed FactRepository (SDD Sections 4.1, 4.4, 5, 6.6).

    - Uses tracks.id (UUID string) consistently for Track.id and fact track_id references.
    - Returns ONLY FactStatus.PUBLISHED facts that have an immutable fact_versions record.
    - Leaves RuleEngine completely decoupled from SQLAlchemy and PostgreSQL.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_active_tracks(self) -> list[Track]:
        stmt = (
            select(TrackModel)
            .where(TrackModel.active.is_(True))
            .order_by(TrackModel.slug.asc())
        )
        rows = self._session.scalars(stmt).all()
        return [self._to_domain_track(row) for row in rows]

    def get_track_by_slug(self, slug: str) -> Track | None:
        stmt = select(TrackModel).where(TrackModel.slug == slug)
        row = self._session.scalar(stmt)
        return self._to_domain_track(row) if row is not None else None

    def list_published_requirements(self, track_id: str) -> list[HardwareRequirement]:
        """Return all PUBLISHED HardwareRequirement profiles for a track in deterministic order."""
        track_uuid = _parse_uuid(track_id)
        if track_uuid is None:
            return []

        latest_version_subq = (
            select(
                FactVersionModel.fact_id,
                func.max(FactVersionModel.version_no).label("max_version_no"),
            )
            .group_by(FactVersionModel.fact_id)
            .subquery()
        )

        stmt = (
            select(FactModel, FactVersionModel)
            .join(latest_version_subq, latest_version_subq.c.fact_id == FactModel.id)
            .join(
                FactVersionModel,
                (FactVersionModel.fact_id == FactModel.id)
                & (FactVersionModel.version_no == latest_version_subq.c.max_version_no),
            )
            .where(
                FactModel.track_id == track_uuid,
                FactModel.key == HARDWARE_REQUIREMENT_KEY,
                FactModel.status == FactStatus.PUBLISHED.value,
            )
            .order_by(FactModel.profile_key.asc(), FactVersionModel.version_no.desc())
        )
        rows = self._session.execute(stmt).all()
        return [self._to_domain_requirement(fact, version) for fact, version in rows]

    def get_published_requirement(self, track_id: str) -> HardwareRequirement | None:
        """Backward-compatible wrapper returning the default (or first) published requirement."""
        reqs = self.list_published_requirements(track_id)
        if not reqs:
            return None
        for req in reqs:
            if req.profile_key == "default":
                return req
        return reqs[0]

    @staticmethod
    def _to_domain_requirement(
        fact: FactModel,
        version: FactVersionModel,
    ) -> HardwareRequirement:
        val = fact.value or {}
        raw_needs_gpu = val.get("needs_gpu")
        needs_gpu: bool | None = bool(raw_needs_gpu) if raw_needs_gpu is not None else None
        return HardwareRequirement(
            fact_id=str(fact.id),
            fact_version_id=str(version.id),
            version_no=version.version_no,
            track_id=str(fact.track_id),
            status=FactStatus(fact.status),
            min_ram_gb=float(val["min_ram_gb"]) if val.get("min_ram_gb") is not None else None,
            min_storage_gb=(
                float(val["min_storage_gb"]) if val.get("min_storage_gb") is not None else None
            ),
            min_cores=int(val["min_cores"]) if val.get("min_cores") is not None else None,
            needs_gpu=needs_gpu,
            min_vram_gb=(
                float(val["min_vram_gb"]) if val.get("min_vram_gb") is not None else None
            ),
            allowed_os=tuple(val.get("allowed_os") or ()),
            source_url=fact.source_url,
            profile_key=fact.profile_key,
            profile_name=fact.profile_name,
        )

    def get_published_workarounds(self, track_id: str) -> list[Workaround]:
        track_uuid = _parse_uuid(track_id)
        if track_uuid is None:
            return []

        latest_version_subq = (
            select(
                FactVersionModel.fact_id,
                func.max(FactVersionModel.version_no).label("max_version_no"),
            )
            .group_by(FactVersionModel.fact_id)
            .subquery()
        )

        stmt = (
            select(FactModel, FactVersionModel)
            .join(latest_version_subq, latest_version_subq.c.fact_id == FactModel.id)
            .join(
                FactVersionModel,
                (FactVersionModel.fact_id == FactModel.id)
                & (FactVersionModel.version_no == latest_version_subq.c.max_version_no),
            )
            .where(
                FactModel.track_id == track_uuid,
                FactModel.key == WORKAROUND_KEY,
                FactModel.status == FactStatus.PUBLISHED.value,
            )
            .order_by(FactVersionModel.id.asc())
        )
        rows = self._session.execute(stmt).all()
        results: list[Workaround] = []
        for fact, version in rows:
            val = fact.value or {}
            description = str(val.get("description", "")).strip()
            covered_gaps = tuple(val.get("covered_gaps", ()))
            raw_profiles = val.get("applies_to_profiles")
            applies_to_profiles = (
                tuple(str(p) for p in raw_profiles)
                if isinstance(raw_profiles, list) and len(raw_profiles) > 0
                else None
            )
            results.append(
                Workaround(
                    fact_id=str(fact.id),
                    fact_version_id=str(version.id),
                    version_no=version.version_no,
                    track_id=str(fact.track_id),
                    status=FactStatus(fact.status),
                    description=description,
                    covered_gaps=covered_gaps,
                    source_url=fact.source_url,
                    applies_to_profiles=applies_to_profiles,
                )
            )
        return results

    def transition_fact_status(
        self,
        fact_id: uuid.UUID,
        target_status: FactStatus,
        *,
        rejection_reason: str | None = None,
    ) -> FactModel:
        """Advance a fact through Proposed -> Validated -> Approved (or Rejected)."""
        fact = self._session.get(FactModel, fact_id)
        if fact is None:
            raise FactLifecycleError(f"Fact {fact_id} not found.")

        allowed = _ALLOWED_TRANSITIONS.get(fact.status, set())
        if target_status.value not in allowed:
            raise FactLifecycleError(
                f"Cannot transition fact {fact_id} from '{fact.status}' to '{target_status.value}'."
            )

        if target_status is FactStatus.REJECTED:
            if not rejection_reason or not rejection_reason.strip():
                raise FactLifecycleError("A rejection reason is required when rejecting a fact.")
            fact.rejection_reason = rejection_reason.strip()

        fact.status = target_status.value
        self._session.flush()
        return fact

    def publish_fact(
        self,
        fact_id: uuid.UUID,
        *,
        change_note: str | None = None,
        approved_by: uuid.UUID | None = None,
    ) -> FactVersionModel:
        """Transactionally publish an APPROVED fact, create an immutable version, and supersede prior versions."""
        with self._session.begin_nested():
            fact = self._session.get(FactModel, fact_id)
            if fact is None:
                raise FactLifecycleError(f"Fact {fact_id} not found.")
            if fact.status != FactStatus.APPROVED.value:
                raise FactLifecycleError(
                    f"Only 'approved' facts can be published (current status: '{fact.status}')."
                )

            # Determine next version number across historical versions of this track + key
            # (scoped by profile_key for hardware_requirement facts).
            max_ver_stmt = (
                select(func.coalesce(func.max(FactVersionModel.version_no), 0))
                .join(FactModel, FactModel.id == FactVersionModel.fact_id)
                .where(
                    FactModel.track_id == fact.track_id,
                    FactModel.key == fact.key,
                )
            )
            if fact.key == HARDWARE_REQUIREMENT_KEY:
                max_ver_stmt = max_ver_stmt.where(FactModel.profile_key == fact.profile_key)
            next_version = int(self._session.scalar(max_ver_stmt) or 0) + 1

            # Supersede only previously published hardware_requirement for the SAME track and profile_key.
            if fact.key == HARDWARE_REQUIREMENT_KEY:
                prior_stmt = select(FactModel).where(
                    FactModel.track_id == fact.track_id,
                    FactModel.key == HARDWARE_REQUIREMENT_KEY,
                    FactModel.profile_key == fact.profile_key,
                    FactModel.status == FactStatus.PUBLISHED.value,
                    FactModel.id != fact.id,
                )
                for prior in self._session.scalars(prior_stmt).all():
                    prior.status = FactStatus.SUPERSEDED.value
                self._session.flush()

            fact.status = FactStatus.PUBLISHED.value
            version = FactVersionModel(
                fact_id=fact.id,
                version_no=next_version,
                approved_by=approved_by,
                change_note=change_note,
            )
            self._session.add(version)
            self._session.flush()
            return version

    def get_fact_version(self, fact_version_id: uuid.UUID) -> FactVersionModel | None:
        """Look up any historical or current immutable fact version by UUID."""
        return self._session.get(FactVersionModel, fact_version_id)

    @staticmethod
    def _to_domain_track(row: TrackModel) -> Track:
        return Track(
            id=str(row.id),
            name=row.name,
            interest=row.interest,
            active=row.active,
            alternatives=tuple(row.alternatives or ()),
        )
