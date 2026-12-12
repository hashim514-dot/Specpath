"""Admin/Reviewer service for knowledge-base fact validation, approval, and rejection (SRS FR-11, SDD 6.6)."""

from __future__ import annotations

import math
import re
from typing import Any
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import FactModel, FactVersionModel, TrackModel
from app.db.seed import seed_tracks_only
from app.domain import FactStatus
from app.repositories import FactLifecycleError, PostgresFactRepository
from app.repositories.postgres_fact_repository import (
    HARDWARE_REQUIREMENT_KEY,
    WORKAROUND_KEY,
)
from app.schemas.admin import (
    ProposalActionResponse,
    ProposalCreateRequest,
    ProposalResponse,
    TrackSummaryResponse,
)

_ALLOWED_OS_VALUES = {"Windows", "Linux", "macOS"}
_ALLOWED_GAP_KEYS = {"ram", "storage", "cpu_cores", "gpu", "vram", "os"}
_PROFILE_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_HARDWARE_CRITERIA_KEYS = (
    "min_ram_gb",
    "min_storage_gb",
    "min_cores",
    "needs_gpu",
    "min_vram_gb",
    "allowed_os",
)
_STATUS_ORDER = {
    FactStatus.PROPOSED.value: 0,
    FactStatus.VALIDATED.value: 1,
    FactStatus.APPROVED.value: 2,
    FactStatus.PUBLISHED.value: 3,
    FactStatus.REJECTED.value: 4,
    FactStatus.SUPERSEDED.value: 5,
}


class ProposalNotFoundError(LookupError):
    """Raised when a requested fact proposal does not exist."""


