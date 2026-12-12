"""Deterministic OOP Rule Engine (SRS FR-03..FR-05, FR-13; SDD Section 6.2 & 6.8)."""

from __future__ import annotations

from app.domain.errors import MachineValidationError, MissingPublishedFactsError
from app.domain.models import (
    AssessmentResult,
    EvaluationBatch,
    FactStatus,
    HardwareRequirement,
    IncompleteTrack,
    MachineInventory,
    Track,
    UnsupportedTrack,
    Verdict,
    Workaround,
    normalize_os,
)
from app.domain.repositories import FactRepository


class RuleEngine:
    """Authoritative deterministic feasibility engine.

    Design invariants (CO-01..CO-03, BR-04..BR-06, PER-03):
    - Receives FactRepository via dependency injection (no direct file, DB, LLM, or network calls).
    - Reads only FactStatus.PUBLISHED facts.
    - Contains zero hardcoded numeric hardware thresholds.
    - Missing required machine values raise MachineValidationError rather than fabricating failures.
    - Missing published requirements raise MissingPublishedFactsError (or record UnsupportedTrack in evaluate_all).
    """

    def __init__(self, fact_repository: FactRepository) -> None:
        self._fact_repository = fact_repository

    def evaluate(self, machine: MachineInventory, track: Track) -> AssessmentResult:
        """Evaluate a single track against its primary published requirement and workaround facts."""
        requirement = self._get_verified_published_requirement(track)
        field_errors = machine.validate_for_requirement(requirement)
        if field_errors:
            raise MachineValidationError(field_errors)
        return self._evaluate_requirement(machine, track, requirement)

    def _evaluate_requirement(
        self,
        machine: MachineInventory,
        track: Track,
        requirement: HardwareRequirement,
    ) -> AssessmentResult:
        """Evaluate a machine against one published HardwareRequirement profile."""
        gaps, reasons = self._find_requirement_gaps(machine, requirement)
        fact_version_ids: list[str] = [requirement.fact_version_id]

        if not gaps:
            return AssessmentResult(
                track_id=track.id,
                track_name=track.name,
                verdict=Verdict.FEASIBLE,
                reasons=("Your machine meets all published requirements.",),
                unmet_requirements=(),
                workarounds=(),
                alternatives=(),
                fact_version_ids=tuple(fact_version_ids),
                profile_key=requirement.profile_key,
                profile_name=requirement.profile_name,
            )

        matched_workarounds = self._find_covering_workarounds(
            track.id, gaps, profile_key=requirement.profile_key
        )
        if matched_workarounds is not None:
            for wa in matched_workarounds:
                fact_version_ids.append(wa.fact_version_id)
            return AssessmentResult(
                track_id=track.id,
                track_name=track.name,
                verdict=Verdict.FEASIBLE_WITH_WORKAROUND,
                reasons=tuple(reasons),
                unmet_requirements=tuple(gaps),
                workarounds=tuple(wa.description for wa in matched_workarounds),
                alternatives=(),
                fact_version_ids=tuple(fact_version_ids),
                profile_key=requirement.profile_key,
                profile_name=requirement.profile_name,
            )

        return AssessmentResult(
            track_id=track.id,
            track_name=track.name,
            verdict=Verdict.NOT_FEASIBLE_LOCALLY,
            reasons=tuple(reasons),
            unmet_requirements=tuple(gaps),
            workarounds=(),
            alternatives=track.alternatives,
            fact_version_ids=tuple(fact_version_ids),
            profile_key=requirement.profile_key,
            profile_name=requirement.profile_name,
        )

    def evaluate_all(self, machine: MachineInventory) -> EvaluationBatch:
        """Evaluate every active track and each of its published hardware profiles independently."""
        active_tracks = [t for t in self._fact_repository.list_active_tracks() if t.active]

        results: list[AssessmentResult] = []
        unsupported: list[UnsupportedTrack] = []
        incomplete: list[IncompleteTrack] = []

        for track in active_tracks:
            requirements = self._get_verified_published_requirements(track)
            if not requirements:
                unsupported.append(
                    UnsupportedTrack(
                        track_id=track.id,
                        track_name=track.name,
                        reason=f"No published hardware requirement facts found for track '{track.name}'.",
                    )
                )
                continue

            for req in requirements:
                field_errors = machine.validate_for_requirement(req)
                if field_errors:
                    invalid_supplied = {
                        k: msg
                        for k, msg in field_errors.items()
                        if (
                            (k == "ram_gb" and machine.ram_gb is not None)
                            or (k == "storage_gb" and machine.storage_gb is not None)
                            or (k == "cpu_cores" and machine.cpu_cores is not None)
                            or (k == "gpu_vram_gb" and machine.gpu_vram_gb is not None)
                        )
                    }
                    if invalid_supplied:
                        raise MachineValidationError(invalid_supplied)

                    missing_keys = tuple(sorted(field_errors.keys()))
                    incomplete.append(
                        IncompleteTrack(
                            track_id=track.id,
                            track_name=track.name,
                            missing_fields=missing_keys,
                            reason=(
                                f"Incomplete hardware information for {track.name} ({req.profile_name}); "
                                f"please enter: {', '.join(missing_keys)}."
                            ),
                            profile_key=req.profile_key,
                            profile_name=req.profile_name,
                        )
                    )
                    continue

                results.append(self._evaluate_requirement(machine, track, req))

        return EvaluationBatch(
            results=tuple(results),
            unsupported_tracks=tuple(unsupported),
            incomplete_tracks=tuple(incomplete),
        )

    def _get_verified_published_requirement(self, track: Track) -> HardwareRequirement:
        requirement = self._fact_repository.get_published_requirement(track.id)
        if requirement is None or requirement.status != FactStatus.PUBLISHED:
            raise MissingPublishedFactsError(track.id, track.name)
        return requirement

    def _get_verified_published_requirements(self, track: Track) -> list[HardwareRequirement]:
        return [
            req
            for req in self._fact_repository.list_published_requirements(track.id)
            if req.status == FactStatus.PUBLISHED
        ]

    @staticmethod
    def _find_requirement_gaps(
        machine: MachineInventory,
        requirement: HardwareRequirement,
    ) -> tuple[list[str], list[str]]:
        gaps: list[str] = []
        reasons: list[str] = []

        normalized_os = normalize_os(machine.os)
        if requirement.allowed_os and normalized_os is not None:
            if normalized_os not in requirement.allowed_os:
                gaps.append("os")
                allowed = " / ".join(requirement.allowed_os)
                reasons.append(f"{normalized_os} is not supported (needs {allowed}).")

        if (
            requirement.min_ram_gb is not None
            and requirement.min_ram_gb > 0
            and machine.ram_gb is not None
            and machine.ram_gb < requirement.min_ram_gb
        ):
            gaps.append("ram")
            reasons.append(
                f"RAM is {machine.ram_gb:g} GB, needs {requirement.min_ram_gb:g} GB."
            )

        if (
            requirement.min_storage_gb is not None
            and requirement.min_storage_gb > 0
            and machine.storage_gb is not None
            and machine.storage_gb < requirement.min_storage_gb
        ):
            gaps.append("storage")
            reasons.append(
                f"Free storage is {machine.storage_gb:g} GB, needs {requirement.min_storage_gb:g} GB."
            )

        if (
            requirement.min_cores is not None
            and requirement.min_cores > 0
            and machine.cpu_cores is not None
            and machine.cpu_cores < requirement.min_cores
        ):
            gaps.append("cpu_cores")
            reasons.append(
                f"CPU has {machine.cpu_cores} cores, needs {requirement.min_cores}."
            )

        if requirement.needs_gpu is True:
            if machine.has_gpu is False:
                gaps.append("gpu")
                reasons.append("A dedicated GPU is required.")
            elif (
                machine.has_gpu is True
                and requirement.min_vram_gb is not None
                and requirement.min_vram_gb > 0
                and machine.gpu_vram_gb is not None
                and machine.gpu_vram_gb < requirement.min_vram_gb
            ):
                gaps.append("vram")
                reasons.append(
                    f"GPU memory is {machine.gpu_vram_gb:g} GB, needs {requirement.min_vram_gb:g} GB."
                )

        return gaps, reasons

    def _find_covering_workarounds(
        self,
        track_id: str,
        unmet_gaps: list[str],
        *,
        profile_key: str = "default",
    ) -> list[Workaround] | None:
        """Return published workarounds that explicitly cover every unmet gap, or None."""
        published_workarounds = [
            wa
            for wa in self._fact_repository.get_published_workarounds(track_id)
            if wa.status == FactStatus.PUBLISHED
            and len(wa.covered_gaps) > 0
            and (not wa.applies_to_profiles or profile_key in wa.applies_to_profiles)
        ]
        # Deterministic ordering by fact_version_id
        published_workarounds.sort(key=lambda w: w.fact_version_id)

        unmet_set = set(unmet_gaps)

        # Prefer a single published workaround that covers all unmet gaps.
        for wa in published_workarounds:
            if unmet_set.issubset(set(wa.covered_gaps)):
                return [wa]

        # Otherwise check if a deterministic set of published workarounds collectively covers all unmet gaps.
        selected: list[Workaround] = []
        covered: set[str] = set()
        for wa in published_workarounds:
            relevant = unmet_set.intersection(wa.covered_gaps) - covered
            if relevant:
                selected.append(wa)
                covered.update(relevant)
                if covered == unmet_set:
                    return selected

        return None
