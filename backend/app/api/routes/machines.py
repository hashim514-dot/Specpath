"""Machine inventory API routes (SRS Table 18 / SDD 6.9)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user_id
from app.db import get_db_session
from app.schemas import MachineCreateRequest, MachineResponse
from app.services import MachineService

router = APIRouter(prefix="/api", tags=["machines"])


@router.post(
    "/machines",
    response_model=MachineResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_machine(
    payload: MachineCreateRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: Session = Depends(get_db_session),
) -> MachineResponse:
    service = MachineService(session)
    machine = service.create_machine(user_id=user_id, payload=payload)
    return MachineResponse.model_validate(machine)

