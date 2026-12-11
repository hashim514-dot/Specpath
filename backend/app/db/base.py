"""SQLAlchemy declarative base for SpecPath ORM models."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SpecPath PostgreSQL ORM models."""
