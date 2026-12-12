"""Unit and PostgreSQL integration tests for Roadmap endpoints, ordering, and workaround Step 0."""

from __future__ import annotations

from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user_id
from app.core.config import settings
from app.db import (
    FactModel,
    FeasibilityResultModel,
    LearnerProfileModel,
    MachineModel,
    ResourceModel,
    ResourceRatingModel,
    RoadmapStepModel,
    TrackModel,
    UserModel,
    create_db_engine,
    get_db_session,
)
from app.db.seed import seed_roadmaps_only
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _dummy_session():
    class _DummySession:
        def get(self, model, pk):
            return None

    yield _DummySession()


def test_roadmap_endpoint_requires_user_header() -> None:
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        assert client.get("/api/tracks/web/roadmap").status_code == 401
        assert (
            client.post(f"/api/resources/{uuid.uuid4()}/ratings", json={"score": 5}).status_code
            == 401
        )
    finally:
        app.dependency_overrides.clear()


def test_rating_rejects_invalid_scores_and_missing_resource() -> None:
    user_id = uuid.uuid4()
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        rid = str(uuid.uuid4())
        assert (
            client.post(f"/api/resources/{rid}/ratings", json={"score": 0}).status_code == 422
        )
        assert (
            client.post(f"/api/resources/{rid}/ratings", json={"score": 6}).status_code == 422
        )
        assert (
            client.post(f"/api/resources/{rid}/ratings", json={"score": 4}).status_code == 404
        )
    finally:
        app.dependency_overrides.clear()


def _require_test_db_url() -> str:
    url = settings.test_database_url
    if not url:
        pytest.skip("SPECPATH_TEST_DATABASE_URL is not set.")
    if not url.rstrip("/").endswith("/specpath_test"):
        pytest.fail("Safety guard: SPECPATH_TEST_DATABASE_URL must target 'specpath_test'.")
    return url


@pytest.fixture(scope="module")
def migrated_roadmap_test_engine():
    url = _require_test_db_url()
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture()
def roadmap_db_session(migrated_roadmap_test_engine):
    connection = migrated_roadmap_test_engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()


@pytest.fixture()
def roadmap_client(roadmap_db_session):
    def _override():
        yield roadmap_db_session

    app.dependency_overrides[get_db_session] = _override
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_seed_roadmaps_only_populates_steps_and_resources_without_facts(
    roadmap_db_session,
) -> None:
    steps_1, res_1 = seed_roadmaps_only(roadmap_db_session)
    assert steps_1 == 17
    assert res_1 == 23
    assert roadmap_db_session.scalar(select(func.count(FactModel.id))) == 0

    # Idempotent on second run
    steps_2, res_2 = seed_roadmaps_only(roadmap_db_session)
    assert steps_2 == 0
    assert res_2 == 0


