"""Pydantic schemas for GET /api/tracks/{track_id}/roadmap (SRS FR-07, FR-08, SDD 6.4 & 6.9)."""

from __future__ import annotations

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class RoadmapResourceResponse(BaseModel):
    id: uuid.UUID
    title: str
    url: str
    is_free: bool
    default_rating: float | None
    score: float
    user_rating: int | None = None
    rating_count: int = 0


class ResourceRatingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: int = Field(..., ge=1, le=5)


class ResourceRatingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    resource_id: uuid.UUID
    score: int
    created_at: datetime


class RoadmapStepResponse(BaseModel):
    id: uuid.UUID
    position: int
    title: str
    description: str | None
    resources: list[RoadmapResourceResponse] = Field(default_factory=list)


class TrackRoadmapResponse(BaseModel):
    track_id: uuid.UUID
    track_slug: str
    track_name: str
    verdict: str | None = None
    workaround_steps: list[str] = Field(default_factory=list)
    steps: list[RoadmapStepResponse] = Field(default_factory=list)
    content_available: bool
