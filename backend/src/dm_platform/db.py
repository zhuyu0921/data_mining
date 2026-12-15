"""SQLAlchemy engine, sessions, and declarative metadata."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from dm_platform.config import settings


class Base(DeclarativeBase):
    """Declarative base shared by all persisted models."""


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _configured_engine() -> tuple[Engine, sessionmaker[Session]]:
    """Create the process-wide engine and session factory on first use."""
    global _engine, _session_factory
    if _engine is None:
        _engine = create_engine(settings.build_database_url(), pool_pre_ping=True)
        _session_factory = sessionmaker(
            bind=_engine, autoflush=False, expire_on_commit=False
        )
    return _engine, _session_factory


def get_db() -> Generator[Session, None, None]:
    """Yield a request-scoped session; the database is resolved lazily."""
    _, factory = _configured_engine()
    session = factory()
    try:
        yield session
    finally:
        session.close()
