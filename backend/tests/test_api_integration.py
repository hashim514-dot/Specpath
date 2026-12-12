"""PostgreSQL integration tests for all four Phase 4 learner & assessment APIs.

Runs ONLY against the dedicated 'specpath_test' database (never specpath_dev).
Skips cleanly if SPECPATH_TEST_DATABASE_URL is not configured.
"""

from __future__ import annotations

from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import (
    FactModel,
    FeasibilityResultModel,
    TrackModel,
    UserModel,
    create_db_engine,
    get_db_session,
)
from app.db.seed import seed_provisional_data
from app.domain import FactStatus
from app.main import app
from app.repositories import PostgresFactRepository
from app.repositories.postgres_fact_repository import (
    HARDWARE_REQUIREMENT_KEY,
    WORKAROUND_KEY,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _require_test_db_url() -> str:
    url = settings.test_database_url
    if not url:
        pytest.skip(
            "SPECPATH_TEST_DATABASE_URL is not set. Configure backend/.env to run API integration tests."
        )
    if not url.rstrip("/").endswith("/specpath_test"):
        pytest.fail(
            "Safety guard: SPECPATH_TEST_DATABASE_URL must target the 'specpath_test' database."
        )
    return url


@pytest.fixture(scope="module")
def migrated_api_test_engine():
    url = _require_test_db_url()
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture()
def api_db_session(migrated_api_test_engine):
    """Isolate each test in a rolled-back outer transaction with SAVEPOINT commits."""
    connection = migrated_api_test_engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()


@pytest.fixture()
def api_client(api_db_session):
    def _override_session():
        yield api_db_session

    app.dependency_overrides[get_db_session] = _override_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _create_user(session: Session) -> UserModel:
    user = UserModel(email=f"learner-{uuid.uuid4()}@example.com")
    session.add(user)
    session.flush()
    return user


def test_post_machines_preserves_nulls_and_detection_source(api_client, api_db_session) -> None:
    user = _create_user(api_db_session)

    res = api_client.post(
        "/api/machines",
        headers={"X-User-Id": str(user.id)},
        json={
            "cpu_model": "Intel Core i5-8250U",
            "ram_gb": 8,
            "os": "Windows",
            "user_edited": True,
            "detected_raw": {
                "source": "browser_navigator",
                "deviceMemory": 8,
                "hardwareConcurrency": 4,
            },
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["user_id"] == str(user.id)
    assert body["ram_gb"] == 8.0
    assert body["cpu_model"] == "Intel Core i5-8250U"
    assert body["gpu_model"] is None
    assert body["has_gpu"] is None
    assert body["gpu_vram_gb"] is None
    assert body["storage_gb"] is None
    assert body["user_edited"] is True
    assert body["detected_raw"]["source"] == "browser_navigator"


def test_put_profile_creates_and_updates_single_learner_profile(
    api_client, api_db_session
) -> None:
    user = _create_user(api_db_session)
    headers = {"X-User-Id": str(user.id)}

    created = api_client.put(
        "/api/profile",
        headers=headers,
        json={
            "interests": ["Web", "AI/ML"],
            "skills": ["Python", "HTML"],
            "budget_usd": 50,
            "hours_per_week": 10,
        },
    )
    assert created.status_code == 200
    body1 = created.json()
    assert body1["interests"] == ["Web", "AI/ML"]
    assert body1["budget_usd"] == 50.0

    updated = api_client.put(
        "/api/profile",
        headers=headers,
        json={
            "interests": ["Data"],
            "skills": ["SQL"],
            "budget_usd": 0,
            "hours_per_week": 15,
        },
    )
    assert updated.status_code == 200
    body2 = updated.json()
    assert body2["id"] == body1["id"]
    assert body2["interests"] == ["Data"]
    assert body2["skills"] == ["SQL"]
    assert body2["budget_usd"] == 0.0
    assert body2["hours_per_week"] == 15.0


def test_assessments_use_only_published_facts_persist_versions_and_are_deterministic(
    api_client, api_db_session
) -> None:
    seed_provisional_data(api_db_session)
    owner = _create_user(api_db_session)
    other_user = _create_user(api_db_session)
    headers = {"X-User-Id": str(owner.id)}

    m_res = api_client.post(
        "/api/machines",
        headers=headers,
        json={
            "ram_gb": 16,
            "storage_gb": 100,
            "cpu_cores": 4,
            "has_gpu": False,
            "os": "Linux",
            "user_edited": False,
        },
    )
    assert m_res.status_code == 201
    machine_id = m_res.json()["id"]

    # Before any facts are published, all 6 seeded tracks are unsupported (zero fabricated verdicts).
    a0 = api_client.post("/api/assessments", headers=headers, json={"machine_id": machine_id})
    assert a0.status_code == 201
    assert a0.json()["results"] == []
    assert len(a0.json()["unsupported_tracks"]) == 6

    # GET /api/assessments/{machine_id} also returns 200 with empty results + unsupported_tracks (not 404).
    g0 = api_client.get(f"/api/assessments/{machine_id}", headers=headers)
    assert g0.status_code == 200
    assert g0.json()["results"] == []
    assert len(g0.json()["unsupported_tracks"]) == 6

    # Publish Web requirement, ML requirement + GPU workaround, and Games requirement.
    repo = PostgresFactRepository(api_db_session)
    published_versions: dict[str, uuid.UUID] = {}
    for slug in ("web", "ml", "games"):
        track_row = api_db_session.scalar(select(TrackModel).where(TrackModel.slug == slug))
        assert track_row is not None
        req_fact = api_db_session.scalar(
            select(FactModel).where(
                FactModel.track_id == track_row.id,
                FactModel.key == HARDWARE_REQUIREMENT_KEY,
            )
        )
        assert req_fact is not None
        repo.transition_fact_status(req_fact.id, FactStatus.VALIDATED)
        repo.transition_fact_status(req_fact.id, FactStatus.APPROVED)
        ver = repo.publish_fact(req_fact.id, change_note=f"Publish {slug} v1")
        published_versions[slug] = ver.id

    ml_track = api_db_session.scalar(select(TrackModel).where(TrackModel.slug == "ml"))
    assert ml_track is not None
    ml_wa = FactModel(
        track_id=ml_track.id,
        key=WORKAROUND_KEY,
        value={"description": "Use Google Colab cloud GPU.", "covered_gaps": ["gpu", "vram"]},
        status=FactStatus.PROPOSED.value,
        proposed_by="test",
    )
    api_db_session.add(ml_wa)
    api_db_session.flush()
    repo.transition_fact_status(ml_wa.id, FactStatus.VALIDATED)
    repo.transition_fact_status(ml_wa.id, FactStatus.APPROVED)
    ml_wa_ver = repo.publish_fact(ml_wa.id, change_note="Approve Colab workaround")

    # Run assessment twice to verify determinism & persistence.
    a1 = api_client.post("/api/assessments", headers=headers, json={"machine_id": machine_id})
    assert a1.status_code == 201
    body1 = a1.json()
    by_slug = {item["track_slug"]: item for item in body1["results"]}

    assert set(by_slug.keys()) == {"web", "ml", "games"}
    assert len(body1["unsupported_tracks"]) == 3

    assert by_slug["web"]["verdict"] == "Feasible"
    assert by_slug["web"]["fact_version_ids"] == [str(published_versions["web"])]

    assert by_slug["ml"]["verdict"] == "Feasible with workaround"
    assert by_slug["ml"]["workarounds"] == ["Use Google Colab cloud GPU."]
    assert by_slug["ml"]["fact_version_ids"] == [
        str(published_versions["ml"]),
        str(ml_wa_ver.id),
    ]

    assert by_slug["games"]["verdict"] == "Not feasible locally"
    assert by_slug["games"]["fact_version_ids"] == [str(published_versions["games"])]

    db_rows = api_db_session.scalars(
        select(FeasibilityResultModel).where(
            FeasibilityResultModel.machine_id == uuid.UUID(machine_id)
        )
    ).all()
    assert {r.verdict for r in db_rows} == {
        "feasible",
        "feasible_with_workaround",
        "not_feasible_locally",
    }

    a2 = api_client.post("/api/assessments", headers=headers, json={"machine_id": machine_id})
    assert a2.status_code == 201
    by_slug_2 = {item["track_slug"]: item for item in a2.json()["results"]}
    for slug in ("web", "ml", "games"):
        assert by_slug_2[slug]["verdict"] == by_slug[slug]["verdict"]
        assert by_slug_2[slug]["reasons"] == by_slug[slug]["reasons"]
        assert by_slug_2[slug]["fact_version_ids"] == by_slug[slug]["fact_version_ids"]

    fetched = api_client.get(f"/api/assessments/{machine_id}", headers=headers)
    assert fetched.status_code == 200
    assert {r["track_slug"] for r in fetched.json()["results"]} == {"web", "ml", "games"}

    single_id = by_slug_2["ml"]["id"]
    fetched_single = api_client.get(f"/api/assessments/{single_id}", headers=headers)
    assert fetched_single.status_code == 200
    assert len(fetched_single.json()["results"]) == 1
    assert fetched_single.json()["results"][0]["verdict"] == "Feasible with workaround"

    forbidden = api_client.get(
        f"/api/assessments/{machine_id}",
        headers={"X-User-Id": str(other_user.id)},
    )
    assert forbidden.status_code == 403

    incomplete_m = api_client.post(
        "/api/machines",
        headers=headers,
        json={"os": "Windows"},
    )
    assert incomplete_m.status_code == 201
    incomplete_a = api_client.post(
        "/api/assessments",
        headers=headers,
        json={"machine_id": incomplete_m.json()["id"]},
    )
    assert incomplete_a.status_code == 201
    inc_body = incomplete_a.json()
    assert inc_body["results"] == []
    assert len(inc_body["incomplete_tracks"]) > 0
    assert "ram_gb" in inc_body["missing_fields"]
    assert "storage_gb" in inc_body["missing_fields"]
    assert inc_body["message"]


def test_multi_profile_assessment_persistence_retrieval_and_no_device_isolation(
    api_client, api_db_session
) -> None:
    user = UserModel(email=f"multi-assess-{uuid.uuid4()}@example.com")
    ml = TrackModel(
        slug="ml",
        name="Machine Learning / Deep Learning",
        interest="AI/ML",
        alternatives=["Data Analysis"],
        active=True,
    )
    web = TrackModel(slug="web", name="Web Development", interest="Web", active=True)
    api_db_session.add_all([user, ml, web])
    api_db_session.flush()

    repo = PostgresFactRepository(api_db_session)

    def _pub(track_id, *, profile_key: str, profile_name: str, value: dict):
        fact = FactModel(
            track_id=track_id,
            key=HARDWARE_REQUIREMENT_KEY,
            profile_key=profile_key,
            profile_name=profile_name,
            value=value,
            source_url="https://example.org/spec",
            status=FactStatus.PROPOSED.value,
        )
        api_db_session.add(fact)
        api_db_session.flush()
        repo.transition_fact_status(fact.id, FactStatus.VALIDATED)
        repo.transition_fact_status(fact.id, FactStatus.APPROVED)
        return repo.publish_fact(fact.id)

    v_basic = _pub(
        ml.id,
        profile_key="basic-ml",
        profile_name="Basic ML",
        value={"min_ram_gb": 8, "min_storage_gb": 20, "needs_gpu": False},
    )
    v_dl = _pub(
        ml.id,
        profile_key="deep-learning",
        profile_name="Deep Learning",
        value={"min_ram_gb": 16, "min_storage_gb": 50, "needs_gpu": True, "min_vram_gb": 6},
    )
    # Default-profile compatibility on Web track
    v_web = _pub(
        web.id,
        profile_key="default",
        profile_name="Default",
        value={"min_ram_gb": 4},
    )
    api_db_session.commit()

    headers = {"X-User-Id": str(user.id)}
    m_resp = api_client.post(
        "/api/machines",
        headers=headers,
        json={"ram_gb": 8, "storage_gb": 60, "cpu_cores": 4, "has_gpu": False, "os": "Windows 11"},
    )
    assert m_resp.status_code == 201
    machine_id = m_resp.json()["id"]

    a_resp = api_client.post("/api/assessments", headers=headers, json={"machine_id": machine_id})
    assert a_resp.status_code == 201
    results = a_resp.json()["results"]
    assert len(results) == 3

    by_key = {(r["track_slug"], r["profile_key"]): r for r in results}
    assert by_key[("ml", "basic-ml")]["profile_name"] == "Basic ML"
    assert by_key[("ml", "basic-ml")]["verdict"] == "Feasible"
    assert by_key[("ml", "basic-ml")]["fact_version_ids"] == [str(v_basic.id)]

    assert by_key[("ml", "deep-learning")]["profile_name"] == "Deep Learning"
    assert by_key[("ml", "deep-learning")]["verdict"] == "Not feasible locally"
    assert by_key[("ml", "deep-learning")]["fact_version_ids"] == [str(v_dl.id)]

    assert by_key[("web", "default")]["profile_name"] == "Default"
    assert by_key[("web", "default")]["verdict"] == "Feasible"
    assert by_key[("web", "default")]["fact_version_ids"] == [str(v_web.id)]

    # Retrieval returns both ML profiles and Web default profile without overwriting.
    g_resp = api_client.get(f"/api/assessments/{machine_id}", headers=headers)
    assert g_resp.status_code == 200
    g_by_key = {(r["track_slug"], r["profile_key"]): r for r in g_resp.json()["results"]}
    assert set(g_by_key.keys()) == {("ml", "basic-ml"), ("ml", "deep-learning"), ("web", "default")}

    # No-device flow still produces no fake verdicts even when multiple profiles are published.
    nd_m = api_client.post("/api/machines", headers=headers, json={"has_device": False})
    assert nd_m.status_code == 201
    nd_a = api_client.post(
        "/api/assessments", headers=headers, json={"machine_id": nd_m.json()["id"]}
    )
    assert nd_a.status_code == 201
    assert nd_a.json()["has_device"] is False
    assert nd_a.json()["results"] == []

