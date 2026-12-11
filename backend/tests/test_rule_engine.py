"""Comprehensive unit tests for SpecPath Domain Models, RuleEngine, and SeedFactRepository."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import pytest

from app.domain import (
    FactRepository,
    FactStatus,
    HardwareRequirement,
    MachineInventory,
    MachineValidationError,
    MissingPublishedFactsError,
    RuleEngine,
    Track,
    Verdict,
    Workaround,
)
from app.repositories import SeedFactRepository


class FakeFactRepository(FactRepository):
    """In-memory repository for deterministic unit testing (no files, DB, or network)."""

    def __init__(
        self,
        tracks: list[Track],
        requirements: dict[str, HardwareRequirement] | None = None,
        workarounds: dict[str, list[Workaround]] | None = None,
    ) -> None:
        self._tracks = tracks
        self._requirements = requirements or {}
        self._workarounds = workarounds or {}

    def list_active_tracks(self) -> list[Track]:
        return [t for t in self._tracks if t.active]

    def get_published_requirement(self, track_id: str) -> HardwareRequirement | None:
        return self._requirements.get(track_id)

    def get_published_workarounds(self, track_id: str) -> list[Workaround]:
        return list(self._workarounds.get(track_id, []))


def _sample_tracks() -> tuple[Track, Track, Track]:
    web = Track(
        id="web",
        name="Web Development",
        interest="Web",
        alternatives=("Use a cloud IDE in the browser",),
    )
    ml = Track(
        id="ml",
        name="Machine Learning / Deep Learning",
        interest="AI/ML",
        alternatives=("Google Colab", "Kaggle Notebooks"),
    )
    games = Track(
        id="games",
        name="Game Development (Unity)",
        interest="Games",
        alternatives=("Godot (2D)",),
    )
    return web, ml, games


def _sample_requirements() -> dict[str, HardwareRequirement]:
    return {
        "web": HardwareRequirement(
            fact_id="seed-req:web",
            fact_version_id="seed-req:web:v1",
            version_no=1,
            track_id="web",
            status=FactStatus.PUBLISHED,
            min_ram_gb=4,
            min_storage_gb=20,
            min_cores=2,
            needs_gpu=False,
            min_vram_gb=0,
            allowed_os=("Windows", "Linux", "macOS"),
        ),
        "ml": HardwareRequirement(
            fact_id="seed-req:ml",
            fact_version_id="seed-req:ml:v2",
            version_no=2,
            track_id="ml",
            status=FactStatus.PUBLISHED,
            min_ram_gb=16,
            min_storage_gb=50,
            min_cores=4,
            needs_gpu=True,
            min_vram_gb=6,
            allowed_os=("Windows", "Linux", "macOS"),
        ),
        "games": HardwareRequirement(
            fact_id="seed-req:games",
            fact_version_id="seed-req:games:v1",
            version_no=1,
            track_id="games",
            status=FactStatus.PUBLISHED,
            min_ram_gb=8,
            min_storage_gb=40,
            min_cores=4,
            needs_gpu=True,
            min_vram_gb=2,
            allowed_os=("Windows", "macOS"),
        ),
    }


def test_exact_srs_verdict_strings() -> None:
    assert Verdict.FEASIBLE.value == "Feasible"
    assert Verdict.FEASIBLE_WITH_WORKAROUND.value == "Feasible with workaround"
    assert Verdict.NOT_FEASIBLE_LOCALLY.value == "Not feasible locally"


def test_feasible_verdict_when_all_published_requirements_met() -> None:
    _, ml, _ = _sample_tracks()
    repo = FakeFactRepository([ml], _sample_requirements())
    engine = RuleEngine(repo)

    machine = MachineInventory(
        ram_gb=32,
        storage_gb=500,
        cpu_cores=8,
        has_gpu=True,
        gpu_vram_gb=8,
        os="Windows",
    )
    result = engine.evaluate(machine, ml)

    assert result.verdict is Verdict.FEASIBLE
    assert result.unmet_requirements == ()
    assert result.workarounds == ()
    assert result.workaround is None
    assert result.alternatives == ()
    assert result.fact_version_ids == ("seed-req:ml:v2",)


def test_feasible_with_workaround_when_published_workaround_covers_gaps() -> None:
    _, ml, _ = _sample_tracks()
    wa = Workaround(
        fact_id="seed-wa:ml",
        fact_version_id="seed-wa:ml:v1",
        version_no=1,
        track_id="ml",
        status=FactStatus.PUBLISHED,
        description="Use cloud GPU notebooks such as Google Colab.",
        covered_gaps=("gpu", "vram"),
    )
    repo = FakeFactRepository([ml], _sample_requirements(), {"ml": [wa]})
    engine = RuleEngine(repo)

    machine = MachineInventory(
        ram_gb=16,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        gpu_vram_gb=None,
        os="Linux",
    )
    result = engine.evaluate(machine, ml)

    assert result.verdict is Verdict.FEASIBLE_WITH_WORKAROUND
    assert result.unmet_requirements == ("gpu",)
    assert result.workarounds == ("Use cloud GPU notebooks such as Google Colab.",)
    assert result.workaround == "Use cloud GPU notebooks such as Google Colab."
    assert result.fact_version_ids == ("seed-req:ml:v2", "seed-wa:ml:v1")


def test_multiple_workarounds_collectively_covering_gaps() -> None:
    _, ml, _ = _sample_tracks()
    wa_ram = Workaround(
        fact_id="seed-wa:ml-ram",
        fact_version_id="seed-wa:ml-ram:v1",
        version_no=1,
        track_id="ml",
        status=FactStatus.PUBLISHED,
        description="Use hosted notebooks for high-memory datasets.",
        covered_gaps=("ram",),
    )
    wa_gpu = Workaround(
        fact_id="seed-wa:ml-gpu",
        fact_version_id="seed-wa:ml-gpu:v1",
        version_no=1,
        track_id="ml",
        status=FactStatus.PUBLISHED,
        description="Train models on cloud GPUs.",
        covered_gaps=("gpu",),
    )
    repo = FakeFactRepository([ml], _sample_requirements(), {"ml": [wa_ram, wa_gpu]})
    engine = RuleEngine(repo)

    machine = MachineInventory(
        ram_gb=8,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Windows",
    )
    result = engine.evaluate(machine, ml)

    assert result.verdict is Verdict.FEASIBLE_WITH_WORKAROUND
    assert set(result.unmet_requirements) == {"ram", "gpu"}
    assert len(result.workarounds) == 2
    assert result.fact_version_ids == ("seed-req:ml:v2", "seed-wa:ml-gpu:v1", "seed-wa:ml-ram:v1")


def test_not_feasible_locally_when_no_covering_workaround_exists() -> None:
    _, ml, _ = _sample_tracks()
    # Unstructured workaround with empty covered_gaps must NEVER be applied.
    generic_wa = Workaround(
        fact_id="seed-wa:ml",
        fact_version_id="seed-wa:ml:v1",
        version_no=1,
        track_id="ml",
        status=FactStatus.PUBLISHED,
        description="Generic advice without gap mapping.",
        covered_gaps=(),
    )
    repo = FakeFactRepository([ml], _sample_requirements(), {"ml": [generic_wa]})
    engine = RuleEngine(repo)

    machine = MachineInventory(
        ram_gb=16,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Windows",
    )
    result = engine.evaluate(machine, ml)

    assert result.verdict is Verdict.NOT_FEASIBLE_LOCALLY
    assert result.unmet_requirements == ("gpu",)
    assert result.workarounds == ()
    assert result.alternatives == ("Google Colab", "Kaggle Notebooks")
    assert result.fact_version_ids == ("seed-req:ml:v2",)


def test_partial_workaround_coverage_yields_not_feasible_locally() -> None:
    _, ml, _ = _sample_tracks()
    wa_gpu_only = Workaround(
        fact_id="seed-wa:ml",
        fact_version_id="seed-wa:ml:v1",
        version_no=1,
        track_id="ml",
        status=FactStatus.PUBLISHED,
        description="Use cloud GPUs.",
        covered_gaps=("gpu",),
    )
    repo = FakeFactRepository([ml], _sample_requirements(), {"ml": [wa_gpu_only]})
    engine = RuleEngine(repo)

    # Fails both RAM and GPU; workaround only covers GPU.
    machine = MachineInventory(
        ram_gb=8,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Windows",
    )
    result = engine.evaluate(machine, ml)

    assert result.verdict is Verdict.NOT_FEASIBLE_LOCALLY
    assert set(result.unmet_requirements) == {"ram", "gpu"}
    assert result.workarounds == ()
    assert result.fact_version_ids == ("seed-req:ml:v2",)


def test_unknown_required_hardware_values_raise_validation_error_not_verdict() -> None:
    _, ml, _ = _sample_tracks()
    repo = FakeFactRepository([ml], _sample_requirements())
    engine = RuleEngine(repo)

    # All hardware fields unknown (None)
    unknown_machine = MachineInventory()
    with pytest.raises(MachineValidationError) as exc_info:
        engine.evaluate(unknown_machine, ml)

    errors = exc_info.value.field_errors
    assert set(errors.keys()) == {"ram_gb", "storage_gb", "cpu_cores", "os", "has_gpu"}


def test_unknown_vram_required_only_when_has_gpu_is_true() -> None:
    _, ml, _ = _sample_tracks()
    repo = FakeFactRepository([ml], _sample_requirements())
    engine = RuleEngine(repo)

    machine_missing_vram = MachineInventory(
        ram_gb=16,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=True,
        gpu_vram_gb=None,
        os="Windows",
    )
    with pytest.raises(MachineValidationError) as exc_info:
        engine.evaluate(machine_missing_vram, ml)

    assert list(exc_info.value.field_errors.keys()) == ["gpu_vram_gb"]


def test_non_required_unknown_gpu_fields_do_not_block_web_track() -> None:
    web, _, _ = _sample_tracks()
    repo = FakeFactRepository([web], _sample_requirements())
    engine = RuleEngine(repo)

    # GPU and VRAM are unknown (None), which is allowed because web does not require GPU.
    machine = MachineInventory(
        ram_gb=8,
        storage_gb=50,
        cpu_cores=4,
        has_gpu=None,
        gpu_vram_gb=None,
        os="Windows",
    )
    result = engine.evaluate(machine, web)
    assert result.verdict is Verdict.FEASIBLE


def test_invalid_numeric_values_raise_validation_error() -> None:
    web, _, _ = _sample_tracks()
    repo = FakeFactRepository([web], _sample_requirements())
    engine = RuleEngine(repo)

    bad_machine = MachineInventory(
        ram_gb=0,
        storage_gb=-10,
        cpu_cores=0,
        gpu_vram_gb=-2,
        os="Windows",
    )
    with pytest.raises(MachineValidationError) as exc_info:
        engine.evaluate(bad_machine, web)

    assert set(exc_info.value.field_errors.keys()) == {
        "ram_gb",
        "storage_gb",
        "cpu_cores",
        "gpu_vram_gb",
    }


@pytest.mark.parametrize(
    "status",
    [
        FactStatus.PROPOSED,
        FactStatus.VALIDATED,
        FactStatus.APPROVED,
        FactStatus.REJECTED,
        FactStatus.SUPERSEDED,
    ],
)
def test_unpublished_requirement_facts_are_rejected(status: FactStatus) -> None:
    web, _, _ = _sample_tracks()
    unpublished_req = HardwareRequirement(
        fact_id="seed-req:web",
        fact_version_id="seed-req:web:v1",
        version_no=1,
        track_id="web",
        status=status,
        min_ram_gb=4,
        min_storage_gb=20,
        min_cores=2,
        needs_gpu=False,
        min_vram_gb=0,
        allowed_os=("Windows",),
    )
    repo = FakeFactRepository([web], {"web": unpublished_req})
    engine = RuleEngine(repo)
    machine = MachineInventory(ram_gb=8, storage_gb=100, cpu_cores=4, os="Windows")

    with pytest.raises(MissingPublishedFactsError):
        engine.evaluate(machine, web)


def test_unpublished_workaround_is_ignored() -> None:
    _, ml, _ = _sample_tracks()
    draft_wa = Workaround(
        fact_id="seed-wa:ml",
        fact_version_id="seed-wa:ml:v1",
        version_no=1,
        track_id="ml",
        status=FactStatus.APPROVED,  # Not yet PUBLISHED
        description="Cloud GPU workaround",
        covered_gaps=("gpu",),
    )
    repo = FakeFactRepository([ml], _sample_requirements(), {"ml": [draft_wa]})
    engine = RuleEngine(repo)

    machine = MachineInventory(
        ram_gb=16,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Windows",
    )
    result = engine.evaluate(machine, ml)
    assert result.verdict is Verdict.NOT_FEASIBLE_LOCALLY
    assert result.fact_version_ids == ("seed-req:ml:v2",)


def test_evaluate_all_handles_multiple_tracks_inactive_and_unsupported() -> None:
    web, ml, games = _sample_tracks()
    inactive = Track(id="legacy", name="Legacy Track", interest="Other", active=False)
    wa_ml = Workaround(
        fact_id="seed-wa:ml",
        fact_version_id="seed-wa:ml:v1",
        version_no=1,
        track_id="ml",
        status=FactStatus.PUBLISHED,
        description="Use cloud GPUs.",
        covered_gaps=("gpu",),
    )
    # Provide published requirements for web & ml only; games has no published facts.
    reqs = {k: v for k, v in _sample_requirements().items() if k in ("web", "ml")}
    repo = FakeFactRepository([web, ml, games, inactive], reqs, {"ml": [wa_ml]})
    engine = RuleEngine(repo)

    machine = MachineInventory(
        ram_gb=16,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Linux",
    )
    batch = engine.evaluate_all(machine)

    assert [r.track_id for r in batch.results] == ["web", "ml"]
    assert batch.results[0].verdict is Verdict.FEASIBLE
    assert batch.results[1].verdict is Verdict.FEASIBLE_WITH_WORKAROUND
    assert [u.track_id for u in batch.unsupported_tracks] == ["games"]


def test_deterministic_repeatability_and_immutability() -> None:
    web, ml, games = _sample_tracks()
    wa_ml = Workaround(
        fact_id="seed-wa:ml",
        fact_version_id="seed-wa:ml:v1",
        version_no=1,
        track_id="ml",
        status=FactStatus.PUBLISHED,
        description="Use cloud GPUs.",
        covered_gaps=("gpu",),
    )
    repo = FakeFactRepository([web, ml, games], _sample_requirements(), {"ml": [wa_ml]})
    engine = RuleEngine(repo)

    machine = MachineInventory(
        ram_gb=16,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Linux",
    )
    run_1 = engine.evaluate_all(machine)
    run_2 = engine.evaluate_all(machine)
    assert run_1 == run_2

    with pytest.raises(FrozenInstanceError):
        run_1.results[0].verdict = Verdict.NOT_FEASIBLE_LOCALLY  # type: ignore[misc]


def test_seed_fact_repository_keeps_provisional_facts_unpublished_and_gaps_empty() -> None:
    repo = SeedFactRepository()
    tracks = repo.list_active_tracks()
    assert len(tracks) == 6
    assert len(repo.interests) == 6

    provisional_reqs = repo.list_provisional_requirements()
    assert len(provisional_reqs) == 6
    req_ids = {r.fact_version_id for r in provisional_reqs}
    assert "seed-req:ml:v1" in req_ids
    assert all(r.status is FactStatus.PROPOSED for r in provisional_reqs)

    ml_workarounds = repo.list_provisional_workarounds("ml")
    assert len(ml_workarounds) == 1
    assert ml_workarounds[0].fact_version_id == "seed-wa:ml:v1"
    assert ml_workarounds[0].status is FactStatus.PROPOSED
    assert ml_workarounds[0].covered_gaps == ()

    # Provisional facts must NOT be treated as published facts by RuleEngine.
    engine = RuleEngine(repo)
    machine = MachineInventory(
        ram_gb=32,
        storage_gb=500,
        cpu_cores=8,
        has_gpu=True,
        gpu_vram_gb=8,
        os="Windows",
    )
    batch = engine.evaluate_all(machine)
    assert batch.results == ()
    assert len(batch.unsupported_tracks) == 6
