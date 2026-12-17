from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from threading import Lock

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

@dataclass(frozen=True)
class _Database:
    engine: Engine
    sessions: sessionmaker[Session]


_database: _Database | None = None
_lock = Lock()


def _get_database() -> _Database:
    """Initialize the engine and its session factory together on first use."""
    global _database
    with _lock:
        if _database is None:
            url = get_settings().database_url
            if url.startswith("sqlite"):
                engine = create_engine(url, connect_args={"check_same_thread": False})
            else:
                engine = create_engine(url, pool_pre_ping=True)
            _database = _Database(engine, sessionmaker(bind=engine, expire_on_commit=False, autoflush=False))
        return _database


def get_engine() -> Engine:
    """Return the shared engine for schema and connection operations."""
    return _get_database().engine


def reset_engine() -> None:
    """Dispose the pool between tests so the next use reads fresh settings."""
    global _database
    with _lock:
        if _database is not None:
            _database.engine.dispose()
            _database = None


def get_db() -> Iterator[Session]:
    """Yield a request-scoped session; close it on exit without auto-committing."""
    with new_session() as db:
        yield db


def new_session() -> Session:
    """Open an independent session that the caller must close."""
    return _get_database().sessions()
