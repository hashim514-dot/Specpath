"""Learner profile API routes (SRS Table 18 / SDD 6.9)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user_id
from app.db import get_db_session
from app.schemas import LearnerProfileResponse, LearnerProfileUpsertRequest
from app.services import ProfileService

router = APIRouter(prefix="/api", tags=["profile"])


@router.put(
    "/profile",
    response_model=LearnerProfileResponse,
    status_code=status.HTTP_200_OK,
)
def upsert_profile(
    payload: LearnerProfileUpsertRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> LearnerProfileResponse:
    service = ProfileService(session)
    profile = service.upsert_profile(user_id=user_id, payload=payload)
    return LearnerProfileResponse.model_validate(profile)