def test_roadmap_ordered_steps_active_resources_free_first_workaround_and_ownership(
    roadmap_client, roadmap_db_session
) -> None:
    owner = UserModel(email=f"owner-{uuid.uuid4()}@example.com")
    other = UserModel(email=f"other-{uuid.uuid4()}@example.com")
    track = TrackModel(slug="ml", name="Machine Learning / Deep Learning", interest="AI/ML")
    empty_track = TrackModel(slug="empty-track", name="Empty Track", interest="Other")
    roadmap_db_session.add_all([owner, other, track, empty_track])
    roadmap_db_session.flush()

    # Zero-budget learner profile -> free-first ordering
    roadmap_db_session.add(
        LearnerProfileModel(
            user_id=owner.id,
            interests=["AI/ML"],
            skills=[],
            budget_usd=0,
            hours_per_week=10,
        )
    )

    # Out-of-order insertion to verify ascending position sorting
    step2 = RoadmapStepModel(track_id=track.id, position=2, title="ML Basics")
    step1 = RoadmapStepModel(track_id=track.id, position=1, title="Python & NumPy")
    roadmap_db_session.add_all([step2, step1])
    roadmap_db_session.flush()

    paid_high = ResourceModel(
        step_id=step2.id,
        title="Paid Course",
        url="https://example.org/paid",
        is_free=False,
        default_rating=4.9,
        status="active",
    )
    free_lower = ResourceModel(
        step_id=step2.id,
        title="Free Course",
        url="https://example.org/free",
        is_free=True,
        default_rating=4.5,
        status="active",
    )
    outdated_res = ResourceModel(
        step_id=step2.id,
        title="Outdated Course",
        url="https://example.org/old",
        is_free=True,
        default_rating=5.0,
        status="outdated",
    )
    roadmap_db_session.add_all([paid_high, free_lower, outdated_res])

    machine = MachineModel(user_id=owner.id, ram_gb=16, storage_gb=100, cpu_cores=4, os="Linux")
    roadmap_db_session.add(machine)
    roadmap_db_session.flush()

    res_row = FeasibilityResultModel(
        machine_id=machine.id,
        track_id=track.id,
        verdict="feasible_with_workaround",
        reasons=["A dedicated GPU is required."],
        workaround={"workarounds": ["Use Google Colab cloud GPU."], "alternatives": []},
        fact_version_ids=[],
    )
    roadmap_db_session.add(res_row)
    roadmap_db_session.flush()

    headers = {"X-User-Id": str(owner.id)}

    # Lookup by slug with machine_id
    r_slug = roadmap_client.get(
        f"/api/tracks/ml/roadmap?machine_id={machine.id}", headers=headers
    )
    assert r_slug.status_code == 200
    body = r_slug.json()
    assert body["content_available"] is True
    assert body["verdict"] == "Feasible with workaround"
    assert body["workaround_steps"] == ["Use Google Colab cloud GPU."]
    assert [s["position"] for s in body["steps"]] == [1, 2]
    assert [s["title"] for s in body["steps"]] == ["Python & NumPy", "ML Basics"]

    # Outdated resource excluded; Free resource appears before higher-rated Paid resource
    step2_res = body["steps"][1]["resources"]
    assert [r["title"] for r in step2_res] == ["Free Course", "Paid Course"]

    # Lookup by UUID works identically
    r_uuid = roadmap_client.get(
        f"/api/tracks/{track.id}/roadmap?result_id={res_row.id}", headers=headers
    )
    assert r_uuid.status_code == 200
    assert r_uuid.json()["track_slug"] == "ml"

    # Ownership check blocks other users (403)
    forbidden = roadmap_client.get(
        f"/api/tracks/ml/roadmap?machine_id={machine.id}",
        headers={"X-User-Id": str(other.id)},
    )
    assert forbidden.status_code == 403

    # Empty content returns content_available=False (never fabricates steps)
    empty_res = roadmap_client.get("/api/tracks/empty-track/roadmap", headers=headers)
    assert empty_res.status_code == 200
    assert empty_res.json()["content_available"] is False
    assert empty_res.json()["steps"] == []

    # Unknown track returns 404
    assert roadmap_client.get("/api/tracks/does-not-exist/roadmap", headers=headers).status_code == 404


