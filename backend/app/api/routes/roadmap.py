"""Roadmap API routes (SRS FR-07, FR-08, Table 18 / SDD 6.9)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user_id
from app.db import get_db_session
from app.schemas import ResourceRatingRequest, ResourceRatingResponse, TrackRoadmapResponse
from app.services import RoadmapAccessError, RoadmapService, RoadmapTrackNotFoundError

router = APIRouter(prefix="/api/tracks", tags=["roadmap"])
resources_router = APIRouter(prefix="/api/resources", tags=["resources"])


@router.get(
    "/{track_id}/roadmap",
    response_model=TrackRoadmapResponse,
    status_code=status.HTTP_200_OK,
)
def get_track_roadmap(
    track_id: str,
    machine_id: uuid.UUID | None = Query(default=None),
    result_id: uuid.UUID | None = Query(default=None),
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> TrackRoadmapResponse:
    service = RoadmapService(session)
    try:
        return service.get_roadmap(
            user_id=user_id,
            track_id_or_slug=track_id,
            machine_id=machine_id,
            result_id=result_id,
        )
    except RoadmapTrackNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoadmapAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@resources_router.post(
    "/{resource_id}/ratings",
    response_model=ResourceRatingResponse,
    status_code=status.HTTP_200_OK,
)
def submit_resource_rating(
    resource_id: uuid.UUID,
    payload: ResourceRatingRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> ResourceRatingResponse:
    service = RoadmapService(session)
    try:
        rating = service.submit_rating(
            user_id=user_id,
            resource_id=resource_id,
            score=payload.score,
        )
        return ResourceRatingResponse.model_validate(rating)
    except RoadmapTrackNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
