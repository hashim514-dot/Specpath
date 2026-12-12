"""Pydantic schemas for POST /api/assessments and GET /api/assessments/{id} (SRS FR-03..05, FR-13)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field


class AssessmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machine_id: uuid.UUID


class TrackAssessmentResultResponse(BaseModel):
    id: uuid.UUID
    machine_id: uuid.UUID
    track_id: uuid.UUID
    track_slug: str
    track_name: str
    profile_key: str = "default"
    profile_name: str = "Default"
    verdict: str
    reasons: list[str]
    unmet_requirements: list[str] = Field(default_factory=list)
    workarounds: list[str]
    alternatives: list[str]
    fact_version_ids: list[uuid.UUID]
    explanation: str | None
    created_at: datetime


class UnsupportedTrackResponse(BaseModel):
    track_id: uuid.UUID
    track_name: str
    reason: str


class IncompleteTrackResponse(BaseModel):
    track_id: uuid.UUID
    track_name: str
    profile_key: str = "default"
    profile_name: str = "Default"
    missing_fields: list[str]
    reason: str


class NoDeviceTrackResponse(BaseModel):
    track_id: uuid.UUID
    track_slug: str
    track_name: str
    published_workarounds: list[str] = Field(default_factory=list)


class AssessmentResponse(BaseModel):
    assessment_id: uuid.UUID
    machine_id: uuid.UUID
    has_device: bool = True
    results: list[TrackAssessmentResultResponse]
    unsupported_tracks: list[UnsupportedTrackResponse]
    incomplete_tracks: list[IncompleteTrackResponse] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    available_tracks: list[NoDeviceTrackResponse] = Field(default_factory=list)
    message: str | None = None


class ExplanationResponse(BaseModel):
    result_id: uuid.UUID
    explanation: str
    source: Literal["gemini", "template"]
    verdict: str
    profile_key: str = "default"
    profile_name: str = "Default"

