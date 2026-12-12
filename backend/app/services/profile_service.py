"""Service for creating or updating the learner's profile (FR-02, SDD 6.1)."""

from __future__ import annotations

from decimal import Decimal
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import LearnerProfileModel
from app.schemas.profile import LearnerProfileUpsertRequest


class ProfileService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert_profile(
        self,
        user_id: uuid.UUID,
        payload: LearnerProfileUpsertRequest,
    ) -> LearnerProfileModel:
        profile = self._session.scalar(
            select(LearnerProfileModel).where(LearnerProfileModel.user_id == user_id)
        )
        budget = Decimal(str(payload.budget_usd)) if payload.budget_usd is not None else None
        hours = (
            Decimal(str(payload.hours_per_week)) if payload.hours_per_week is not None else None
        )

        if profile is None:
            profile = LearnerProfileModel(
                user_id=user_id,
                interests=list(payload.interests),
                skills=list(payload.skills),
                budget_usd=budget,
                hours_per_week=hours,
            )
            self._session.add(profile)
        else:
            profile.interests = list(payload.interests)
            profile.skills = list(payload.skills)
            profile.budget_usd = budget
            profile.hours_per_week = hours

        self._session.commit()
        self._session.refresh(profile)
        return profile

