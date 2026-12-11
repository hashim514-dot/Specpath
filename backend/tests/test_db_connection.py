"""Database connectivity tests (unit + live local PostgreSQL check)."""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.db import check_db_connection, create_db_engine


def test_create_db_engine_requires_configured_url() -> None:
    with pytest.raises(RuntimeError, match="SPECPATH_DATABASE_URL is not configured"):
        create_db_engine(database_url="")


def test_live_postgres_connectivity() -> None:
    url = settings.database_url
    if not url:
        pytest.skip(
            "SPECPATH_DATABASE_URL is not set. Create backend/.env from backend/.env.example "
            "to run the live PostgreSQL connectivity test."
        )

    info = check_db_connection(url)
    assert info["ok"] == 1
    assert info["database"] == "specpath_db"
    assert info["username"] == "specpath_user"
