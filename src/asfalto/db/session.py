"""SQLAlchemy engine and session factory."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from asfalto.config import get_settings


@lru_cache(maxsize=4)
def get_engine(database_url: str | None = None) -> Engine:
    """Create or return a cached SQLAlchemy engine."""
    url = database_url or get_settings().database_url
    return create_engine(url, pool_pre_ping=True, future=True)


def make_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Create a SQLAlchemy sessionmaker bound to the configured engine."""
    return sessionmaker(bind=get_engine(database_url), autoflush=False, expire_on_commit=False)


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    factory = make_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()
