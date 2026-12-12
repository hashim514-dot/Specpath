"""Pydantic schemas for Admin/Reviewer proposal queue (SRS FR-11, USE-06, SDD 6.6 & 6.9)."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

_PROFILE_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def normalize_profile_slug(raw: str) -> str:
    """Normalize and validate a profile_key slug (1-64 lowercase alphanumeric/hyphen chars)."""
    collapsed = re.sub(r"[\s_]+", "-", raw.strip().lower())
    collapsed = re.sub(r"-+", "-", collapsed).strip("-")
    if not collapsed or len(collapsed) > 64 or not _PROFILE_SLUG_RE.fullmatch(collapsed):
        raise ValueError(
            "profile_key must be a 1-64 character slug using lowercase letters, digits, and hyphens."
        )
    return collapsed


class TrackSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    interest: str
    active: bool


class ProposalCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track_id: uuid.UUID
    key: Literal["hardware_requirement", "workaround"]
    profile_key: str = "default"
    profile_name: str = "Default"
    value: dict[str, Any]
    source_url: str
    proposed_by: str | None = None

    @field_validator("profile_key")
    @classmethod
    def _validate_profile_key(cls, v: str) -> str:
        return normalize_profile_slug(v)

    @field_validator("profile_name")
    @classmethod
    def _validate_profile_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned or len(cleaned) > 100:
            raise ValueError("profile_name must be a non-empty string up to 100 characters.")
        return cleaned

    @model_validator(mode="after")
    def _normalize_workaround_profiles(self) -> ProposalCreateRequest:
        if self.key == "workaround" and isinstance(self.value, dict):
            if "applies_to_profiles" in self.value:
                raw_profiles = self.value["applies_to_profiles"]
                if raw_profiles is None:
                    pass
                elif not isinstance(raw_profiles, list):
                    raise ValueError("applies_to_profiles must be a list of profile keys.")
                else:
                    normalized = [
                        normalize_profile_slug(str(item))
                        for item in raw_profiles
                        if str(item).strip()
                    ]
                    self.value = {
                        **self.value,
                        "applies_to_profiles": normalized or None,
                    }
        return self

    @field_validator("source_url")
    @classmethod
    def _validate_source_url(cls, v: str) -> str:
        cleaned = v.strip()
        lower = cleaned.lower()
        if not (lower.startswith("http://") or lower.startswith("https://")):
            raise ValueError("source_url must start with http:// or https://.")
        return cleaned

    @field_validator("proposed_by")
    @classmethod
    def _clean_proposed_by(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class ProposalResponse(BaseModel):
    id: uuid.UUID
    track_id: uuid.UUID
    track_slug: str
    track_name: str
    key: str
    profile_key: str = "default"
    profile_name: str = "Default"
    value: dict[str, Any]
    source_url: str | None
    status: str
    proposed_by: str | None
    rejection_reason: str | None
    version_no: int | None
    created_at: datetime


class ProposalApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_note: str | None = None

    @field_validator("change_note")
    @classmethod
    def _clean_note(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class ProposalRejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str

    @field_validator("reason")
    @classmethod
    def _require_non_empty_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("A rejection reason is required.")
        return cleaned


class ProposalActionResponse(BaseModel):
    proposal: ProposalResponse
    fact_version_id: uuid.UUID | None = None
    version_no: int | None = None
