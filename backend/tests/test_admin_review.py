"""Unit and PostgreSQL integration tests for Admin Review endpoints and proposal validation."""

from __future__ import annotations

from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user_id
from app.core.config import settings
from app.db import FactModel, FactVersionModel, TrackModel, UserModel, create_db_engine, get_db_session
from app.domain import FactStatus, MachineInventory, RuleEngine, Verdict
from app.main import app
from app.repositories import PostgresFactRepository
from app.repositories.postgres_fact_repository import HARDWARE_REQUIREMENT_KEY, WORKAROUND_KEY
from app.services import validate_fact_proposal

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _dummy_session():
    class _DummySession:
        def get(self, model, pk):
            return None

    yield _DummySession()


# ---------------------------------------------------------------------------
# Unit tests (no database required)
# ---------------------------------------------------------------------------


def test_admin_endpoints_require_dev_user_header() -> None:
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        assert client.get("/api/admin/tracks").status_code == 401
        assert client.get("/api/admin/proposals").status_code == 401
        assert (
            client.post(
                "/api/admin/proposals",
                json={
                    "track_id": str(uuid.uuid4()),
                    "key": "hardware_requirement",
                    "value": {},
                    "source_url": "https://example.org",
                },
            ).status_code
            == 401
        )
        assert client.post(f"/api/admin/proposals/{uuid.uuid4()}/approve").status_code == 401
        assert (
            client.post(
                f"/api/admin/proposals/{uuid.uuid4()}/reject",
                json={"reason": "Invalid"},
            ).status_code
            == 401
        )
    finally:
        app.dependency_overrides.clear()


def test_create_proposal_requires_valid_source_url_and_existing_track() -> None:
    user_id = uuid.uuid4()
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        bad_url = client.post(
            "/api/admin/proposals",
            json={
                "track_id": str(uuid.uuid4()),
                "key": "hardware_requirement",
                "value": {"min_ram_gb": 8},
                "source_url": "not-a-url",
            },
        )
        assert bad_url.status_code == 422

        missing_track = client.post(
            "/api/admin/proposals",
            json={
                "track_id": str(uuid.uuid4()),
                "key": "hardware_requirement",
                "value": {"min_ram_gb": 8},
                "source_url": "https://example.org/docs",
            },
        )
        assert missing_track.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_reject_requires_non_empty_reason() -> None:
    user_id = uuid.uuid4()
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        res = client.post(
            f"/api/admin/proposals/{uuid.uuid4()}/reject",
            json={"reason": "   "},
        )
        assert res.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_validate_fact_proposal_rejects_missing_and_invalid_fields() -> None:
    track = TrackModel(id=uuid.uuid4(), slug="ml", name="ML", interest="AI/ML", active=True)

    missing_fields_fact = FactModel(
        track_id=track.id,
        key=HARDWARE_REQUIREMENT_KEY,
        value={"min_ram_gb": -4, "min_cores": True, "allowed_os": []},
        source_url="ftp://not-http.example.com",
        proposed_by=None,
        status=FactStatus.PROPOSED.value,
    )
    errors = validate_fact_proposal(missing_fields_fact, track)
    assert any("source_url" in e for e in errors)
    assert any("min_ram_gb" in e for e in errors)
    assert any("min_cores" in e for e in errors)
    assert any("allowed_os" in e for e in errors)

    empty_fact = FactModel(
        track_id=track.id,
        key=HARDWARE_REQUIREMENT_KEY,
        value={"min_ram_gb": None, "needs_gpu": None},
        source_url="https://example.org/docs",
        status=FactStatus.PROPOSED.value,
    )
    empty_errors = validate_fact_proposal(empty_fact, track)
    assert any("At least one hardware requirement criterion" in e for e in empty_errors)

    unmapped_wa = FactModel(
        track_id=track.id,
        key=WORKAROUND_KEY,
        value={"description": "Use Colab", "covered_gaps": []},
        proposed_by="seed",
        status=FactStatus.PROPOSED.value,
    )
    wa_errors = validate_fact_proposal(unmapped_wa, track)
    assert any("covered_gaps" in e for e in wa_errors)


# ---------------------------------------------------------------------------
# PostgreSQL integration tests (specpath_test only)
# ---------------------------------------------------------------------------


def _require_test_db_url() -> str:
    url = settings.test_database_url
    if not url:
        pytest.skip("SPECPATH_TEST_DATABASE_URL is not set.")
    if not url.rstrip("/").endswith("/specpath_test"):
        pytest.fail("Safety guard: SPECPATH_TEST_DATABASE_URL must target 'specpath_test'.")
    return url


