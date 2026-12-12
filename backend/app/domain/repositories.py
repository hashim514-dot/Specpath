"""Abstract repository contracts for SpecPath domain services (SDD Section 2 & 4.1)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.models import HardwareRequirement, Track, Workaround


class FactRepository(ABC):
    """Abstraction through which RuleEngine reads tracks and published facts (MAI-01)."""

    @abstractmethod
    def list_active_tracks(self) -> list[Track]:
        """Return all active tracks in deterministic order."""

    @abstractmethod
    def get_published_requirement(self, track_id: str) -> HardwareRequirement | None:
        """Return the active PUBLISHED HardwareRequirement for a track, or None."""

    def list_published_requirements(self, track_id: str) -> list[HardwareRequirement]:
        """Return all active PUBLISHED HardwareRequirement profiles for a track."""
        requirement = self.get_published_requirement(track_id)
        return [requirement] if requirement is not None else []

    @abstractmethod
    def get_published_workarounds(self, track_id: str) -> list[Workaround]:
        """Return all PUBLISHED Workaround facts for a track in deterministic order."""
