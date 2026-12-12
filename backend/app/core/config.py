"""Application configuration for local development."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path

from dotenv import load_dotenv

# Load local untracked backend/.env if present without overriding explicit env vars.
_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(_BACKEND_DIR / ".env", override=False)


def _parse_origins(raw: str) -> list[str]:
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    app_name: str = field(
        default_factory=lambda: os.getenv("SPECPATH_APP_NAME", "SpecPath API")
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _parse_origins(
            os.getenv("SPECPATH_CORS_ORIGINS", "http://localhost:3000")
        )
    )
    database_url: str | None = field(
        default_factory=lambda: (
            os.getenv("SPECPATH_DATABASE_URL") or os.getenv("DATABASE_URL") or None
        )
    )
    test_database_url: str | None = field(
        default_factory=lambda: os.getenv("SPECPATH_TEST_DATABASE_URL") or None
    )
    gemini_api_key: str | None = field(
        default_factory=lambda: (os.getenv("GEMINI_API_KEY") or "").strip() or None
    )
    gemini_model: str = field(
        default_factory=lambda: (os.getenv("GEMINI_MODEL") or "").strip() or "gemini-3.8-flash"
    )


settings = Settings()
