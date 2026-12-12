"""PostgreSQL integration tests against the dedicated local specpath_test database.

Safety guards:
- Skips cleanly if SPECPATH_TEST_DATABASE_URL is not configured.
- Refuses to run unless SPECPATH_TEST_DATABASE_URL explicitly targets 'specpath_test'
  (never touches specpath_dev).
"""

from __future__ import annotations

from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import inspect, select, text

from app.core.config import settings
from app.db import (
    FactModel,
    FeasibilityResultModel,
    MachineModel,
    ResourceModel,
    RoadmapStepModel,
    TrackModel,
    UserModel,
    create_db_engine,
    create_session_factory,
)
from app.db.seed import seed_provisional_data
from app.domain import FactStatus, MachineInventory, RuleEngine, Verdict
from app.repositories import FactLifecycleError, PostgresFactRepository
from app.repositories.postgres_fact_repository import (
    HARDWARE_REQUIREMENT_KEY,
    WORKAROUND_KEY,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _require_test_db_url() -> str:
    url = settings.test_database_url
    if not url:
        pytest.skip(
            "SPECPATH_TEST_DATABASE_URL is not set. Configure backend/.env to run PostgreSQL integration tests."
        )
    if not url.rstrip("/").endswith("/specpath_test"):
        pytest.fail(
            "Safety guard: SPECPATH_TEST_DATABASE_URL must target the 'specpath_test' database."
        )
    return url


@pytest.fixture(scope="module")
def migrated_test_engine():
    url = _require_test_db_url()
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)

    command.upgrade(alembic_cfg, "head")
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(migrated_test_engine):
    """Run each test inside a rolled-back transaction so specpath_test stays clean."""
    connection = migrated_test_engine.connect()
    outer_tx = connection.begin()
    SessionFactory = create_session_factory(connection)  # type: ignore[arg-type]
    session = SessionFactory()
    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()


def test_alembic_migration_creates_all_ten_sdd_tables(migrated_test_engine) -> None:
    inspector = inspect(migrated_test_engine)
    tables = set(inspector.get_table_names())
    expected = {
        "users",
        "learner_profiles",
        "machines",
        "tracks",
        "facts",
        "fact_versions",
        "feasibility_results",
        "roadmap_steps",
        "resources",
        "resource_ratings",
    }
    assert expected.issubset(tables)


def test_seed_loader_is_idempotent_and_preserves_provisional_status(db_session) -> None:
    first = seed_provisional_data(db_session)
    assert first.tracks_inserted == 6
    assert first.resources_inserted == 23
    assert first.provisional_facts_inserted == 12  # 6 requirements + 6 workarounds

    # Promote one fact through lifecycle to ensure a second seed run never overwrites it.
    ml_track = db_session.scalar(select(TrackModel).where(TrackModel.slug == "ml"))
    assert ml_track is not None
    ml_req = db_session.scalar(
        select(FactModel).where(
            FactModel.track_id == ml_track.id,
            FactModel.key == HARDWARE_REQUIREMENT_KEY,
        )
    )
    assert ml_req is not None
    repo = PostgresFactRepository(db_session)
    repo.transition_fact_status(ml_req.id, FactStatus.VALIDATED)
    repo.transition_fact_status(ml_req.id, FactStatus.APPROVED)
    repo.publish_fact(ml_req.id, change_note="Approved in test")

    # Second run must insert 0 rows and leave the published fact untouched.
    second = seed_provisional_data(db_session)
    assert second.tracks_inserted == 0
    assert second.steps_inserted == 0
    assert second.resources_inserted == 0
    assert second.provisional_facts_inserted == 0

    refreshed = db_session.get(FactModel, ml_req.id)
    assert refreshed is not None
    assert refreshed.status == FactStatus.PUBLISHED.value