class ProposalValidationError(ValueError):
    """Raised when a proposal fails structural, type, range, or source validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors))


def _is_finite_number(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


def validate_fact_proposal(fact: FactModel, track: TrackModel | None) -> list[str]:
    """Validate required fields, types, units, track association, source info, and value constraints."""
    errors: list[str] = []

    if track is None:
        errors.append("Proposal is not associated with a valid technology track.")

    # Source information validation: require either a valid http(s) source_url or proposed_by attribution.
    has_source_url = isinstance(fact.source_url, str) and bool(fact.source_url.strip())
    has_proposer = isinstance(fact.proposed_by, str) and bool(fact.proposed_by.strip())
    if not has_source_url and not has_proposer:
        errors.append("Source information (source_url or proposed_by) is required.")
    elif has_source_url:
        url = fact.source_url.strip().lower()  # type: ignore[union-attr]
        if not (url.startswith("http://") or url.startswith("https://")):
            errors.append("source_url must start with http:// or https://.")

    val = fact.value
    if not isinstance(val, dict):
        errors.append("Proposal value must be a structured JSON object.")
        return errors

    if fact.key == HARDWARE_REQUIREMENT_KEY:
        profile_key = getattr(fact, "profile_key", "default")
        if (
            not isinstance(profile_key, str)
            or not profile_key
            or len(profile_key) > 64
            or not _PROFILE_SLUG_RE.fullmatch(profile_key)
        ):
            errors.append(
                "profile_key must be a 1-64 character slug using lowercase letters, digits, and hyphens."
            )

        profile_name = getattr(fact, "profile_name", "Default")
        if (
            not isinstance(profile_name, str)
            or not profile_name.strip()
            or len(profile_name.strip()) > 100
        ):
            errors.append("profile_name must be a non-empty string up to 100 characters.")

        has_any_criterion = any(val.get(k) is not None for k in _HARDWARE_CRITERIA_KEYS)
        if not has_any_criterion:
            errors.append("At least one hardware requirement criterion must be specified.")

        if val.get("min_ram_gb") is not None:
            ram = val["min_ram_gb"]
            if not _is_finite_number(ram) or ram <= 0 or ram > 1024:
                errors.append("min_ram_gb must be a finite number between 0 (exclusive) and 1024 GB.")

        if val.get("min_storage_gb") is not None:
            storage = val["min_storage_gb"]
            if not _is_finite_number(storage) or storage <= 0 or storage > 10000:
                errors.append(
                    "min_storage_gb must be a finite number between 0 (exclusive) and 10000 GB."
                )

        if val.get("min_cores") is not None:
            cores = val["min_cores"]
            if isinstance(cores, bool) or not isinstance(cores, int) or cores <= 0 or cores > 256:
                errors.append("min_cores must be an integer between 1 and 256.")

        if val.get("needs_gpu") is not None and not isinstance(val["needs_gpu"], bool):
            errors.append("needs_gpu must be a boolean or null.")

        if val.get("min_vram_gb") is not None:
            vram = val["min_vram_gb"]
            if not _is_finite_number(vram) or vram < 0 or vram > 256:
                errors.append("min_vram_gb must be a finite number between 0 and 256 GB.")

        if val.get("allowed_os") is not None:
            os_list = val["allowed_os"]
            if (
                not isinstance(os_list, list)
                or len(os_list) == 0
                or not all(isinstance(item, str) and item in _ALLOWED_OS_VALUES for item in os_list)
            ):
                errors.append(
                    "allowed_os must be a non-empty list of supported OS names (Windows, Linux, macOS)."
                )

    elif fact.key == WORKAROUND_KEY:
        desc = val.get("description")
        if not isinstance(desc, str) or not desc.strip():
            errors.append("Workaround 'description' must be a non-empty string.")

        gaps = val.get("covered_gaps")
        if (
            not isinstance(gaps, list)
            or len(gaps) == 0
            or not all(isinstance(g, str) and g in _ALLOWED_GAP_KEYS for g in gaps)
        ):
            errors.append(
                "Workaround 'covered_gaps' must be a non-empty list of valid requirement keys "
                "(ram, storage, cpu_cores, gpu, vram, os)."
            )

        applies_to = val.get("applies_to_profiles")
        if applies_to is not None:
            if not isinstance(applies_to, list) or not all(
                isinstance(p, str) and 1 <= len(p) <= 64 and _PROFILE_SLUG_RE.fullmatch(p)
                for p in applies_to
            ):
                errors.append(
                    "Workaround 'applies_to_profiles' must be null or a list of valid profile_key slugs."
                )
    else:
        errors.append(
            f"Unsupported fact key '{fact.key}'. Expected 'hardware_requirement' or 'workaround'."
        )

    return errors


class AdminReviewService:
    """Handles listing, validation, transactional approval/publication, and rejection of facts."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._fact_repo = PostgresFactRepository(session)

    def list_tracks(self) -> list[TrackSummaryResponse]:
        """Return tracks from PostgreSQL; initialize from seed_tracks.json only if empty (no facts created)."""
        existing_count = self._session.scalar(select(func.count(TrackModel.id))) or 0
        if existing_count == 0:
            inserted = seed_tracks_only(self._session)
            if inserted > 0:
                self._session.commit()

        rows = self._session.scalars(
            select(TrackModel).order_by(TrackModel.slug.asc())
        ).all()
        return [TrackSummaryResponse.model_validate(row) for row in rows]

    def create_proposal(
        self,
        payload: ProposalCreateRequest,
        *,
        proposer_id: uuid.UUID,
    ) -> ProposalResponse:
        """Store a new knowledge-base fact strictly in PROPOSED status (never auto-approved/published)."""
        track = self._session.get(TrackModel, payload.track_id)
        if track is None:
            raise ProposalNotFoundError(f"Track {payload.track_id} not found.")

        fact = FactModel(
            track_id=track.id,
            key=payload.key,
            profile_key=payload.profile_key,
            profile_name=payload.profile_name,
            value=dict(payload.value),
            source_url=payload.source_url,
            status=FactStatus.PROPOSED.value,
            proposed_by=payload.proposed_by or str(proposer_id),
        )
        self._session.add(fact)
        self._session.commit()
        self._session.refresh(fact)
        return self._to_proposal_response(fact, track, None)

    def list_proposals(self) -> list[ProposalResponse]:
        latest_ver_subq = (
            select(
                FactVersionModel.fact_id,
                func.max(FactVersionModel.version_no).label("version_no"),
            )
            .group_by(FactVersionModel.fact_id)
            .subquery()
        )

        stmt = (
            select(FactModel, TrackModel, latest_ver_subq.c.version_no)
            .join(TrackModel, TrackModel.id == FactModel.track_id)
            .outerjoin(latest_ver_subq, latest_ver_subq.c.fact_id == FactModel.id)
        )
        rows = self._session.execute(stmt).all()
        rows_sorted = sorted(
            rows,
            key=lambda row: (
                _STATUS_ORDER.get(row[0].status, 99),
                -row[0].created_at.timestamp(),
            ),
        )
        return [
            self._to_proposal_response(fact, track, version_no)
            for fact, track, version_no in rows_sorted
        ]

    def approve_and_publish(
        self,
        fact_id: uuid.UUID,
        *,
        reviewer_id: uuid.UUID,
        change_note: str | None = None,
    ) -> ProposalActionResponse:
        fact = self._session.get(FactModel, fact_id)
        if fact is None:
            raise ProposalNotFoundError(f"Proposal {fact_id} not found.")

        track = self._session.get(TrackModel, fact.track_id)
        if fact.status not in (FactStatus.PROPOSED.value, FactStatus.VALIDATED.value):
            raise FactLifecycleError(
                f"Cannot approve proposal in status '{fact.status}'. "
                "Only 'proposed' or 'validated' proposals can be approved."
            )

        validation_errors = validate_fact_proposal(fact, track)
        if validation_errors:
            raise ProposalValidationError(validation_errors)

        if fact.status == FactStatus.PROPOSED.value:
            self._fact_repo.transition_fact_status(fact.id, FactStatus.VALIDATED)

        self._fact_repo.transition_fact_status(fact.id, FactStatus.APPROVED)
        version = self._fact_repo.publish_fact(
            fact.id,
            change_note=change_note,
            approved_by=reviewer_id,
        )
        self._session.commit()
        self._session.refresh(fact)

        assert track is not None
        return ProposalActionResponse(
            proposal=self._to_proposal_response(fact, track, version.version_no),
            fact_version_id=version.id,
            version_no=version.version_no,
        )

    def reject_proposal(
        self,
        fact_id: uuid.UUID,
        *,
        reason: str,
    ) -> ProposalActionResponse:
        fact = self._session.get(FactModel, fact_id)
        if fact is None:
            raise ProposalNotFoundError(f"Proposal {fact_id} not found.")

        track = self._session.get(TrackModel, fact.track_id)
        self._fact_repo.transition_fact_status(
            fact.id,
            FactStatus.REJECTED,
            rejection_reason=reason,
        )
        self._session.commit()
        self._session.refresh(fact)

        assert track is not None
        return ProposalActionResponse(
            proposal=self._to_proposal_response(fact, track, None),
            fact_version_id=None,
            version_no=None,
        )

    @staticmethod
    def _to_proposal_response(
        fact: FactModel,
        track: TrackModel,
        version_no: int | None,
    ) -> ProposalResponse:
        return ProposalResponse(
            id=fact.id,
            track_id=fact.track_id,
            track_slug=track.slug,
            track_name=track.name,
            key=fact.key,
            profile_key=fact.profile_key,
            profile_name=fact.profile_name,
            value=dict(fact.value or {}),
            source_url=fact.source_url,
            status=fact.status,
            proposed_by=fact.proposed_by,
            rejection_reason=fact.rejection_reason,
            version_no=version_no,
            created_at=fact.created_at,
        )
