"""Unit and PostgreSQL integration tests for FR-06 AI verdict explanations."""

from __future__ import annotations

from pathlib import Path
import sys
import types
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user_id, get_llm_client
from app.core.config import settings
from app.db import (
    FactModel,
    FactVersionModel,
    FeasibilityResultModel,
    MachineModel,
    TrackModel,
    UserModel,
    create_db_engine,
    get_db_session,
)
from app.domain import Verdict
from app.main import app
from app.services.explanation_service import (
    ExplanationService,
    GeminiLlmClient,
    LlmClient,
    LlmUnavailableError,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _dummy_session():
    class _DummySession:
        def get(self, model, pk):
            return None

    yield _DummySession()


class _StubLlmClient(LlmClient):
    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[str] = []

    def generate(self, prompt: str) -> str:
        self.calls.append(prompt)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_explain_endpoint_requires_user_header() -> None:
    app.dependency_overrides[get_db_session] = _dummy_session
    try:
        client = TestClient(app)
        resp = client.post(f"/api/assessments/results/{uuid.uuid4()}/explain")
        assert resp.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_gemini_client_raises_unavailable_when_api_key_missing() -> None:
    client = GeminiLlmClient(api_key=None, model="gemini-3.8-flash")
    with pytest.raises(LlmUnavailableError):
        client.generate("Explain this verdict")


def test_gemini_client_mocks_sdk_and_handles_api_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _FakeModels:
        def __init__(self, text_or_exc: str | Exception) -> None:
            self._text_or_exc = text_or_exc

        def generate_content(self, *, model: str, contents: str):
            captured["model"] = model
            captured["contents"] = contents
            if isinstance(self._text_or_exc, Exception):
                raise self._text_or_exc
            return types.SimpleNamespace(text=self._text_or_exc)

    def _install_fake_genai(text_or_exc: str | Exception) -> None:
        class _FakeGenaiClient:
            def __init__(self, *, api_key: str) -> None:
                captured["api_key"] = api_key
                self.models = _FakeModels(text_or_exc)

        fake_genai = types.SimpleNamespace(Client=_FakeGenaiClient)
        fake_google = types.ModuleType("google")
        fake_google.genai = fake_genai  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "google", fake_google)
        monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    _install_fake_genai("  Feasible: Everything meets requirements.  ")
    client = GeminiLlmClient(api_key="super-secret-key", model="gemini-3.8-flash")
    assert client.generate("hello") == "Feasible: Everything meets requirements."
    assert captured["api_key"] == "super-secret-key"
    assert captured["model"] == "gemini-3.8-flash"

    _install_fake_genai(RuntimeError("429 rate limit for key super-secret-key"))
    with pytest.raises(LlmUnavailableError) as exc_info:
        client.generate("hello")
    assert "super-secret-key" not in str(exc_info.value)


def test_check_explanation_validation() -> None:
    reasons = ["RAM 8 GB is below required 16 GB."]
    workarounds = ["Use Google Colab"]

    assert ExplanationService.check_explanation(
        "Feasible with workaround: Your 8 GB RAM is below 16 GB, so Use Google Colab.",
        verdict=Verdict.FEASIBLE_WITH_WORKAROUND,
        reasons=reasons,
        workarounds=workarounds,
        track_name="AI & Machine Learning",
    )

    # Contradictory verdict rejected.
    assert not ExplanationService.check_explanation(
        "Feasible: Actually this is Not feasible locally even with 8 GB RAM.",
        verdict=Verdict.FEASIBLE,
        reasons=reasons,
        workarounds=[],
        track_name="Web Development",
    )

    # Unsupported numeric hardware claim ("32") rejected.
    assert not ExplanationService.check_explanation(
        "Feasible with workaround: You need 32 GB RAM instead of 8 GB.",
        verdict=Verdict.FEASIBLE_WITH_WORKAROUND,
        reasons=reasons,
        workarounds=workarounds,
        track_name="AI & Machine Learning",
    )


def _require_test_db_url() -> str:
    url = settings.test_database_url
    if not url:
        pytest.skip("SPECPATH_TEST_DATABASE_URL is not set.")
    if not url.rstrip("/").endswith("/specpath_test"):
        pytest.fail("Safety guard: SPECPATH_TEST_DATABASE_URL must target 'specpath_test'.")
    return url