def test_rule_engine_with_postgres_repository_lifecycle_and_versioning(db_session) -> None:
    seed_provisional_data(db_session)
    repo = PostgresFactRepository(db_session)
    engine = RuleEngine(repo)

    strong_machine = MachineInventory(
        ram_gb=32,
        storage_gb=500,
        cpu_cores=8,
        has_gpu=True,
        gpu_vram_gb=8,
        os="Windows",
    )

    # Initially all seeded facts are PROPOSED -> zero fabricated verdicts.
    initial_batch = engine.evaluate_all(strong_machine)
    assert initial_batch.results == ()
    assert len(initial_batch.unsupported_tracks) == 6

    # Publish ML requirement v1 through full lifecycle.
    ml_track_row = db_session.scalar(select(TrackModel).where(TrackModel.slug == "ml"))
    assert ml_track_row is not None
    ml_req_v1 = db_session.scalar(
        select(FactModel).where(
            FactModel.track_id == ml_track_row.id,
            FactModel.key == HARDWARE_REQUIREMENT_KEY,
        )
    )
    assert ml_req_v1 is not None

    # Cannot publish directly from PROPOSED.
    with pytest.raises(FactLifecycleError):
        repo.publish_fact(ml_req_v1.id)

    repo.transition_fact_status(ml_req_v1.id, FactStatus.VALIDATED)
    repo.transition_fact_status(ml_req_v1.id, FactStatus.APPROVED)
    ver_1 = repo.publish_fact(ml_req_v1.id, change_note="Initial ML approval")
    assert ver_1.version_no == 1

    # Add an explicitly mapped GPU workaround and publish it.
    wa_fact = FactModel(
        track_id=ml_track_row.id,
        key=WORKAROUND_KEY,
        value={
            "description": "Use free cloud GPUs on Google Colab.",
            "covered_gaps": ["gpu", "vram"],
        },
        status=FactStatus.PROPOSED.value,
        proposed_by="reviewer-test",
    )
    db_session.add(wa_fact)
    db_session.flush()
    repo.transition_fact_status(wa_fact.id, FactStatus.VALIDATED)
    repo.transition_fact_status(wa_fact.id, FactStatus.APPROVED)
    wa_ver = repo.publish_fact(wa_fact.id, change_note="Approve Colab workaround")

    ml_domain_track = repo.get_track_by_slug("ml")
    assert ml_domain_track is not None
    assert ml_domain_track.id == str(ml_track_row.id)

    # 1) Feasible
    r_feasible = engine.evaluate(strong_machine, ml_domain_track)
    assert r_feasible.verdict is Verdict.FEASIBLE
    assert r_feasible.fact_version_ids == (str(ver_1.id),)

    # 2) Feasible with workaround (no GPU, covered by published workaround)
    no_gpu_machine = MachineInventory(
        ram_gb=16,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Linux",
    )
    r_wa = engine.evaluate(no_gpu_machine, ml_domain_track)
    assert r_wa.verdict is Verdict.FEASIBLE_WITH_WORKAROUND
    assert r_wa.fact_version_ids == (str(ver_1.id), str(wa_ver.id))

    # 3) Not feasible locally (RAM gap is not covered by GPU workaround)
    low_ram_machine = MachineInventory(
        ram_gb=8,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Linux",
    )
    r_not_feasible = engine.evaluate(low_ram_machine, ml_domain_track)
    assert r_not_feasible.verdict is Verdict.NOT_FEASIBLE_LOCALLY
    assert r_not_feasible.fact_version_ids == (str(ver_1.id),)

    # 4) Publish v2 -> v1 becomes SUPERSEDED but historical fact_version remains accessible.
    ml_req_v2 = FactModel(
        track_id=ml_track_row.id,
        key=HARDWARE_REQUIREMENT_KEY,
        value={
            "min_ram_gb": 32,
            "min_storage_gb": 100,
            "min_cores": 8,
            "needs_gpu": True,
            "min_vram_gb": 8,
            "allowed_os": ["Windows", "Linux", "macOS"],
        },
        status=FactStatus.PROPOSED.value,
        proposed_by="reviewer-test",
    )
    db_session.add(ml_req_v2)
    db_session.flush()
    repo.transition_fact_status(ml_req_v2.id, FactStatus.VALIDATED)
    repo.transition_fact_status(ml_req_v2.id, FactStatus.APPROVED)
    ver_2 = repo.publish_fact(ml_req_v2.id, change_note="Raise ML minimums")

    assert ver_2.version_no == 2
    assert db_session.get(FactModel, ml_req_v1.id).status == FactStatus.SUPERSEDED.value
    assert repo.get_fact_version(ver_1.id) is not None  # Historical version preserved!

    # Determinism check with v2 active
    run_a = engine.evaluate(strong_machine, ml_domain_track)
    run_b = engine.evaluate(strong_machine, ml_domain_track)
    assert run_a == run_b
    assert run_a.fact_version_ids == (str(ver_2.id),)

    # Verify feasibility_results can store UUID[] fact_version_ids referencing machines & tracks.
    user = UserModel(email=f"student-{uuid.uuid4()}@example.com")
    db_session.add(user)
    db_session.flush()
    machine_row = MachineModel(user_id=user.id, ram_gb=32, storage_gb=500, cpu_cores=8, has_gpu=True, gpu_vram_gb=8, os="Windows")
    db_session.add(machine_row)
    db_session.flush()
    stored = FeasibilityResultModel(
        machine_id=machine_row.id,
        track_id=ml_track_row.id,
        verdict="feasible",
        reasons=list(run_a.reasons),
        fact_version_ids=[uuid.UUID(fid) for fid in run_a.fact_version_ids],
    )
    db_session.add(stored)
    db_session.flush()
    assert stored.fact_version_ids == [ver_2.id]