def test_submit_and_update_resource_rating_enforces_one_per_user_and_updates_ranking(
    roadmap_client, roadmap_db_session
) -> None:
    learner_a = UserModel(email=f"learner-a-{uuid.uuid4()}@example.com")
    learner_b = UserModel(email=f"learner-b-{uuid.uuid4()}@example.com")
    track = TrackModel(slug="web", name="Web Development", interest="Web")
    roadmap_db_session.add_all([learner_a, learner_b, track])
    roadmap_db_session.flush()

    step = RoadmapStepModel(track_id=track.id, position=1, title="Learn HTML & CSS")
    roadmap_db_session.add(step)
    roadmap_db_session.flush()

    res_a = ResourceModel(
        step_id=step.id,
        title="Resource A",
        url="https://example.org/a",
        is_free=True,
        default_rating=4.8,
        status="active",
    )
    res_b = ResourceModel(
        step_id=step.id,
        title="Resource B",
        url="https://example.org/b",
        is_free=True,
        default_rating=4.5,
        status="active",
    )
    res_paid = ResourceModel(
        step_id=step.id,
        title="Paid Resource C",
        url="https://example.org/c",
        is_free=False,
        default_rating=4.9,
        status="active",
    )
    res_inactive = ResourceModel(
        step_id=step.id,
        title="Outdated Resource",
        url="https://example.org/old",
        is_free=True,
        default_rating=4.0,
        status="outdated",
    )
    roadmap_db_session.add_all([res_a, res_b, res_paid, res_inactive])
    roadmap_db_session.flush()

    headers_a = {"X-User-Id": str(learner_a.id)}
    headers_b = {"X-User-Id": str(learner_b.id)}

    # Inactive resource cannot be rated -> 404
    assert (
        roadmap_client.post(
            f"/api/resources/{res_inactive.id}/ratings",
            headers=headers_a,
            json={"score": 5},
        ).status_code
        == 404
    )

    # Learner A rates Resource B = 5 -> score = (4.5 + 5.0) / 2 = 4.75
    r1 = roadmap_client.post(
        f"/api/resources/{res_b.id}/ratings",
        headers=headers_a,
        json={"score": 5},
    )
    assert r1.status_code == 200
    assert r1.json()["score"] == 5

    # Learner A updates Resource A = 1 -> score = (4.8 + 1.0) / 2 = 2.9
    r2 = roadmap_client.post(
        f"/api/resources/{res_a.id}/ratings",
        headers=headers_a,
        json={"score": 1},
    )
    assert r2.status_code == 200

    # Learner A updates Resource A to 2 (must update existing row, not insert a second row)
    r3 = roadmap_client.post(
        f"/api/resources/{res_a.id}/ratings",
        headers=headers_a,
        json={"score": 2},
    )
    assert r3.status_code == 200
    assert r3.json()["id"] == r2.json()["id"]

    row_count = roadmap_db_session.scalar(
        select(func.count(ResourceRatingModel.id)).where(
            ResourceRatingModel.user_id == learner_a.id,
            ResourceRatingModel.resource_id == res_a.id,
        )
    )
    assert row_count == 1

    # Roadmap reflects updated aggregate ranking (Paid C 4.9 > B 4.75 > A 3.4) and learner A's user_rating
    rm_a = roadmap_client.get("/api/tracks/web/roadmap", headers=headers_a).json()
    items_a = rm_a["steps"][0]["resources"]
    assert [i["title"] for i in items_a] == ["Paid Resource C", "Resource B", "Resource A"]
    by_title_a = {i["title"]: i for i in items_a}
    assert by_title_a["Resource A"]["user_rating"] == 2
    assert by_title_a["Resource A"]["rating_count"] == 1
    assert by_title_a["Resource A"]["score"] == 3.4
    assert by_title_a["Resource B"]["user_rating"] == 5
    assert by_title_a["Paid Resource C"]["user_rating"] is None

    # Zero-budget learner B still gets free-first ordering (B 4.75 > A 3.4 > Paid C 4.9)
    roadmap_db_session.add(
        LearnerProfileModel(
            user_id=learner_b.id,
            interests=["Web"],
            skills=[],
            budget_usd=0,
            hours_per_week=5,
        )
    )
    roadmap_db_session.flush()
    rm_b = roadmap_client.get("/api/tracks/web/roadmap", headers=headers_b).json()
    items_b = rm_b["steps"][0]["resources"]
    assert [i["title"] for i in items_b] == ["Resource B", "Resource A", "Paid Resource C"]
    assert items_b[0]["user_rating"] is None
    assert items_b[0]["rating_count"] == 1