@pytest.fixture(scope="module")
def migrated_explain_test_engine():
    url = _require_test_db_url()
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture()
def explain_db_session(migrated_explain_test_engine):
    connection = migrated_explain_test_engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()


def _seed_result_fixture(
    session: Session,
    *,
    verdict_db: str = "feasible_with_workaround",
) -> tuple[uuid.UUID, FeasibilityResultModel]:
    user = UserModel(email=f"explain-{uuid.uuid4()}@example.com")
    session.add(user)
    session.flush()

    machine = MachineModel(
        user_id=user.id,
        ram_gb=8,
        storage_gb=256,
        cpu_cores=4,
        os="Windows 11",
    )
    session.add(machine)

    track = TrackModel(
        slug=f"ml-explain-{uuid.uuid4().hex[:8]}",
        name="AI & Machine Learning",
        interest="ai-ml",
        active=True,
    )
    session.add(track)
    session.flush()

    fact = FactModel(
        track_id=track.id,
        key="hardware_requirement",
        value={"min_ram_gb": 16},
        source_url="https://example.com/spec",
        status="published",
    )
    session.add(fact)
    session.flush()

    fv = FactVersionModel(
        fact_id=fact.id,
        version_no=1,
    )
    session.add(fv)
    session.flush()

    res = FeasibilityResultModel(
        machine_id=machine.id,
        track_id=track.id,
        verdict=verdict_db,
        reasons=["Minimum RAM is 16 GB; machine has 8 GB."],
        workaround={
            "workarounds": ["Use Google Colab for model training."],
            "alternatives": ["Web Development"],
        },
        fact_version_ids=[fv.id],
    )
    session.add(res)
    session.flush()
    return user.id, res


def test_explain_valid_gemini_response_preserves_verdict_and_facts(explain_db_session) -> None:
    user_id, res = _seed_result_fixture(explain_db_session)
    stub = _StubLlmClient(
        [
            "Feasible with workaround: Your machine has 8 GB RAM while 16 GB is required. "
            "Use Google Colab for model training. This explanation does not alter the rule-engine decision."
        ]
    )

    app.dependency_overrides[get_db_session] = lambda: (yield explain_db_session)
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_llm_client] = lambda: stub
    try:
        client = TestClient(app)
        resp = client.post(f"/api/assessments/results/{res.id}/explain")
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "gemini"
        assert body["verdict"] == "Feasible with workaround"
        assert "Google Colab" in body["explanation"]
        assert len(stub.calls) == 1

        explain_db_session.refresh(res)
        assert res.verdict == "feasible_with_workaround"
        assert res.reasons == ["Minimum RAM is 16 GB; machine has 8 GB."]
        assert res.workaround == {
            "workarounds": ["Use Google Colab for model training."],
            "alternatives": ["Web Development"],
        }
        assert len(res.fact_version_ids) == 1
        assert res.explanation == body["explanation"]
    finally:
        app.dependency_overrides.clear()


def test_explain_retries_once_on_invalid_output_then_succeeds(explain_db_session) -> None:
    user_id, res = _seed_result_fixture(explain_db_session)
    # First attempt has unsupported number "64" AND contradictory verdict; second attempt is valid.
    stub = _StubLlmClient(
        [
            "Not feasible locally: You need 64 GB RAM.",
            "Feasible with workaround: With 8 GB instead of 16 GB, Use Google Colab for model training.",
        ]
    )

    app.dependency_overrides[get_db_session] = lambda: (yield explain_db_session)
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_llm_client] = lambda: stub
    try:
        client = TestClient(app)
        resp = client.post(f"/api/assessments/results/{res.id}/explain")
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "gemini"
        assert len(stub.calls) == 2
    finally:
        app.dependency_overrides.clear()


