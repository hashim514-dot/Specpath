"""Unit and integration tests for OS normalization and partial/missing hardware handling."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user_id
from app.core.config import settings
from app.db import FactModel, TrackModel, UserModel, create_db_engine, get_db_session
from app.domain import (
    FactRepository,
    FactStatus,
    HardwareRequirement,
    MachineInventory,
    RuleEngine,
    Track,
    Verdict,
    Workaround,
    normalize_os,
)
from app.main import app
from app.repositories import PostgresFactRepository
from app.schemas.machine import MachineCreateRequest


@dataclass
class _InMemoryRepo(FactRepository):
    tracks: list[Track]
    requirements: dict[str, HardwareRequirement]
    workarounds: dict[str, list[Workaround]]

    def list_active_tracks(self) -> list[Track]:
        return [t for t in self.tracks if t.active]

    def get_track_by_slug(self, slug: str) -> Track | None:
        return next((t for t in self.tracks if t.id == slug), None)

    def get_published_requirement(self, track_id: str) -> HardwareRequirement | None:
        return self.requirements.get(track_id)

    def get_published_workarounds(self, track_id: str) -> list[Workaround]:
        return self.workarounds.get(track_id, [])


def test_os_normalization_windows_linux_macos_and_unknown() -> None:
    assert normalize_os("Windows 11") == "Windows"
    assert normalize_os("  windows  10  ") == "Windows"
    assert normalize_os("Win11") == "Windows"

    assert normalize_os("Ubuntu 24.04 LTS") == "Linux"
    assert normalize_os("  debian 12 ") == "Linux"
    assert normalize_os("FEDORA") == "Linux"
    assert normalize_os("Arch Linux") == "Linux"

    assert normalize_os("macOS Sonoma") == "macOS"
    assert normalize_os("  Mac OS  ") == "macOS"
    assert normalize_os("OS X") == "macOS"

    # Unknown OS values must remain unknown (None), never guessed.
    assert normalize_os("FreeBSD") is None
    assert normalize_os("ChromeOS") is None
    assert normalize_os("   ") is None
    assert normalize_os(None) is None

    # MachineCreateRequest normalizes known OS names and keeps unknown OS as None.
    req_win = MachineCreateRequest(os="  windows 11 ")
    assert req_win.os == "Windows"
    req_unknown = MachineCreateRequest(os="TempleOS")
    assert req_unknown.os is None


def test_missing_hardware_never_produces_false_verdicts_and_evaluates_available_tracks() -> None:
    web = Track(id="web", name="Web Development", interest="web")
    ml = Track(id="ml", name="Machine Learning", interest="ml")

    repo = _InMemoryRepo(
        tracks=[web, ml],
        requirements={
            "web": HardwareRequirement(
                fact_id="f-web",
                fact_version_id="fv-web",
                version_no=1,
                track_id="web",
                status=FactStatus.PUBLISHED,
                min_ram_gb=8,
                min_storage_gb=20,
                min_cores=2,
                needs_gpu=False,
                min_vram_gb=0,
                allowed_os=("Windows", "Linux", "macOS"),
            ),
            "ml": HardwareRequirement(
                fact_id="f-ml",
                fact_version_id="fv-ml",
                version_no=1,
                track_id="ml",
                status=FactStatus.PUBLISHED,
                min_ram_gb=16,
                min_storage_gb=50,
                min_cores=4,
                needs_gpu=True,
                min_vram_gb=6,
                allowed_os=("Windows", "Linux", "macOS"),
            ),
        },
        workarounds={},
    )
    engine = RuleEngine(repo)

    # 1. Missing GPU status: Web still evaluates as Feasible; ML is marked incomplete (not Not feasible).
    batch_missing_gpu = engine.evaluate_all(
        MachineInventory(
            ram_gb=16,
            storage_gb=100,
            cpu_cores=4,
            has_gpu=None,
            os="Ubuntu 22.04",
        )
    )
    assert len(batch_missing_gpu.results) == 1
    assert batch_missing_gpu.results[0].track_id == "web"
    assert batch_missing_gpu.results[0].verdict is Verdict.FEASIBLE
    assert len(batch_missing_gpu.incomplete_tracks) == 1
    assert batch_missing_gpu.incomplete_tracks[0].track_id == "ml"
    assert batch_missing_gpu.incomplete_tracks[0].missing_fields == ("has_gpu",)

    # 2. Missing VRAM when has_gpu=True and min_vram_gb > 0: ML marked incomplete on gpu_vram_gb.
    batch_missing_vram = engine.evaluate_all(
        MachineInventory(
            ram_gb=16,
            storage_gb=100,
            cpu_cores=4,
            has_gpu=True,
            gpu_vram_gb=None,
            os="Windows 11",
        )
    )
    assert [r.track_id for r in batch_missing_vram.results] == ["web"]
    assert batch_missing_vram.incomplete_tracks[0].missing_fields == ("gpu_vram_gb",)

    # 3. Missing RAM: neither track is evaluated; no false Feasible or Not feasible locally.
    batch_missing_ram = engine.evaluate_all(
        MachineInventory(
            ram_gb=None,
            storage_gb=100,
            cpu_cores=4,
            has_gpu=True,
            gpu_vram_gb=8,
            os="OS X",
        )
    )
    assert batch_missing_ram.results == ()
    assert len(batch_missing_ram.incomplete_tracks) == 2
    assert all("ram_gb" in t.missing_fields for t in batch_missing_ram.incomplete_tracks)

    # 4. Unknown OS ("FreeBSD"): remains unknown, so OS-requiring tracks are marked incomplete.
    batch_unknown_os = engine.evaluate_all(
        MachineInventory(
            ram_gb=16,
            storage_gb=100,
            cpu_cores=4,
            has_gpu=True,
            gpu_vram_gb=8,
            os="FreeBSD",
        )
    )
    assert batch_unknown_os.results == ()
    assert len(batch_unknown_os.incomplete_tracks) == 2
    assert all("os" in t.missing_fields for t in batch_unknown_os.incomplete_tracks)


def _require_test_db_url() -> str:
    url = settings.test_database_url
    if not url:
        pytest.skip("SPECPATH_TEST_DATABASE_URL is not set.")
    if not url.rstrip("/").endswith("/specpath_test"):
        pytest.fail("Safety guard: SPECPATH_TEST_DATABASE_URL must target 'specpath_test'.")
    return url


@pytest.fixture(scope="module")
def migrated_hw_test_engine():
    backend_dir = Path(__file__).resolve().parent.parent
    url = _require_test_db_url()
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture()
def hw_db_session(migrated_hw_test_engine):
    connection = migrated_hw_test_engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()


def test_api_partial_and_empty_assessment_with_missing_hardware(
    hw_db_session,
) -> None:
    """Integration check: partial tracks evaluate cleanly while missing fields report clearly."""
    user = UserModel(email="partial-hw@example.com")
    hw_db_session.add(user)

    web = TrackModel(slug="web-partial", name="Web Dev", interest="web", active=True)
    ml = TrackModel(slug="ml-partial", name="ML Dev", interest="ml", active=True)
    hw_db_session.add_all([web, ml])
    hw_db_session.flush()

    repo = PostgresFactRepository(hw_db_session)
    for track, needs_gpu, min_vram in ((web, False, 0), (ml, True, 6)):
        fact = FactModel(
            track_id=track.id,
            key="hardware_requirement",
            value={
                "min_ram_gb": 8,
                "min_storage_gb": 20,
                "min_cores": 2,
                "needs_gpu": needs_gpu,
                "min_vram_gb": min_vram,
                "allowed_os": ["Windows", "Linux", "macOS"],
            },
            source_url="https://example.com/spec",
            status=FactStatus.PROPOSED.value,
        )
        hw_db_session.add(fact)
        hw_db_session.flush()
        repo.transition_fact_status(fact.id, FactStatus.VALIDATED)
        repo.transition_fact_status(fact.id, FactStatus.APPROVED)
        repo.publish_fact(fact.id)
    hw_db_session.commit()

    def _override_db():
        yield hw_db_session

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_current_user_id] = lambda: user.id
    try:
        client = TestClient(app)
        # Machine with Ubuntu normalized to Linux, missing GPU status
        m_resp = client.post(
            "/api/machines",
            json={"ram_gb": 16, "storage_gb": 100, "cpu_cores": 4, "os": "Ubuntu 24.04"},
        )
        assert m_resp.status_code == 201
        assert m_resp.json()["os"] == "Linux"
        machine_id = m_resp.json()["id"]

        a_resp = client.post("/api/assessments", json={"machine_id": machine_id})
        assert a_resp.status_code == 201
        body = a_resp.json()
        assert [r["track_slug"] for r in body["results"]] == ["web-partial"]
        assert body["results"][0]["verdict"] == "Feasible"
        assert [t["track_name"] for t in body["incomplete_tracks"]] == ["ML Dev"]
        assert body["missing_fields"] == ["has_gpu"]
        assert "has_gpu" in (body["message"] or "")

        # GET /api/assessments/{machine_id} returns consistent incomplete_tracks & missing_fields
        g_resp = client.get(f"/api/assessments/{machine_id}")
        assert g_resp.status_code == 200
        assert g_resp.json()["missing_fields"] == ["has_gpu"]
    finally:
        app.dependency_overrides.clear()