def test_multi_profile_publication_versioning_supersession_and_workarounds(db_session) -> None:
    track = TrackModel(slug="ml-multi", name="Machine Learning", interest="AI/ML", active=True)
    db_session.add(track)
    db_session.flush()

    repo = PostgresFactRepository(db_session)

    def _publish_req(
        *,
        profile_key: str,
        profile_name: str,
        ram: float,
        needs_gpu: bool,
        vram: float,
    ):
        fact = FactModel(
            track_id=track.id,
            key=HARDWARE_REQUIREMENT_KEY,
            profile_key=profile_key,
            profile_name=profile_name,
            value={
                "min_ram_gb": ram,
                "min_storage_gb": 30,
                "min_cores": 4,
                "needs_gpu": needs_gpu,
                "min_vram_gb": vram,
                "allowed_os": ["Windows", "Linux", "macOS"],
            },
            status=FactStatus.PROPOSED.value,
        )
        db_session.add(fact)
        db_session.flush()
        repo.transition_fact_status(fact.id, FactStatus.VALIDATED)
        repo.transition_fact_status(fact.id, FactStatus.APPROVED)
        ver = repo.publish_fact(fact.id)
        return fact, ver

    # 1. Publish two profiles under one track + one workaround fact.
    basic_v1, basic_ver1 = _publish_req(
        profile_key="basic-ml", profile_name="Basic ML", ram=8, needs_gpu=False, vram=0
    )
    dl_v1, dl_ver1 = _publish_req(
        profile_key="deep-learning", profile_name="Deep Learning", ram=16, needs_gpu=True, vram=8
    )
    wa = FactModel(
        track_id=track.id,
        key=WORKAROUND_KEY,
        value={
            "description": "Use cloud GPU notebooks.",
            "covered_gaps": ["ram", "gpu", "vram"],
            "applies_to_profiles": ["deep-learning"],
        },
        status=FactStatus.PROPOSED.value,
    )
    db_session.add(wa)
    db_session.flush()
    repo.transition_fact_status(wa.id, FactStatus.VALIDATED)
    repo.transition_fact_status(wa.id, FactStatus.APPROVED)
    wa_ver = repo.publish_fact(wa.id)

    assert basic_ver1.version_no == 1
    assert dl_ver1.version_no == 1

    # 2. Update basic-ml -> deep-learning and workaround must NOT be superseded.
    basic_v2, basic_ver2 = _publish_req(
        profile_key="basic-ml", profile_name="Basic ML", ram=12, needs_gpu=False, vram=0
    )
    assert basic_ver2.version_no == 2
    assert db_session.get(FactModel, basic_v1.id).status == FactStatus.SUPERSEDED.value
    assert db_session.get(FactModel, dl_v1.id).status == FactStatus.PUBLISHED.value
    assert db_session.get(FactModel, wa.id).status == FactStatus.PUBLISHED.value

    # 3. Retrieve multiple published profiles with exact version IDs.
    reqs = repo.list_published_requirements(str(track.id))
    assert [r.profile_key for r in reqs] == ["basic-ml", "deep-learning"]
    by_key = {r.profile_key: r for r in reqs}
    assert by_key["basic-ml"].profile_name == "Basic ML"
    assert by_key["basic-ml"].fact_version_id == str(basic_ver2.id)
    assert by_key["basic-ml"].version_no == 2
    assert by_key["deep-learning"].profile_name == "Deep Learning"
    assert by_key["deep-learning"].fact_version_id == str(dl_ver1.id)
    assert by_key["deep-learning"].version_no == 1

    # 4. Backward-compatible wrapper still returns a valid published requirement.
    single = repo.get_published_requirement(str(track.id))
    assert single is not None
    assert single.profile_key == "basic-ml"

    # 5. Workaround preserves applies_to_profiles and RuleEngine evaluates both independently.
    was = repo.get_published_workarounds(str(track.id))
    assert len(was) == 1
    assert was[0].fact_version_id == str(wa_ver.id)
    assert was[0].applies_to_profiles == ("deep-learning",)

    batch = RuleEngine(repo).evaluate_all(
        MachineInventory(ram_gb=12, storage_gb=100, cpu_cores=4, has_gpu=False, os="Linux")
    )
    res_by_profile = {r.profile_key: r for r in batch.results}
    assert res_by_profile["basic-ml"].verdict is Verdict.FEASIBLE
    assert res_by_profile["deep-learning"].verdict is Verdict.FEASIBLE_WITH_WORKAROUND


def test_default_profile_backward_compatibility(db_session) -> None:
    track = TrackModel(slug="web-default", name="Web Dev", interest="Web", active=True)
    db_session.add(track)
    db_session.flush()

    fact = FactModel(
        track_id=track.id,
        key=HARDWARE_REQUIREMENT_KEY,
        value={"min_ram_gb": 4},
        status=FactStatus.PROPOSED.value,
    )
    db_session.add(fact)
    db_session.flush()

    repo = PostgresFactRepository(db_session)
    repo.transition_fact_status(fact.id, FactStatus.VALIDATED)
    repo.transition_fact_status(fact.id, FactStatus.APPROVED)
    ver = repo.publish_fact(fact.id)

    req = repo.get_published_requirement(str(track.id))
    assert req is not None
    assert req.profile_key == "default"
    assert req.profile_name == "Default"
    assert req.fact_version_id == str(ver.id)
    assert req.needs_gpu is None
