"""Feasibility assessment API routes (SRS Table 18 / SDD 6.9)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user_id, get_llm_client
from app.db import get_db_session
from app.domain import MachineValidationError
from app.schemas import AssessmentCreateRequest, AssessmentResponse, ExplanationResponse
from app.services import (
    AssessmentAccessError,
    AssessmentNotFoundError,
    AssessmentService,
    ExplanationService,
    LlmClient,
)

router = APIRouter(prefix="/api", tags=["assessments"])


@router.post(
    "/assessments",
    response_model=AssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_assessment(
    payload: AssessmentCreateRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> AssessmentResponse:
    service = AssessmentService(session)
    try:
        return service.run_assessment(user_id=user_id, machine_id=payload.machine_id)
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AssessmentAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except MachineValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Machine inventory is missing required hardware fields.",
                "field_errors": exc.field_errors,
            },
        ) from exc


@router.get(
    "/assessments/{assessment_id}",
    response_model=AssessmentResponse,
    status_code=status.HTTP_200_OK,
)
def get_assessment(
    assessment_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> AssessmentResponse:
    service = AssessmentService(session)
    try:
        return service.get_assessment(user_id=user_id, assessment_id=assessment_id)
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AssessmentAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post(
    "/assessments/results/{result_id}/explain",
    response_model=ExplanationResponse,
    status_code=status.HTTP_200_OK,
)
def explain_assessment_result(
    result_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
    llm_client: LlmClient = Depends(get_llm_client),
) -> ExplanationResponse:
    service = ExplanationService(session, llm_client)
    try:
        return service.explain_result(user_id=user_id, result_id=result_id)
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AssessmentAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

