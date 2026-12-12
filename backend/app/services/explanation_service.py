"""Explanation generation, Gemini LLM client, consistency validation, and fallback (SRS FR-06, SDD 6.3, REL-02)."""

from __future__ import annotations

from abc import ABC, abstractmethod
import logging
import re
from typing import Literal
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FeasibilityResultModel, MachineModel, TrackModel
from app.domain import Verdict
from app.schemas.assessment import ExplanationResponse
from app.services.assessment_service import (
    AssessmentAccessError,
    AssessmentNotFoundError,
    from_db_verdict,
)

logger = logging.getLogger(__name__)

_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_VERDICT_RE = re.compile(
    r"\b(feasible with workaround|not feasible locally|feasible)\b"
)


class LlmUnavailableError(RuntimeError):
    """Raised when the configured LLM provider is missing, unreachable, or rate-limited."""


class LlmClient(ABC):
    """Abstract LLM client interface (SDD Section 2 & 4.1)."""

    @abstractmethod
    def generate(self, prompt: str) -> str:
        """Generate natural-language explanation text for a prepared prompt."""


class GeminiLlmClient(LlmClient):
    """Google Gemini implementation of LlmClient using the official google-genai SDK."""

    def __init__(self, api_key: str | None, model: str = "gemini-3.8-flash") -> None:
        self._api_key = (api_key or "").strip()
        self._model = model.strip() or "gemini-3.8-flash"

    def generate(self, prompt: str) -> str:
        if not self._api_key:
            raise LlmUnavailableError("GEMINI_API_KEY is not configured.")

        try:
            from google import genai
        except ImportError as exc:
            raise LlmUnavailableError("google-genai SDK is not installed.") from exc

        try:
            client = genai.Client(api_key=self._api_key)
            response = client.models.generate_content(
                model=self._model,
                contents=prompt,
            )
            text = getattr(response, "text", None)
            if not isinstance(text, str) or not text.strip():
                raise LlmUnavailableError("Gemini returned an empty response.")
            return text.strip()
        except LlmUnavailableError:
            raise
        except Exception as exc:
            # Never log or propagate API keys in error messages.
            logger.warning("Gemini explanation request failed (%s).", type(exc).__name__)
            raise LlmUnavailableError("Gemini explanation service is temporarily unavailable.") from exc


