"""Admin/Reviewer proposal queue routes (SRS Table 18 / SDD 6.9).

IMPORTANT:
Uses get_current_user_id (X-User-Id) as a TEMPORARY local development identity only.
This does NOT provide real reviewer role-based authorization (SRS SEC-02 remains pending
the final authentication and role-management decision).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user_id
from app.db import get_db_session
from app.repositories import FactLifecycleError
from app.schemas import (
    ProposalActionResponse,
    ProposalApproveRequest,
    ProposalCreateRequest,
    ProposalRejectRequest,
    ProposalResponse,
    TrackSummaryResponse,
)
from app.services import AdminReviewService, ProposalNotFoundError, ProposalValidationError

router = APIRouter(prefix="/api/admin", tags=["admin-review"])


@router.get(
    "/tracks",
    response_model=list[TrackSummaryResponse],
    status_code=status.HTTP_200_OK,
)
def list_tracks(
    _user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> list[TrackSummaryResponse]:
    service = AdminReviewService(session)
    return service.list_tracks()


@router.post(
    "/proposals",
    response_model=ProposalResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_proposal(
    payload: ProposalCreateRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> ProposalResponse:
    service = AdminReviewService(session)
    try:
        return service.create_proposal(payload, proposer_id=user_id)
    except ProposalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/proposals",
    response_model=list[ProposalResponse],
    status_code=status.HTTP_200_OK,
)
def list_proposals(
    _user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> list[ProposalResponse]:
    service = AdminReviewService(session)
    return service.list_proposals()


@router.post(
    "/proposals/{proposal_id}/approve",
    response_model=ProposalActionResponse,
    status_code=status.HTTP_200_OK,
)
def approve_proposal(
    proposal_id: uuid.UUID,
    payload: ProposalApproveRequest | None = Body(default=None),
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> ProposalActionResponse:
    service = AdminReviewService(session)
    try:
        return service.approve_and_publish(
            proposal_id,
            reviewer_id=user_id,
            change_note=payload.change_note if payload else None,
        )
    except ProposalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProposalValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Proposal failed validation and cannot be published.",
                "errors": exc.errors,
            },
        ) from exc
    except FactLifecycleError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post(
    "/proposals/{proposal_id}/reject",
    response_model=ProposalActionResponse,
    status_code=status.HTTP_200_OK,
)
def reject_proposal(
    proposal_id: uuid.UUID,
    payload: ProposalRejectRequest,
    _user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> ProposalActionResponse:
    service = AdminReviewService(session)
    try:
        return service.reject_proposal(proposal_id, reason=payload.reason)
    except ProposalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except FactLifecycleError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
