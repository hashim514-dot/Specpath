"""Service for capturing and storing learner machine inventories (FR-01, SDD 6.1)."""

from __future__ import annotations

from decimal import Decimal
import uuid

from sqlalchemy.orm import Session

from app.db.models import MachineModel
from app.schemas.machine import MachineCreateRequest


class MachineService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_machine(
        self,
        user_id: uuid.UUID,
        payload: MachineCreateRequest,
    ) -> MachineModel:
        machine = MachineModel(
            user_id=user_id,
            cpu_model=payload.cpu_model,
            gpu_model=payload.gpu_model,
            os=payload.os,
            storage_type=payload.storage_type,
            ram_gb=Decimal(str(payload.ram_gb)) if payload.ram_gb is not None else None,
            gpu_vram_gb=(
                Decimal(str(payload.gpu_vram_gb)) if payload.gpu_vram_gb is not None else None
            ),
            storage_gb=(
                Decimal(str(payload.storage_gb)) if payload.storage_gb is not None else None
            ),
            cpu_cores=payload.cpu_cores,
            has_gpu=payload.has_gpu,
            has_device=payload.has_device,
            user_edited=payload.user_edited,
            detected_raw=payload.detected_raw,
        )
        self._session.add(machine)
        self._session.commit()
        self._session.refresh(machine)
        return machine

