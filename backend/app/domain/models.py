"""Immutable domain models for SpecPath feasibility evaluation (SDD Sections 4.1, 5.2, 6.2)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math


class Verdict(str, Enum):
    """Exact feasibility verdicts defined in SRS FR-04 and SDD Section 6.8."""

    FEASIBLE = "Feasible"
    FEASIBLE_WITH_WORKAROUND = "Feasible with workaround"
    NOT_FEASIBLE_LOCALLY = "Not feasible locally"


class FactStatus(str, Enum):
    """Knowledge fact lifecycle states defined in SDD Section 4.4."""

    PROPOSED = "proposed"
    VALIDATED = "validated"
    APPROVED = "approved"
    PUBLISHED = "published"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


_LINUX_DISTROS = (
    "linux",
    "ubuntu",
    "debian",
    "fedora",
    "arch",
    "arch linux",
    "linux mint",
    "mint",
    "pop!_os",
    "pop os",
    "manjaro",
    "centos",
    "rhel",
    "red hat",
    "opensuse",
    "suse",
    "kali",
    "alpine",
    "zorin",
    "elementary os",
    "mx linux",
    "endeavouros",
    "nixos",
    "gentoo",
)


def normalize_os(raw_os: str | None) -> str | None:
    """Normalize common OS names to canonical values ('Windows', 'Linux', 'macOS') or None if unknown."""
    if raw_os is None:
        return None
    cleaned = " ".join(raw_os.strip().split()).lower()
    if not cleaned:
        return None

    if (
        cleaned == "windows"
        or cleaned.startswith("windows ")
        or cleaned.startswith("microsoft windows")
        or cleaned in {"win", "win10", "win11", "win 10", "win 11", "win32", "win64"}
    ):
        return "Windows"

    if (
        cleaned == "macos"
        or cleaned.startswith("macos ")
        or cleaned == "mac os"
        or cleaned.startswith("mac os ")
        or cleaned == "os x"
        or cleaned.startswith("os x ")
        or cleaned == "osx"
        or cleaned.startswith("osx ")
        or cleaned == "darwin"
    ):
        return "macOS"

    for distro in _LINUX_DISTROS:
        if (
            cleaned == distro
            or cleaned.startswith(f"{distro} ")
            or cleaned.startswith(f"{distro}/")
        ):
            return "Linux"

    return None


def _is_valid_number(value: object) -> bool:
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


@dataclass(frozen=True)
class MachineInventory:
    """Learner machine hardware attributes. Unknown fields remain None."""

    ram_gb: float | None = None
    storage_gb: float | None = None
    cpu_cores: int | None = None
    has_gpu: bool | None = None
    gpu_vram_gb: float | None = None
    os: str | None = None
    cpu_model: str | None = None
    gpu_model: str | None = None
    storage_type: str | None = None
    user_edited: bool = False

    def validate_for_requirement(self, requirement: HardwareRequirement) -> dict[str, str]:
        """Validate only hardware fields required by the given published requirement.

        Also rejects any supplied numeric field that is non-numeric or out of range.
        Returns a mapping of field name -> human-readable error message.
        """
        errors: dict[str, str] = {}

        # Validate supplied numeric values even when optional for this track.
        if self.ram_gb is not None and (not _is_valid_number(self.ram_gb) or self.ram_gb <= 0):
            errors["ram_gb"] = "RAM (GB) must be a positive number."
        if self.storage_gb is not None and (
            not _is_valid_number(self.storage_gb) or self.storage_gb <= 0
        ):
            errors["storage_gb"] = "Free storage (GB) must be a positive number."
        if self.cpu_cores is not None and (
            isinstance(self.cpu_cores, bool)
            or not isinstance(self.cpu_cores, int)
            or self.cpu_cores <= 0
        ):
            errors["cpu_cores"] = "CPU cores must be a positive integer."
        if self.gpu_vram_gb is not None and (
            not _is_valid_number(self.gpu_vram_gb) or self.gpu_vram_gb < 0
        ):
            errors["gpu_vram_gb"] = "GPU memory (GB) must be a non-negative number."

        # Enforce presence for fields required by the published requirement.
        if requirement.min_ram_gb is not None and requirement.min_ram_gb > 0:
            if self.ram_gb is None:
                errors["ram_gb"] = "RAM (GB) is required to evaluate this track."

        if requirement.min_storage_gb is not None and requirement.min_storage_gb > 0:
            if self.storage_gb is None:
                errors["storage_gb"] = "Free storage (GB) is required to evaluate this track."

        if requirement.min_cores is not None and requirement.min_cores > 0:
            if self.cpu_cores is None:
                errors["cpu_cores"] = "CPU cores count is required to evaluate this track."

        if requirement.allowed_os:
            if normalize_os(self.os) is None:
                errors["os"] = "Operating system (Windows, Linux, or macOS) is required to evaluate this track."

        if requirement.needs_gpu is True:
            if self.has_gpu is None:
                errors["has_gpu"] = "Dedicated GPU availability is required to evaluate this track."
            elif (
                self.has_gpu is True
                and requirement.min_vram_gb is not None
                and requirement.min_vram_gb > 0
                and self.gpu_vram_gb is None
            ):
                errors["gpu_vram_gb"] = "GPU memory (GB) is required when a dedicated GPU is present."

        return errors


@dataclass(frozen=True)
class Track:
    """A technology track evaluated by the deterministic rule engine."""

    id: str
    name: str
    interest: str
    active: bool = True
    alternatives: tuple[str, ...] = ()


@dataclass(frozen=True)
class HardwareRequirement:
    """Structured hardware requirement fact for a track profile."""

    fact_id: str
    fact_version_id: str
    version_no: int
    track_id: str
    status: FactStatus
    min_ram_gb: float | None = None
    min_storage_gb: float | None = None
    min_cores: int | None = None
    needs_gpu: bool | None = False
    min_vram_gb: float | None = None
    allowed_os: tuple[str, ...] = ()
    source_url: str | None = None
    profile_key: str = "default"
    profile_name: str = "Default"


@dataclass(frozen=True)
class Workaround:
    """Structured workaround fact for a track.

    Only workarounds with status == FactStatus.PUBLISHED and explicit covered_gaps
    may be applied by the RuleEngine.
    """

    fact_id: str
    fact_version_id: str
    version_no: int
    track_id: str
    status: FactStatus
    description: str
    covered_gaps: tuple[str, ...] = ()
    source_url: str | None = None
    applies_to_profiles: tuple[str, ...] | None = None


@dataclass(frozen=True)
class AssessmentResult:
    """Immutable feasibility verdict produced exclusively by RuleEngine (SDD TrackResult)."""

    track_id: str
    track_name: str
    verdict: Verdict
    reasons: tuple[str, ...]
    unmet_requirements: tuple[str, ...]
    workarounds: tuple[str, ...]
    alternatives: tuple[str, ...]
    fact_version_ids: tuple[str, ...]
    profile_key: str = "default"
    profile_name: str = "Default"

    @property
    def workaround(self) -> str | None:
        """Convenience single-string representation of applied workaround(s)."""
        return " ".join(self.workarounds) if self.workarounds else None


@dataclass(frozen=True)
class UnsupportedTrack:
    """Represents a track that could not be assessed due to missing published facts."""

    track_id: str
    track_name: str
    reason: str


@dataclass(frozen=True)
class IncompleteTrack:
    """Represents a track profile skipped because required learner hardware fields are missing."""

    track_id: str
    track_name: str
    missing_fields: tuple[str, ...]
    reason: str
    profile_key: str = "default"
    profile_name: str = "Default"


@dataclass(frozen=True)
class EvaluationBatch:
    """Combined output of evaluating all active tracks without fabricating verdicts."""

    results: tuple[AssessmentResult, ...]
    unsupported_tracks: tuple[UnsupportedTrack, ...]
    incomplete_tracks: tuple[IncompleteTrack, ...] = ()