class ExplanationService:
    """Explains stored TrackResult records without ever altering verdicts (CO-04, FR-06, REL-02)."""

    def __init__(self, session: Session, llm_client: LlmClient) -> None:
        self._session = session
        self._llm_client = llm_client

    @staticmethod
    def build_template(
        *,
        track_name: str,
        profile_name: str = "Default",
        verdict: Verdict,
        reasons: list[str],
        workarounds: list[str],
        alternatives: list[str],
    ) -> str:
        display_name = (
            f"{track_name} ({profile_name})"
            if profile_name and profile_name != "Default"
            else track_name
        )
        reason_text = " ".join(reasons) if reasons else "No additional reasons recorded."
        disclaimer = "This explanation is informational only and does not alter the rule-engine verdict."
        if verdict is Verdict.FEASIBLE:
            return (
                f"{verdict.value}: Your computer meets all published requirements for {display_name}. "
                f"{reason_text} {disclaimer}"
            )
        if verdict is Verdict.FEASIBLE_WITH_WORKAROUND:
            wa_text = (
                f" Recommended workaround: {' '.join(workarounds)}"
                if workarounds
                else ""
            )
            return (
                f"{verdict.value}: {display_name} has unmet local requirements ({reason_text})."
                f"{wa_text} {disclaimer}"
            )
        alt_text = (
            f" Alternatives: {', '.join(alternatives)}."
            if alternatives
            else ""
        )
        return (
            f"{verdict.value}: {display_name} cannot run locally on this machine ({reason_text})."
            f"{alt_text} {disclaimer}"
        )

    @staticmethod
    def build_prompt(
        *,
        track_name: str,
        profile_name: str = "Default",
        verdict: Verdict,
        reasons: list[str],
        workarounds: list[str],
        alternatives: list[str],
        fact_version_ids: list[uuid.UUID],
    ) -> str:
        reasons_str = "; ".join(reasons) if reasons else "None"
        wa_str = "; ".join(workarounds) if workarounds else "None"
        alt_str = "; ".join(alternatives) if alternatives else "None"
        versions_str = ", ".join(str(fid) for fid in fact_version_ids) or "None"

        return (
            "You are a concise, encouraging career mentor for SpecPath.\n"
            "Explain the stored feasibility verdict below in 3-4 clear sentences.\n"
            f"Track: {track_name}\n"
            f"Hardware Profile: {profile_name}\n"
            f"Stored Verdict (do NOT change or contradict): {verdict.value}\n"
            f"Stored Reasons: {reasons_str}\n"
            f"Approved Workarounds: {wa_str}\n"
            f"Alternatives: {alt_str}\n"
            f"Published Fact Version IDs: {versions_str}\n"
            "Strict rules:\n"
            f"1. Include the exact verdict text '{verdict.value}' and do NOT mention any other verdict.\n"
            "2. Do NOT invent or quote any hardware numbers not already present in Stored Reasons.\n"
            "3. State clearly that this explanation does not alter the rule-engine decision."
        )

    @staticmethod
    def check_explanation(
        text: str,
        *,
        verdict: Verdict,
        reasons: list[str],
        workarounds: list[str],
        track_name: str,
        profile_name: str = "Default",
    ) -> bool:
        """Verify explanation agrees with stored verdict and introduces no unsupported numbers (SDD 6.3)."""
        if not text or not text.strip():
            return False

        lowered = text.lower()
        expected = verdict.value.lower()
        found_verdicts = set(_VERDICT_RE.findall(lowered))
        if expected not in found_verdicts:
            return False
        if any(v != expected for v in found_verdicts):
            return False

        # Every numeric figure quoted in the explanation must come from stored reasons/workarounds/track/profile name.
        allowed_source = " ".join([*reasons, *workarounds, track_name, profile_name])
        allowed_numbers = set(_NUMBER_RE.findall(allowed_source))
        used_numbers = _NUMBER_RE.findall(text)
        return all(num in allowed_numbers for num in used_numbers)

    def explain_result(
        self,
        user_id: uuid.UUID,
        result_id: uuid.UUID,
    ) -> ExplanationResponse:
        row_tuple = self._session.execute(
            select(FeasibilityResultModel, TrackModel, MachineModel)
            .join(TrackModel, TrackModel.id == FeasibilityResultModel.track_id)
            .join(MachineModel, MachineModel.id == FeasibilityResultModel.machine_id)
            .where(FeasibilityResultModel.id == result_id)
        ).first()
        if row_tuple is None:
            raise AssessmentNotFoundError(f"Assessment result {result_id} not found.")

        res_row, track_row, owner_machine = row_tuple
        if owner_machine.user_id != user_id:
            raise AssessmentAccessError("You do not have permission to explain this assessment.")

        verdict = from_db_verdict(res_row.verdict)
        reasons = [str(r) for r in (res_row.reasons or [])]
        wa_data = res_row.workaround if isinstance(res_row.workaround, dict) else {}
        workarounds = [str(w) for w in wa_data.get("workarounds", [])]
        alternatives = [str(a) for a in wa_data.get("alternatives", [])]
        fact_version_ids = list(res_row.fact_version_ids or [])

        profile_key = res_row.profile_key or "default"
        profile_name = res_row.profile_name or "Default"

        prompt = self.build_prompt(
            track_name=track_row.name,
            profile_name=profile_name,
            verdict=verdict,
            reasons=reasons,
            workarounds=workarounds,
            alternatives=alternatives,
            fact_version_ids=fact_version_ids,
        )

        final_text: str | None = None
        source: Literal["gemini", "template"] = "template"

        # Up to 2 attempts: initial + 1 retry if consistency validation fails (REL-02).
        for _attempt in range(2):
            try:
                candidate = self._llm_client.generate(prompt)
            except LlmUnavailableError:
                break

            if self.check_explanation(
                candidate,
                verdict=verdict,
                reasons=reasons,
                workarounds=workarounds,
                track_name=track_row.name,
                profile_name=profile_name,
            ):
                final_text = candidate
                source = "gemini"
                break

        if final_text is None:
            final_text = self.build_template(
                track_name=track_row.name,
                profile_name=profile_name,
                verdict=verdict,
                reasons=reasons,
                workarounds=workarounds,
                alternatives=alternatives,
            )
            source = "template"

        # Write ONLY the explanation column; verdict, reasons, workaround, and fact_version_ids stay untouched.
        res_row.explanation = final_text
        self._session.commit()
        self._session.refresh(res_row)

        return ExplanationResponse(
            result_id=res_row.id,
            explanation=final_text,
            source=source,
            verdict=verdict.value,
            profile_key=profile_key,
            profile_name=profile_name,
        )
