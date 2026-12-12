"""Service for building ordered learning roadmaps and ranking resources (SRS FR-07, FR-08, SDD 6.4 & 6.5)."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    FeasibilityResultModel,
    LearnerProfileModel,
    MachineModel,
    ResourceModel,
    ResourceRatingModel,
    RoadmapStepModel,
    TrackModel,
)
from app.schemas.roadmap import (
    RoadmapResourceResponse,
    RoadmapStepResponse,
    TrackRoadmapResponse,
)
from app.services.assessment_service import from_db_verdict


class RoadmapTrackNotFoundError(LookupError):
    """Raised when the requested track or assessment record does not exist."""


class RoadmapAccessError(PermissionError):
    """Raised when a learner requests roadmap context for another user's assessment/machine."""


def _parse_uuid(raw: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(raw.strip())
    except (ValueError, TypeError):
        return None


class RoadmapService:
    """Builds ordered roadmaps with active resources and RatedDefaultStrategy ordering."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_roadmap(
        self,
        user_id: uuid.UUID,
        track_id_or_slug: str,
        *,
        machine_id: uuid.UUID | None = None,
        result_id: uuid.UUID | None = None,
    ) -> TrackRoadmapResponse:
        track = self._resolve_track(track_id_or_slug)
        if track is None:
            raise RoadmapTrackNotFoundError(f"Track '{track_id_or_slug}' not found.")

        verdict_str, workaround_steps = self._load_assessment_context(
            user_id=user_id,
            track_id=track.id,
            machine_id=machine_id,
            result_id=result_id,
        )

        profile = self._session.scalar(
            select(LearnerProfileModel).where(LearnerProfileModel.user_id == user_id)
        )
        zero_budget = (
            profile is not None
            and profile.budget_usd is not None
            and float(profile.budget_usd) == 0.0
        )

        step_rows = self._session.scalars(
            select(RoadmapStepModel)
            .where(RoadmapStepModel.track_id == track.id)
            .order_by(RoadmapStepModel.position.asc())
        ).all()

        if not step_rows:
            return TrackRoadmapResponse(
                track_id=track.id,
                track_slug=track.slug,
                track_name=track.name,
                verdict=verdict_str,
                workaround_steps=workaround_steps,
                steps=[],
                content_available=False,
            )

        step_ids = [s.id for s in step_rows]
        active_resources = self._session.scalars(
            select(ResourceModel)
            .where(
                ResourceModel.step_id.in_(step_ids),
                ResourceModel.status == "active",
            )
            .order_by(ResourceModel.title.asc())
        ).all()

        rating_stats = self._load_rating_stats(
            [r.id for r in active_resources], user_id=user_id
        )

        resources_by_step: dict[uuid.UUID, list[RoadmapResourceResponse]] = {
            sid: [] for sid in step_ids
        }
        for res in active_resources:
            default_val = float(res.default_rating) if res.default_rating is not None else None
            avg_learner, count, user_rating = rating_stats.get(res.id, (None, 0, None))
            if avg_learner is not None and default_val is not None:
                score = round((default_val + avg_learner) / 2.0, 2)
            elif avg_learner is not None:
                score = round(avg_learner, 2)
            elif default_val is not None:
                score = round(default_val, 2)
            else:
                score = 0.0

            resources_by_step[res.step_id].append(
                RoadmapResourceResponse(
                    id=res.id,
                    title=res.title,
                    url=res.url,
                    is_free=res.is_free,
                    default_rating=default_val,
                    score=score,
                    user_rating=user_rating,
                    rating_count=count,
                )
            )

        steps_out: list[RoadmapStepResponse] = []
        for step in step_rows:
            step_resources = resources_by_step.get(step.id, [])
            if zero_budget:
                step_resources.sort(
                    key=lambda r: (not r.is_free, -r.score, r.title.lower())
                )
            else:
                step_resources.sort(
                    key=lambda r: (-r.score, not r.is_free, r.title.lower())
                )

            steps_out.append(
                RoadmapStepResponse(
                    id=step.id,
                    position=step.position,
                    title=step.title,
                    description=step.description,
                    resources=step_resources,
                )
            )

        return TrackRoadmapResponse(
            track_id=track.id,
            track_slug=track.slug,
            track_name=track.name,
            verdict=verdict_str,
            workaround_steps=workaround_steps,
            steps=steps_out,
            content_available=True,
        )

    def _resolve_track(self, track_id_or_slug: str) -> TrackModel | None:
        track_uuid = _parse_uuid(track_id_or_slug)
        if track_uuid is not None:
            return self._session.get(TrackModel, track_uuid)
        return self._session.scalar(
            select(TrackModel).where(TrackModel.slug == track_id_or_slug.strip())
        )

    def _load_assessment_context(
        self,
        *,
        user_id: uuid.UUID,
        track_id: uuid.UUID,
        machine_id: uuid.UUID | None,
        result_id: uuid.UUID | None,
    ) -> tuple[str | None, list[str]]:
        res_row: FeasibilityResultModel | None = None

        if result_id is not None:
            row = self._session.execute(
                select(FeasibilityResultModel, MachineModel)
                .join(MachineModel, MachineModel.id == FeasibilityResultModel.machine_id)
                .where(FeasibilityResultModel.id == result_id)
            ).first()
            if row is None:
                raise RoadmapTrackNotFoundError(f"Assessment result {result_id} not found.")
            candidate_res, owner_machine = row
            if owner_machine.user_id != user_id:
                raise RoadmapAccessError("You do not have permission to view this assessment.")
            if candidate_res.track_id == track_id:
                res_row = candidate_res
        elif machine_id is not None:
            machine = self._session.get(MachineModel, machine_id)
            if machine is None:
                raise RoadmapTrackNotFoundError(f"Machine {machine_id} not found.")
            if machine.user_id != user_id:
                raise RoadmapAccessError("You do not have permission to view this machine.")
            res_row = self._session.scalar(
                select(FeasibilityResultModel)
                .where(
                    FeasibilityResultModel.machine_id == machine.id,
                    FeasibilityResultModel.track_id == track_id,
                )
                .order_by(
                    FeasibilityResultModel.created_at.desc(),
                    FeasibilityResultModel.id.desc(),
                )
                .limit(1)
            )

        if res_row is None:
            return None, []

        verdict_str = from_db_verdict(res_row.verdict).value
        workaround_steps: list[str] = []
        if res_row.verdict == "feasible_with_workaround" and isinstance(res_row.workaround, dict):
            raw_wa = res_row.workaround.get("workarounds", [])
            if isinstance(raw_wa, list):
                workaround_steps = [str(w).strip() for w in raw_wa if str(w).strip()]

        return verdict_str, workaround_steps

    def submit_rating(
        self,
        *,
        user_id: uuid.UUID,
        resource_id: uuid.UUID,
        score: int,
    ) -> ResourceRatingModel:
        """Insert or update the single rating row for (user_id, resource_id) (BR-11)."""
        resource = self._session.get(ResourceModel, resource_id)
        if resource is None or resource.status != "active":
            raise RoadmapTrackNotFoundError(f"Active resource '{resource_id}' not found.")

        existing = self._session.scalar(
            select(ResourceRatingModel).where(
                ResourceRatingModel.user_id == user_id,
                ResourceRatingModel.resource_id == resource_id,
            )
        )
        if existing is None:
            rating = ResourceRatingModel(
                user_id=user_id,
                resource_id=resource_id,
                score=score,
            )
            self._session.add(rating)
        else:
            existing.score = score
            rating = existing

        self._session.commit()
        self._session.refresh(rating)
        return rating

    def _load_rating_stats(
        self,
        resource_ids: list[uuid.UUID],
        *,
        user_id: uuid.UUID,
    ) -> dict[uuid.UUID, tuple[float | None, int, int | None]]:
        if not resource_ids:
            return {}
        agg_rows = self._session.execute(
            select(
                ResourceRatingModel.resource_id,
                func.avg(ResourceRatingModel.score),
                func.count(ResourceRatingModel.id),
            )
            .where(ResourceRatingModel.resource_id.in_(resource_ids))
            .group_by(ResourceRatingModel.resource_id)
        ).all()

        user_rows = self._session.execute(
            select(
                ResourceRatingModel.resource_id,
                ResourceRatingModel.score,
            ).where(
                ResourceRatingModel.user_id == user_id,
                ResourceRatingModel.resource_id.in_(resource_ids),
            )
        ).all()
        user_map = {rid: int(score) for rid, score in user_rows}

        stats: dict[uuid.UUID, tuple[float | None, int, int | None]] = {}
        for rid, avg_score, cnt in agg_rows:
            stats[rid] = (
                float(avg_score) if avg_score is not None else None,
                int(cnt),
                user_map.get(rid),
            )
        for rid, u_score in user_map.items():
            if rid not in stats:
                stats[rid] = (float(u_score), 1, u_score)
        return stats