@pytest.fixture(scope="module")
def migrated_admin_test_engine():
    url = _require_test_db_url()
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture()
def admin_db_session(migrated_admin_test_engine):
    connection = migrated_admin_test_engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()


@pytest.fixture()
def admin_client(admin_db_session):
    def _override():
        yield admin_db_session

    app.dependency_overrides[get_db_session] = _override
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_admin_review_approval_rejection_version_history_and_rule_engine_visibility(
    admin_client, admin_db_session
) -> None:
    reviewer = UserModel(email=f"reviewer-{uuid.uuid4()}@example.com")
    track = TrackModel(
        slug="ml",
        name="Machine Learning / Deep Learning",
        interest="AI/ML",
        alternatives=["Google Colab"],
        active=True,
    )
    admin_db_session.add_all([reviewer, track])
    admin_db_session.flush()
    headers = {"X-User-Id": str(reviewer.id)}

    # Empty state: 0 proposals
    empty_res = admin_client.get("/api/admin/proposals", headers=headers)
    assert empty_res.status_code == 200
    assert empty_res.json() == []

    # 1) Invalid proposal cannot be approved/published
    invalid_fact = FactModel(
        track_id=track.id,
        key=HARDWARE_REQUIREMENT_KEY,
        value={"min_ram_gb": -8, "allowed_os": ["Windows"]},
        source_url="https://example.org/ml-reqs",
        status=FactStatus.PROPOSED.value,
    )
    # 2) Valid proposal v1
    valid_v1 = FactModel(
        track_id=track.id,
        key=HARDWARE_REQUIREMENT_KEY,
        value={
            "min_ram_gb": 16,
            "min_storage_gb": 50,
            "min_cores": 4,
            "needs_gpu": True,
            "min_vram_gb": 6,
            "allowed_os": ["Windows", "Linux", "macOS"],
        },
        source_url="https://pytorch.org/get-started/locally/",
        proposed_by="ai-pipeline",
        status=FactStatus.PROPOSED.value,
    )
    # 3) Proposal to reject
    rejected_fact = FactModel(
        track_id=track.id,
        key=WORKAROUND_KEY,
        value={"description": "Unverified workaround", "covered_gaps": ["gpu"]},
        source_url="https://example.org/unverified",
        status=FactStatus.PROPOSED.value,
    )
    admin_db_session.add_all([invalid_fact, valid_v1, rejected_fact])
    admin_db_session.flush()

    # Invalid proposal fails 422 and stays unpublished
    bad_approve = admin_client.post(f"/api/admin/proposals/{invalid_fact.id}/approve", headers=headers)
    assert bad_approve.status_code == 422
    assert admin_db_session.get(FactModel, invalid_fact.id).status == FactStatus.PROPOSED.value

    # Reject proposal with reason -> stays invisible to RuleEngine
    rej_res = admin_client.post(
        f"/api/admin/proposals/{rejected_fact.id}/reject",
        headers=headers,
        json={"reason": "Source is not authoritative."},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["proposal"]["status"] == "rejected"
    assert rej_res.json()["proposal"]["rejection_reason"] == "Source is not authoritative."

    # Before valid_v1 is approved, RuleEngine sees 0 published facts
    repo = PostgresFactRepository(admin_db_session)
    engine = RuleEngine(repo)
    machine = MachineInventory(
        ram_gb=16,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Linux",
    )
    assert engine.evaluate_all(machine).results == ()

    # Approve valid_v1 -> becomes published v1 and visible to RuleEngine
    app_v1 = admin_client.post(
        f"/api/admin/proposals/{valid_v1.id}/approve",
        headers=headers,
        json={"change_note": "Approved initial ML requirements"},
    )
    assert app_v1.status_code == 200
    body_v1 = app_v1.json()
    assert body_v1["proposal"]["status"] == "published"
    assert body_v1["version_no"] == 1
    v1_version_id = body_v1["fact_version_id"]

    batch = engine.evaluate_all(machine)
    assert len(batch.results) == 1
    assert batch.results[0].verdict is Verdict.NOT_FEASIBLE_LOCALLY  # Rejected workaround not used!
    assert batch.results[0].fact_version_ids == (v1_version_id,)

    # Approve valid_v2 -> supersedes v1, creates immutable v2
    valid_v2 = FactModel(
        track_id=track.id,
        key=HARDWARE_REQUIREMENT_KEY,
        value={
            "min_ram_gb": 16,
            "min_storage_gb": 50,
            "min_cores": 4,
            "needs_gpu": False,
            "min_vram_gb": 0,
            "allowed_os": ["Windows", "Linux", "macOS"],
        },
        source_url="https://pytorch.org/get-started/locally/",
        proposed_by="reviewer",
        status=FactStatus.PROPOSED.value,
    )
    admin_db_session.add(valid_v2)
    admin_db_session.flush()

    app_v2 = admin_client.post(
        f"/api/admin/proposals/{valid_v2.id}/approve",
        headers=headers,
        json={"change_note": "CPU-only ML allowed"},
    )
    assert app_v2.status_code == 200
    assert app_v2.json()["version_no"] == 2
    assert admin_db_session.get(FactModel, valid_v1.id).status == FactStatus.SUPERSEDED.value

    versions = admin_db_session.scalars(
        select(FactVersionModel).order_by(FactVersionModel.version_no.asc())
    ).all()
    assert [v.version_no for v in versions] == [1, 2]
    assert engine.evaluate_all(machine).results[0].verdict is Verdict.FEASIBLE


def test_track_initialization_and_proposal_submission_stay_proposed_and_invisible_to_rule_engine(
    admin_client, admin_db_session
) -> None:
    proposer = UserModel(email=f"proposer-{uuid.uuid4()}@example.com")
    admin_db_session.add(proposer)
    admin_db_session.flush()
    headers = {"X-User-Id": str(proposer.id)}

    # GET /api/admin/tracks initializes the 6 SRS/SDD tracks idempotently with 0 facts created.
    tracks_res = admin_client.get("/api/admin/tracks", headers=headers)
    assert tracks_res.status_code == 200
    tracks = tracks_res.json()
    assert len(tracks) == 6
    assert admin_client.get("/api/admin/proposals", headers=headers).json() == []

    web_track = next(t for t in tracks if t["slug"] == "web")
    create_res = admin_client.post(
        "/api/admin/proposals",
        headers=headers,
        json={
            "track_id": web_track["id"],
            "key": "hardware_requirement",
            "value": {
                "min_ram_gb": 4,
                "min_storage_gb": 20,
                "min_cores": 2,
                "needs_gpu": False,
                "min_vram_gb": 0,
                "allowed_os": ["Windows", "Linux", "macOS"],
            },
            "source_url": "https://developer.mozilla.org/en-US/docs/Learn",
            "proposed_by": "manual-submission",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["status"] == "proposed"
    assert created["version_no"] is None

    # Appears in Admin Review queue
    queue = admin_client.get("/api/admin/proposals", headers=headers).json()
    assert len(queue) == 1
    assert queue[0]["id"] == created["id"]
    assert queue[0]["status"] == "proposed"

    # Must remain invisible to RuleEngine until explicitly approved
    engine = RuleEngine(PostgresFactRepository(admin_db_session))
    machine = MachineInventory(
        ram_gb=8,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=False,
        os="Windows",
    )
    batch_before = engine.evaluate_all(machine)
    assert batch_before.results == ()
    assert len(batch_before.unsupported_tracks) == 6

    # Explicit approval publishes it and makes it visible to RuleEngine
    approve_res = admin_client.post(
        f"/api/admin/proposals/{created['id']}/approve",
        headers=headers,
        json={"change_note": "Approved after manual submission"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["proposal"]["status"] == "published"

    batch_after = engine.evaluate_all(machine)
    assert len(batch_after.results) == 1
    assert batch_after.results[0].verdict is Verdict.FEASIBLE


def test_multi_profile_proposals_nullable_fields_and_scoped_workarounds(
    admin_client, admin_db_session
) -> None:
    reviewer = UserModel(email=f"reviewer-multi-{uuid.uuid4()}@example.com")
    ml_track = TrackModel(
        slug="ml",
        name="Machine Learning / Deep Learning",
        interest="AI/ML",
        active=True,
    )
    admin_db_session.add_all([reviewer, ml_track])
    admin_db_session.flush()
    headers = {"X-User-Id": str(reviewer.id)}

    # 1. Invalid profile_key or empty profile_name rejected at submission (422)
    bad_slug = admin_client.post(
        "/api/admin/proposals",
        headers=headers,
        json={
            "track_id": str(ml_track.id),
            "key": "hardware_requirement",
            "profile_key": "!!!",
            "profile_name": "Invalid",
            "value": {"min_ram_gb": 8},
            "source_url": "https://example.org/ml",
        },
    )
    assert bad_slug.status_code == 422

    bad_name = admin_client.post(
        "/api/admin/proposals",
        headers=headers,
        json={
            "track_id": str(ml_track.id),
            "key": "hardware_requirement",
            "profile_key": "basic-ml",
            "profile_name": "   ",
            "value": {"min_ram_gb": 8},
            "source_url": "https://example.org/ml",
        },
    )
    assert bad_name.status_code == 422

    # 2. Default profile backward compatibility (profile fields omitted)
    default_res = admin_client.post(
        "/api/admin/proposals",
        headers=headers,
        json={
            "track_id": str(ml_track.id),
            "key": "hardware_requirement",
            "value": {"min_ram_gb": 4, "needs_gpu": None},
            "source_url": "https://example.org/default",
        },
    )
    assert default_res.status_code == 201
    assert default_res.json()["profile_key"] == "default"
    assert default_res.json()["profile_name"] == "Default"
    assert default_res.json()["value"]["needs_gpu"] is None

    # 3. Create two distinct profiles under one track (one with undocumented fields & needs_gpu=True, min_vram_gb=None)
    basic_res = admin_client.post(
        "/api/admin/proposals",
        headers=headers,
        json={
            "track_id": str(ml_track.id),
            "key": "hardware_requirement",
            "profile_key": "Basic ML",
            "profile_name": "Basic ML",
            "value": {"min_ram_gb": 8, "needs_gpu": None, "allowed_os": ["Windows", "Linux"]},
            "source_url": "https://scikit-learn.org/stable/install.html",
        },
    )
    assert basic_res.status_code == 201
    assert basic_res.json()["profile_key"] == "basic-ml"

    dl_res = admin_client.post(
        "/api/admin/proposals",
        headers=headers,
        json={
            "track_id": str(ml_track.id),
            "key": "hardware_requirement",
            "profile_key": "deep_learning",
            "profile_name": "Deep Learning",
            "value": {"min_ram_gb": 16, "needs_gpu": True, "min_vram_gb": None},
            "source_url": "https://pytorch.org/get-started/locally/",
        },
    )
    assert dl_res.status_code == 201
    assert dl_res.json()["profile_key"] == "deep-learning"

    # 4. Profile-specific workaround validation (invalid profile slug rejected; valid accepted)
    bad_wa = admin_client.post(
        "/api/admin/proposals",
        headers=headers,
        json={
            "track_id": str(ml_track.id),
            "key": "workaround",
            "value": {
                "description": "Use Colab",
                "covered_gaps": ["gpu"],
                "applies_to_profiles": ["!!!"],
            },
            "source_url": "https://colab.research.google.com/",
        },
    )
    assert bad_wa.status_code == 422

    good_wa = admin_client.post(
        "/api/admin/proposals",
        headers=headers,
        json={
            "track_id": str(ml_track.id),
            "key": "workaround",
            "value": {
                "description": "Use Google Colab GPU.",
                "covered_gaps": ["ram", "gpu"],
                "applies_to_profiles": ["Deep Learning"],
            },
            "source_url": "https://colab.research.google.com/",
        },
    )
    assert good_wa.status_code == 201
    assert good_wa.json()["value"]["applies_to_profiles"] == ["deep-learning"]

    # 5. Approve & publish both profiles + workaround; verify profile identity & needs_gpu=None preserved
    for pid in (basic_res.json()["id"], dl_res.json()["id"], good_wa.json()["id"]):
        app_res = admin_client.post(f"/api/admin/proposals/{pid}/approve", headers=headers)
        assert app_res.status_code == 200
        assert app_res.json()["proposal"]["status"] == "published"

    repo = PostgresFactRepository(admin_db_session)
    published = repo.list_published_requirements(str(ml_track.id))
    by_key = {r.profile_key: r for r in published}
    assert set(by_key.keys()) == {"basic-ml", "deep-learning"}
    assert by_key["basic-ml"].needs_gpu is None
    assert by_key["deep-learning"].needs_gpu is True
    assert by_key["deep-learning"].min_vram_gb is None

    batch = RuleEngine(repo).evaluate_all(
        MachineInventory(ram_gb=8, has_gpu=False, os="Windows")
    )
    res_by_profile = {r.profile_key: r for r in batch.results}
    assert res_by_profile["basic-ml"].verdict is Verdict.FEASIBLE
    assert res_by_profile["deep-learning"].verdict is Verdict.FEASIBLE_WITH_WORKAROUND
