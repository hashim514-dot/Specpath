"""Pydantic schemas for POST /api/machines (SRS FR-01, UC-01, SDD 6.1)."""

from __future__ import annotations

from datetime import datetime
import math
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain import normalize_os


class MachineCreateRequest(BaseModel):
    """Machine hardware inventory payload. Unknown attributes remain None."""

    model_config = ConfigDict(extra="forbid")

    cpu_model: str | None = None
    gpu_model: str | None = None
    os: str | None = None
    storage_type: str | None = None
    ram_gb: float | None = Field(default=None, gt=0)
    gpu_vram_gb: float | None = Field(default=None, ge=0)
    storage_gb: float | None = Field(default=None, gt=0)
    cpu_cores: int | None = Field(default=None, gt=0)
    has_gpu: bool | None = None
    has_device: bool = True
    user_edited: bool = False
    detected_raw: dict[str, Any] | None = None

    @field_validator("ram_gb", "gpu_vram_gb", "storage_gb")
    @classmethod
    def _validate_finite(cls, v: float | None) -> float | None:
        if v is not None and not math.isfinite(v):
            raise ValueError("Value must be a finite number.")
        return v

    @field_validator("cpu_model", "gpu_model", "storage_type")
    @classmethod
    def _normalize_optional_str(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("os")
    @classmethod
    def _normalize_os_field(cls, v: str | None) -> str | None:
        return normalize_os(v)

    @model_validator(mode="after")
    def _clear_specs_when_no_device(self) -> MachineCreateRequest:
        if not self.has_device:
            self.cpu_model = None
            self.gpu_model = None
            self.os = None
            self.storage_type = None
            self.ram_gb = None
            self.gpu_vram_gb = None
            self.storage_gb = None
            self.cpu_cores = None
            self.has_gpu = None
            self.detected_raw = None
            self.user_edited = False
        return self


class MachineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    cpu_model: str | None
    gpu_model: str | None
    os: str | None
    storage_type: str | None
    ram_gb: float | None
    gpu_vram_gb: float | None
    storage_gb: float | None
    cpu_cores: int | None
    has_gpu: bool | None
    has_device: bool
    user_edited: bool
    detected_raw: dict[str, Any] | None
    created_at: datetime

