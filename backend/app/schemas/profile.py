"""Pydantic schemas for PUT /api/profile (SRS FR-02, UC-02, BR-03)."""

from __future__ import annotations

from datetime import datetime
import math
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LearnerProfileUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interests: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    budget_usd: float | None = Field(default=None, ge=0)
    hours_per_week: float | None = Field(default=None, ge=0)

    @field_validator("budget_usd", "hours_per_week")
    @classmethod
    def _validate_finite(cls, v: float | None) -> float | None:
        if v is not None and not math.isfinite(v):
            raise ValueError("Value must be a finite number.")
        return v

    @field_validator("interests", "skills")
    @classmethod
    def _clean_string_list(cls, items: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in items:
            val = item.strip()
            if val and val not in seen:
                cleaned.append(val)
                seen.add(val)
        return cleaned


class LearnerProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    interests: list[str]
    skills: list[str]
    budget_usd: float | None
    hours_per_week: float | None
    updated_at: datetime

