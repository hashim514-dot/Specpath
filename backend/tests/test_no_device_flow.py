"""Unit and PostgreSQL integration tests for the No-Device Learner Flow (Option A)."""

from __future__ import annotations

from pathlib import Path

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
    MachineModel,
    TrackModel,
    UserModel,
    create_db_engine,
    get_db_session,
)
from app.domain import FactStatus
from app.main import app
from app.repositories import PostgresFactRepository
from app.schemas.machine import MachineCreateRequest

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_machine_create_request_clears_hardware_when_has_device_false() -> None:
    req = MachineCreateRequest(
        has_device=False,
        ram_gb=8,
        storage_gb=100,
        cpu_cores=4,
        has_gpu=True,
        gpu_vram_gb=4,
        os="Windows 11",
        cpu_model="i5",
        gpu_model="RTX",
        storage_type="SSD",
        user_edited=True,
        detected_raw={"ram_gb": 8},
    )
    assert req.has_device is False
    assert req.ram_gb is None
    assert req.storage_gb is None
    assert req.cpu_cores is None
    assert req.has_gpu is None
    assert req.gpu_vram_gb is None
    assert req.os is None
    assert req.cpu_model is None
    assert req.gpu_model is None
    assert req.storage_type is None
    assert req.user_edited is False
    assert req.detected_raw is None


def _require_test_db_url() -> str:
    url = settings.test_database_url
    if not url:
        pytest.skip("SPECPATH_TEST_DATABASE_URL is not set.")
    if not url.rstrip("/").endswith("/specpath_test"):
        pytest.fail("Safety guard: SPECPATH_TEST_DATABASE_URL must target 'specpath_test'.")
    return url


@pytest.fixture(scope="module")
def migrated_no_device_engine():
    url = _require_test_db_url()
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture()
def no_device_db_session(migrated_no_device_engine):
    connection = migrated_no_device_engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()


def test_no_device_flow_persists_nulls_skips_rule_engine_and_enforces_ownership(
    no_device_db_session,
) -> None:
    owner = UserModel(email="nodevice-owner@example.com")
    other = UserModel(email="nodevice-other@example.com")
    no_device_db_session.add_all([owner, other])

    web = TrackModel(slug="web-nd", name="Web Development", interest="web", active=True)
    ml = TrackModel(slug="ml-nd", name="Machine Learning", interest="ml", active=True)
    no_device_db_session.add_all([web, ml])
    no_device_db_session.flush()

    repo = PostgresFactRepository(no_device_db_session)
    # Publish a requirement for web (must NOT trigger a verdict for no-device)
    # and a published workaround for ml (only published workarounds may appear).
    req_fact = FactModel(
        track_id=web.id,
        key="hardware_requirement",
        value={
            "min_ram_gb": 8,
            "min_storage_gb": 20,
            "min_cores": 2,
            "needs_gpu": False,
            "min_vram_gb": 0,
            "allowed_os": ["Windows", "Linux", "macOS"],
        },
        source_url="https://example.com/web-spec",
        status=FactStatus.PROPOSED.value,
    )
    wa_published = FactModel(
        track_id=ml.id,
        key="workaround",
        value={"description": "Use Google Colab in a browser.", "covered_gaps": ["ram", "gpu"]},
        source_url="https://colab.research.google.com",
        status=FactStatus.PROPOSED.value,
    )
    wa_proposed = FactModel(
        track_id=web.id,
        key="workaround",
        value={"description": "Unapproved draft workaround.", "covered_gaps": ["ram"]},
        source_url="https://example.com/draft",
        status=FactStatus.PROPOSED.value,
    )
    no_device_db_session.add_all([req_fact, wa_published, wa_proposed])
    no_device_db_session.flush()

    for f in (req_fact, wa_published):
        repo.transition_fact_status(f.id, FactStatus.VALIDATED)
        repo.transition_fact_status(f.id, FactStatus.APPROVED)
        repo.publish_fact(f.id)
    no_device_db_session.commit()

    def _override_db():
        yield no_device_db_session

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_current_user_id] = lambda: owner.id
    try:
        client = TestClient(app)

        # 1. Save no-device machine
        m_resp = client.post("/api/machines", json={"has_device": False})
        assert m_resp.status_code == 201
        m_body = m_resp.json()
        assert m_body["has_device"] is False
        assert m_body["ram_gb"] is None
        assert m_body["storage_gb"] is None
        assert m_body["cpu_cores"] is None
        assert m_body["has_gpu"] is None
        assert m_body["os"] is None
        machine_id = m_body["id"]

        # 2. Save profile and run assessment
        p_resp = client.put(
            "/api/profile",
            json={"interests": ["web"], "skills": [], "budget_usd": 0, "hours_per_week": 5},
        )
        assert p_resp.status_code == 200

        a_resp = client.post("/api/assessments", json={"machine_id": machine_id})
        assert a_resp.status_code == 201
        a_body = a_resp.json()
        assert a_body["has_device"] is False
        assert a_body["results"] == []
        assert "do not have a computer" in (a_body["message"] or "").lower()

        by_slug = {t["track_slug"]: t for t in a_body["available_tracks"]}
        assert "web-nd" in by_slug and "ml-nd" in by_slug
        # Only published workarounds are returned; proposed draft is excluded.
        assert by_slug["ml-nd"]["published_workarounds"] == ["Use Google Colab in a browser."]
        assert by_slug["web-nd"]["published_workarounds"] == []

        # Confirm zero FeasibilityResultModel rows were persisted for this machine.
        persisted_count = no_device_db_session.scalar(
            select(func.count(FeasibilityResultModel.id)).where(
                FeasibilityResultModel.machine_id == machine_id
            )
        )
        assert persisted_count == 0

        # 3. GET /api/assessments/{machine_id} returns consistent no-device response
        g_resp = client.get(f"/api/assessments/{machine_id}")
        assert g_resp.status_code == 200
        assert g_resp.json()["has_device"] is False
        assert g_resp.json()["results"] == []

        # 4. Ownership check enforced for another user
        app.dependency_overrides[get_current_user_id] = lambda: other.id
        assert client.get(f"/api/assessments/{machine_id}").status_code == 403
        assert (
            client.post("/api/assessments", json={"machine_id": machine_id}).status_code == 403
        )

        # 5. Existing computer-user flow still works with has_device=True default
        app.dependency_overrides[get_current_user_id] = lambda: owner.id
        comp_m = client.post(
            "/api/machines",
            json={"ram_gb": 16, "storage_gb": 100, "cpu_cores": 4, "os": "Windows 11"},
        )
        assert comp_m.status_code == 201
        assert comp_m.json()["has_device"] is True
        comp_a = client.post("/api/assessments", json={"machine_id": comp_m.json()["id"]})
        assert comp_a.status_code == 201
        assert comp_a.json()["has_device"] is True
        assert [r["track_slug"] for r in comp_a.json()["results"]] == ["web-nd"]
        assert comp_a.json()["results"][0]["verdict"] == "Feasible"
    finally:
        app.dependency_overrides.clear()
