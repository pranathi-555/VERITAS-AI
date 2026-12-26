"""SQLite engine, connection PRAGMAs, and session management (Stage 8)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
import threading

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BACKEND_DIR, get_settings

DEFAULT_SQLITE_PATH = BACKEND_DIR / "data" / "veritas_ai.db"


def resolve_database_url(database_url: str | None = None) -> str:
    """Resolve SQLite URL and ensure the parent data directory exists for file DBs."""
    raw = (database_url or get_settings().database_url or "").strip()
    if not raw or raw == "sqlite:///./backend/veritas_ai.db":
        DEFAULT_SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"

    if raw.startswith("sqlite:///") and not raw.startswith("sqlite:///:memory:"):
        path_part = raw[len("sqlite:///") :]
        db_path = Path(path_part)
        if not db_path.is_absolute():
            db_path = (BACKEND_DIR / db_path).resolve()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"
    return raw


def create_sqlite_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy 2.x Engine configured with SQLite foreign keys & WAL mode."""
    resolved = resolve_database_url(database_url)
    is_sqlite = resolved.startswith("sqlite:")
    connect_args = {"check_same_thread": False, "timeout": 10} if is_sqlite else {}
    engine = create_engine(
        resolved,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute("PRAGMA busy_timeout = 5000")
            # WAL improves concurrent reads while saving; harmless for :memory:
            cursor.execute("PRAGMA journal_mode = WAL")
            cursor.close()

    return engine


_lock = threading.Lock()
_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_engine_url: str | None = None


def get_engine() -> Engine:
    """Return the shared application Engine, initializing if needed."""
    global _engine, _session_factory, _engine_url
    target_url = resolve_database_url()
    with _lock:
        if _engine is None or _engine_url != target_url:
            if _engine is not None:
                _engine.dispose()
            _engine = create_sqlite_engine(target_url)
            _session_factory = sessionmaker(
                bind=_engine,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
                future=True,
            )
            _engine_url = target_url
        return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the shared SQLAlchemy sessionmaker."""
    get_engine()
    assert _session_factory is not None
    return _session_factory


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a scoped SQLAlchemy Session."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


def reset_engine() -> None:
    """Dispose and clear the cached engine (used for test isolation)."""
    global _engine, _session_factory, _engine_url
    with _lock:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _session_factory = None
        _engine_url = None
