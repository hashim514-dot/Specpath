"""SQLAlchemy engine, session factory, FastAPI dependency, and connectivity check."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

_cached_engine: Engine | None = None
_cached_session_factory: sessionmaker[Session] | None = None


def create_db_engine(database_url: str | None = None) -> Engine:
    url = database_url if database_url is not None else settings.database_url
    if not url:
        raise RuntimeError(
            "SPECPATH_DATABASE_URL is not configured. Copy backend/.env.example to backend/.env "
            "and set your local PostgreSQL connection string."
        )
    return create_engine(url, pool_pre_ping=True, future=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db_session() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a lazily initialized SQLAlchemy Session."""
    global _cached_engine, _cached_session_factory
    if _cached_engine is None or _cached_session_factory is None:
        _cached_engine = create_db_engine()
        _cached_session_factory = create_session_factory(_cached_engine)

    session = _cached_session_factory()
    try:
        yield session
    finally:
        session.close()


def check_db_connection(database_url: str | None = None) -> dict[str, str | int]:
    """Verify PostgreSQL connectivity using SELECT 1 without exposing credentials."""
    engine = create_db_engine(database_url)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT 1 AS ok, current_database() AS database, current_user AS username")
            ).mappings().one()
            return {
                "ok": int(row["ok"]),
                "database": str(row["database"]),
                "username": str(row["username"]),
            }
    finally:
        engine.dispose()
