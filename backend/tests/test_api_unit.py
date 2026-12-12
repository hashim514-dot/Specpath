"""Unit tests for Phase 4 FastAPI endpoints, schemas, auth guard, and verdict mapping."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user_id
from app.db import get_db_session
from app.domain import Verdict
from app.main import app
from app.services import from_db_verdict, to_db_verdict


def _dummy_session():
    class _DummySession:
        def get(self, model, pk):
            return None

    yield _DummySession()


def test_bidirectional_verdict_mapping_preserves_exact_srs_and_sdd_values() -> None:
    assert to_db_verdict(Verdict.FEASIBLE) == "feasible"
    assert to_db_verdict(Verdict.FEASIBLE_WITH_WORKAROUND) == "feasible_with_workaround"
    assert to_db_verdict(Verdict.NOT_FEASIBLE_LOCALLY) == "not_feasible_locally"

    assert from_db_verdict("feasible") is Verdict.FEASIBLE
    assert from_db_verdict("feasible_with_workaround") is Verdict.FEASIBLE_WITH_WORKAROUND
    assert from_db_verdict("not_feasible_locally") is Verdict.NOT_FEASIBLE_LOCALLY


def test_missing_auth_header_returns_401_without_bypass() -> None:
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        assert client.post("/api/machines", json={"ram_gb": 8}).status_code == 401
        assert client.put("/api/profile", json={"interests": ["Web"]}).status_code == 401
        assert (
            client.post("/api/assessments", json={"machine_id": str(uuid.uuid4())}).status_code
            == 401
        )
        assert client.get(f"/api/assessments/{uuid.uuid4()}").status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_malformed_or_unknown_user_header_returns_401() -> None:
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        r_bad = client.post(
            "/api/machines",
            json={"ram_gb": 8},
            headers={"X-User-Id": "not-a-uuid"},
        )
        assert r_bad.status_code == 401

        r_unknown = client.post(
            "/api/machines",
            json={"ram_gb": 8},
            headers={"X-User-Id": str(uuid.uuid4())},
        )
        assert r_unknown.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_machine_payload_validation_rejects_invalid_values() -> None:
    user_id = uuid.uuid4()
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        res = client.post(
            "/api/machines",
            json={
                "ram_gb": 0,
                "storage_gb": -10,
                "cpu_cores": 0,
                "gpu_vram_gb": -1,
            },
        )
        assert res.status_code == 422
        error_fields = {err["loc"][-1] for err in res.json()["detail"]}
        assert error_fields == {"ram_gb", "storage_gb", "cpu_cores", "gpu_vram_gb"}
    finally:
        app.dependency_overrides.clear()


def test_profile_payload_validation_rejects_negative_budget_and_hours() -> None:
    user_id = uuid.uuid4()
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        res = client.put(
            "/api/profile",
            json={
                "interests": ["Web"],
                "skills": ["Python"],
                "budget_usd": -5,
                "hours_per_week": -2,
            },
        )
        assert res.status_code == 422
        error_fields = {err["loc"][-1] for err in res.json()["detail"]}
        assert error_fields == {"budget_usd", "hours_per_week"}
    finally:
        app.dependency_overrides.clear()


def test_assessment_missing_machine_returns_404() -> None:
    user_id = uuid.uuid4()
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        res = client.post("/api/assessments", json={"machine_id": str(uuid.uuid4())})
        assert res.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_get_assessment_for_machine_with_no_published_facts_returns_200_empty() -> None:
    from app.db.models import MachineModel

    user_id = uuid.uuid4()
    machine_id = uuid.uuid4()
    machine = MachineModel(id=machine_id, user_id=user_id, ram_gb=16, os="Windows")

    class _EmptyFactsSession:
        def get(self, model, pk):
            if model is MachineModel and pk == machine_id:
                return machine
            return None

        def execute(self, stmt):
            class _Res:
                def all(self):
                    return []

            return _Res()

        def scalars(self, stmt):
            class _Scalars:
                def all(self):
                    return []

            return _Scalars()

    def _override():
        yield _EmptyFactsSession()

    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_db_session] = _override
    try:
        client = TestClient(app)
        res = client.get(f"/api/assessments/{machine_id}")
        assert res.status_code == 200
        assert res.json() == {
            "assessment_id": str(machine_id),
            "machine_id": str(machine_id),
            "has_device": True,
            "results": [],
            "unsupported_tracks": [],
            "incomplete_tracks": [],
            "missing_fields": [],
            "available_tracks": [],
            "message": None,
        }
    finally:
        app.dependency_overrides.clear()

