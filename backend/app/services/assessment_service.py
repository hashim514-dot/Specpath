"""Service orchestrating deterministic feasibility assessments and persistence (FR-03..05, FR-13)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FeasibilityResultModel, MachineModel, TrackModel
from app.domain import MachineInventory, RuleEngine, Verdict
from app.repositories import PostgresFactRepository
from app.schemas.assessment import (
    AssessmentResponse,
    IncompleteTrackResponse,
    NoDeviceTrackResponse,
    TrackAssessmentResultResponse,
    UnsupportedTrackResponse,
)

DOMAIN_TO_DB_VERDICT: dict[Verdict, str] = {
    Verdict.FEASIBLE: "feasible",
    Verdict.FEASIBLE_WITH_WORKAROUND: "feasible_with_workaround",
    Verdict.NOT_FEASIBLE_LOCALLY: "not_feasible_locally",
}

DB_TO_DOMAIN_VERDICT: dict[str, Verdict] = {v: k for k, v in DOMAIN_TO_DB_VERDICT.items()}


def to_db_verdict(verdict: Verdict) -> str:
    return DOMAIN_TO_DB_VERDICT[verdict]


def from_db_verdict(db_value: str) -> Verdict:
    return DB_TO_DOMAIN_VERDICT[db_value]


class AssessmentNotFoundError(LookupError):
    """Raised when a requested machine or assessment record does not exist."""


class AssessmentAccessError(PermissionError):
    """Raised when a learner attempts to access a machine or assessment owned by another user."""


class AssessmentService:
    """Runs RuleEngine against PostgresFactRepository and persists results (no LLM calls)."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._fact_repo = PostgresFactRepository(session)
        self._rule_engine = RuleEngine(self._fact_repo)

    def run_assessment(
        self,
        user_id: uuid.UUID,
        machine_id: uuid.UUID,
    ) -> AssessmentResponse:
        machine = self._session.get(MachineModel, machine_id)
        if machine is None:
            raise AssessmentNotFoundError(f"Machine {machine_id} not found.")
        if machine.user_id != user_id:
            raise AssessmentAccessError("You do not have permission to assess this machine.")

        if machine.has_device is False:
            return self._build_no_device_response(machine)

        inventory = self._to_machine_inventory(machine)
        batch = self._rule_engine.evaluate_all(inventory)

        track_rows = {
            row.id: row
            for row in self._session.scalars(select(TrackModel)).all()
        }

        persisted_responses: list[TrackAssessmentResultResponse] = []
        for result in batch.results:
            track_uuid = uuid.UUID(result.track_id)
            fact_version_uuids = [uuid.UUID(fid) for fid in result.fact_version_ids]

            workaround_payload = (
                {
                    "workarounds": list(result.workarounds),
                    "alternatives": list(result.alternatives),
                    "unmet_requirements": list(result.unmet_requirements),
                }
                if (result.workarounds or result.alternatives or result.unmet_requirements)
                else None
            )

            db_row = FeasibilityResultModel(
                machine_id=machine.id,
                track_id=track_uuid,
                profile_key=result.profile_key,
                profile_name=result.profile_name,
                verdict=to_db_verdict(result.verdict),
                reasons=list(result.reasons),
                workaround=workaround_payload,
                fact_version_ids=fact_version_uuids,
                explanation=None,
            )
            self._session.add(db_row)
            self._session.flush()

            track_row = track_rows.get(track_uuid)
            persisted_responses.append(
                TrackAssessmentResultResponse(
                    id=db_row.id,
                    machine_id=db_row.machine_id,
                    track_id=db_row.track_id,
                    track_slug=track_row.slug if track_row is not None else "",
                    track_name=result.track_name,
                    profile_key=result.profile_key,
                    profile_name=result.profile_name,
                    verdict=result.verdict.value,
                    reasons=list(result.reasons),
                    unmet_requirements=list(result.unmet_requirements),
                    workarounds=list(result.workarounds),
                    alternatives=list(result.alternatives),
                    fact_version_ids=fact_version_uuids,
                    explanation=db_row.explanation,
                    created_at=db_row.created_at,
                )
            )

        self._session.commit()

        unsupported = [
            UnsupportedTrackResponse(
                track_id=uuid.UUID(item.track_id),
                track_name=item.track_name,
                reason=item.reason,
            )
            for item in batch.unsupported_tracks
        ]

        incomplete = [
            IncompleteTrackResponse(
                track_id=uuid.UUID(item.track_id),
                track_name=item.track_name,
                profile_key=item.profile_key,
                profile_name=item.profile_name,
                missing_fields=list(item.missing_fields),
                reason=item.reason,
            )
            for item in batch.incomplete_tracks
        ]
        missing_fields, message = self._summarize_incomplete(
            incomplete, has_results=bool(persisted_responses)
        )

        return AssessmentResponse(
            assessment_id=machine.id,
            machine_id=machine.id,
            has_device=True,
            results=persisted_responses,
            unsupported_tracks=unsupported,
            incomplete_tracks=incomplete,
            missing_fields=missing_fields,
            message=message,
        )

    def get_assessment(
        self,
        user_id: uuid.UUID,
        assessment_id: uuid.UUID,
    ) -> AssessmentResponse:
        """Retrieve saved assessment results by machine_id or by a single feasibility_result id."""
        machine = self._session.get(MachineModel, assessment_id)
        if machine is not None:
            if machine.user_id != user_id:
                raise AssessmentAccessError("You do not have permission to view this assessment.")

            if machine.has_device is False:
                return self._build_no_device_response(machine)

            stmt = (
                select(FeasibilityResultModel, TrackModel)
                .join(TrackModel, TrackModel.id == FeasibilityResultModel.track_id)
                .where(FeasibilityResultModel.machine_id == machine.id)
                .order_by(
                    TrackModel.slug.asc(),
                    FeasibilityResultModel.profile_key.asc(),
                    FeasibilityResultModel.created_at.desc(),
                    FeasibilityResultModel.id.desc(),
                )
            )
            rows = self._session.execute(stmt).all()
            inventory = self._to_machine_inventory(machine)
            if not rows:
                unsupported, incomplete = self._collect_unassessed_tracks(
                    inventory, evaluated_profiles=set()
                )
                missing_fields, message = self._summarize_incomplete(
                    incomplete, has_results=False
                )
                return AssessmentResponse(
                    assessment_id=machine.id,
                    machine_id=machine.id,
                    results=[],
                    unsupported_tracks=unsupported,
                    incomplete_tracks=incomplete,
                    missing_fields=missing_fields,
                    message=message,
                )

            latest_by_profile: dict[tuple[uuid.UUID, str], tuple[FeasibilityResultModel, TrackModel]] = {}
            for res_row, track_row in rows:
                key = (res_row.track_id, res_row.profile_key or "default")
                if key not in latest_by_profile:
                    latest_by_profile[key] = (res_row, track_row)

            results = [
                self._to_track_result_response(res_row, track_row)
                for res_row, track_row in latest_by_profile.values()
            ]
            unsupported, incomplete = self._collect_unassessed_tracks(
                inventory, evaluated_profiles=set(latest_by_profile.keys())
            )
            missing_fields, message = self._summarize_incomplete(
                incomplete, has_results=bool(results)
            )
            return AssessmentResponse(
                assessment_id=machine.id,
                machine_id=machine.id,
                results=results,
                unsupported_tracks=unsupported,
                incomplete_tracks=incomplete,
                missing_fields=missing_fields,
                message=message,
            )

        single = self._session.execute(
            select(FeasibilityResultModel, TrackModel, MachineModel)
            .join(TrackModel, TrackModel.id == FeasibilityResultModel.track_id)
            .join(MachineModel, MachineModel.id == FeasibilityResultModel.machine_id)
            .where(FeasibilityResultModel.id == assessment_id)
        ).first()
        if single is None:
            raise AssessmentNotFoundError(f"Assessment {assessment_id} not found.")

        res_row, track_row, owner_machine = single
        if owner_machine.user_id != user_id:
            raise AssessmentAccessError("You do not have permission to view this assessment.")

        return AssessmentResponse(
            assessment_id=res_row.id,
            machine_id=owner_machine.id,
            results=[self._to_track_result_response(res_row, track_row)],
            unsupported_tracks=[],
        )

    def _build_no_device_response(self, machine: MachineModel) -> AssessmentResponse:
        active_tracks = self._session.scalars(
            select(TrackModel).where(TrackModel.active.is_(True)).order_by(TrackModel.slug.asc())
        ).all()
        available_tracks = [
            NoDeviceTrackResponse(
                track_id=t.id,
                track_slug=t.slug,
                track_name=t.name,
                published_workarounds=[
                    wa.description
                    for wa in self._fact_repo.get_published_workarounds(str(t.id))
                ],
            )
            for t in active_tracks
        ]
        return AssessmentResponse(
            assessment_id=machine.id,
            machine_id=machine.id,
            has_device=False,
            results=[],
            unsupported_tracks=[],
            incomplete_tracks=[],
            missing_fields=[],
            available_tracks=available_tracks,
            message=(
                "You indicated that you do not have a computer. Local hardware feasibility was "
                "not evaluated, and no feasibility verdicts were fabricated. Explore the track "
                "roadmaps below."
            ),
        )

    def _collect_unassessed_tracks(
        self,
        inventory: MachineInventory,
        *,
        evaluated_profiles: set[tuple[uuid.UUID, str]],
    ) -> tuple[list[UnsupportedTrackResponse], list[IncompleteTrackResponse]]:
        unsupported: list[UnsupportedTrackResponse] = []
        incomplete: list[IncompleteTrackResponse] = []
        for track in self._fact_repo.list_active_tracks():
            track_uuid = uuid.UUID(track.id)
            reqs = self._fact_repo.list_published_requirements(track.id)
            if not reqs:
                if not any(tid == track_uuid for tid, _ in evaluated_profiles):
                    unsupported.append(
                        UnsupportedTrackResponse(
                            track_id=track_uuid,
                            track_name=track.name,
                            reason=(
                                f"Assessment unsupported for track {track.name} ({track.id}): "
                                "no published requirement facts available."
                            ),
                        )
                    )
                continue
            for req in reqs:
                if (track_uuid, req.profile_key) in evaluated_profiles:
                    continue
                field_errors = inventory.validate_for_requirement(req)
                if field_errors:
                    missing_keys = sorted(field_errors.keys())
                    incomplete.append(
                        IncompleteTrackResponse(
                            track_id=track_uuid,
                            track_name=track.name,
                            profile_key=req.profile_key,
                            profile_name=req.profile_name,
                            missing_fields=missing_keys,
                            reason=(
                                f"Incomplete hardware information for {track.name} ({req.profile_name}); "
                                f"please enter: {', '.join(missing_keys)}."
                            ),
                        )
                    )
        return unsupported, incomplete

    @staticmethod
    def _summarize_incomplete(
        incomplete: list[IncompleteTrackResponse],
        *,
        has_results: bool,
    ) -> tuple[list[str], str | None]:
        missing_fields = sorted({f for item in incomplete for f in item.missing_fields})
        if not incomplete:
            return [], None
        fields_str = ", ".join(missing_fields)
        if not has_results:
            return (
                missing_fields,
                f"No tracks could be evaluated because required hardware information is missing: {fields_str}. "
                "Please enter the missing hardware specifications and re-run the assessment.",
            )
        return (
            missing_fields,
            f"Some tracks could not be evaluated because required hardware information is missing: {fields_str}.",
        )

    @staticmethod
    def _to_machine_inventory(machine: MachineModel) -> MachineInventory:
        return MachineInventory(
            ram_gb=float(machine.ram_gb) if machine.ram_gb is not None else None,
            storage_gb=float(machine.storage_gb) if machine.storage_gb is not None else None,
            cpu_cores=machine.cpu_cores,
            has_gpu=machine.has_gpu,
            gpu_vram_gb=(
                float(machine.gpu_vram_gb) if machine.gpu_vram_gb is not None else None
            ),
            os=machine.os,
            cpu_model=machine.cpu_model,
            gpu_model=machine.gpu_model,
            storage_type=machine.storage_type,
            user_edited=machine.user_edited,
        )

    @staticmethod
    def _to_track_result_response(
        row: FeasibilityResultModel,
        track: TrackModel,
    ) -> TrackAssessmentResultResponse:
        wa_data = row.workaround if isinstance(row.workaround, dict) else {}
        return TrackAssessmentResultResponse(
            id=row.id,
            machine_id=row.machine_id,
            track_id=row.track_id,
            track_slug=track.slug,
            track_name=track.name,
            profile_key=row.profile_key or "default",
            profile_name=row.profile_name or "Default",
            verdict=from_db_verdict(row.verdict).value,
            reasons=list(row.reasons or []),
            unmet_requirements=list(wa_data.get("unmet_requirements", [])),
            workarounds=list(wa_data.get("workarounds", [])),
            alternatives=list(wa_data.get("alternatives", [])),
            fact_version_ids=list(row.fact_version_ids or []),
            explanation=row.explanation,
            created_at=row.created_at,
        )

