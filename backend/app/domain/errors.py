"""Domain-level exceptions for SpecPath feasibility evaluation."""

from __future__ import annotations


class SpecPathDomainError(Exception):
    """Base exception for all SpecPath domain errors."""


class MachineValidationError(SpecPathDomainError):
    """Raised when required machine attributes are missing or invalid."""

    def __init__(self, field_errors: dict[str, str]) -> None:
        self.field_errors: dict[str, str] = dict(field_errors)
        summary = "; ".join(f"{k}: {v}" for k, v in self.field_errors.items())
        super().__init__(f"Invalid machine inventory: {summary}")


class MissingPublishedFactsError(SpecPathDomainError):
    """Raised when a track has no approved, published requirement facts."""

    def __init__(self, track_id: str, track_name: str | None = None) -> None:
        self.track_id = track_id
        self.track_name = track_name
        label = f"{track_name} ({track_id})" if track_name else track_id
        super().__init__(
            f"Assessment unsupported for track {label}: no published requirement facts available."
        )