def test_explain_falls_back_to_template_after_two_invalid_outputs(explain_db_session) -> None:
    user_id, res = _seed_result_fixture(explain_db_session)
    stub = _StubLlmClient(
        [
            "Feasible: No issues at all!",
            "Feasible with workaround: You should upgrade to 32 GB RAM.",
        ]
    )

    app.dependency_overrides[get_db_session] = lambda: (yield explain_db_session)
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_llm_client] = lambda: stub
    try:
        client = TestClient(app)
        resp = client.post(f"/api/assessments/results/{res.id}/explain")
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "template"
        assert body["verdict"] == "Feasible with workaround"
        assert "Use Google Colab for model training." in body["explanation"]
        assert len(stub.calls) == 2

        explain_db_session.refresh(res)
        assert res.verdict == "feasible_with_workaround"
        assert res.explanation == body["explanation"]
    finally:
        app.dependency_overrides.clear()


def test_explain_falls_back_when_unconfigured_or_unavailable(explain_db_session) -> None:
    user_id, res = _seed_result_fixture(explain_db_session, verdict_db="not_feasible_locally")

    # 1. Unconfigured API key
    app.dependency_overrides[get_db_session] = lambda: (yield explain_db_session)
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_llm_client] = lambda: GeminiLlmClient(api_key="", model="gemini-3.8-flash")
    try:
        client = TestClient(app)
        resp = client.post(f"/api/assessments/results/{res.id}/explain")
        assert resp.status_code == 200
        assert resp.json()["source"] == "template"
        assert resp.json()["verdict"] == "Not feasible locally"
    finally:
        app.dependency_overrides.clear()

    # 2. Rate-limit / API error
    stub = _StubLlmClient([LlmUnavailableError("rate limited")])
    app.dependency_overrides[get_db_session] = lambda: (yield explain_db_session)
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_llm_client] = lambda: stub
    try:
        client = TestClient(app)
        resp = client.post(f"/api/assessments/results/{res.id}/explain")
        assert resp.status_code == 200
        assert resp.json()["source"] == "template"
        assert len(stub.calls) == 1
    finally:
        app.dependency_overrides.clear()


def test_explain_ownership_and_not_found(explain_db_session) -> None:
    _owner_id, res = _seed_result_fixture(explain_db_session)
    other_user = uuid.uuid4()
    stub = _StubLlmClient([])

    app.dependency_overrides[get_db_session] = lambda: (yield explain_db_session)
    app.dependency_overrides[get_current_user_id] = lambda: other_user
    app.dependency_overrides[get_llm_client] = lambda: stub
    try:
        client = TestClient(app)
        assert client.post(f"/api/assessments/results/{res.id}/explain").status_code == 403
        assert client.post(f"/api/assessments/results/{uuid.uuid4()}/explain").status_code == 404
        assert len(stub.calls) == 0
    finally:
        app.dependency_overrides.clear()


def test_explain_includes_profile_name_in_prompt_and_template(explain_db_session) -> None:
    user_id, res = _seed_result_fixture(explain_db_session)
    res.profile_key = "deep-learning"
    res.profile_name = "Deep Learning"
    explain_db_session.flush()

    stub = _StubLlmClient(
        [
            # Attempt 1 tries to contradict stored verdict -> rejected
            "Feasible: Everything is fine.",
            # Attempt 2 agrees with stored verdict
            "Feasible with workaround: For Deep Learning, 8 GB is below 16 GB; Use Google Colab for model training.",
        ]
    )
    app.dependency_overrides[get_db_session] = lambda: (yield explain_db_session)
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_llm_client] = lambda: stub
    try:
        client = TestClient(app)
        resp = client.post(f"/api/assessments/results/{res.id}/explain")
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "gemini"
        assert body["profile_key"] == "deep-learning"
        assert body["profile_name"] == "Deep Learning"
        assert body["verdict"] == "Feasible with workaround"
        assert "Hardware Profile: Deep Learning" in stub.calls[0]
    finally:
        app.dependency_overrides.clear()

    # Template fallback also includes profile_name
    template = ExplanationService.build_template(
        track_name="Machine Learning",
        profile_name="Deep Learning",
        verdict=Verdict.NOT_FEASIBLE_LOCALLY,
        reasons=["Needs GPU."],
        workarounds=[],
        alternatives=[],
    )
    assert "Machine Learning (Deep Learning)" in template
