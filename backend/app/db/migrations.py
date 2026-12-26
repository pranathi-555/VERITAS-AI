"""Lightweight idempotent schema-versioned migration runner for SQLite (Stage 8).

Uses an explicit `schema_migrations` table rather than Alembic so single-file
SQLite setup, in-memory/temp pytest isolation, and future incremental ALTER TABLE
upgrades remain deterministic, transparent, and zero-config on Python 3.14.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.db.models import Base, SchemaMigration

CURRENT_SCHEMA_VERSION = 1


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _migration_001_initial_schema(engine: Engine) -> None:
    """Create initial VERITAS AI relational schema if tables do not exist."""
    Base.metadata.create_all(bind=engine)


_MIGRATIONS: tuple[tuple[int, str, object], ...] = (
    (1, "001_initial_stage8_schema", _migration_001_initial_schema),
)


def init_db(engine: Engine) -> int:
    """Apply all pending migrations idempotently and return the current schema version."""
    SchemaMigration.__table__.create(bind=engine, checkfirst=True)

    with Session(engine) as session:
        applied = set(session.scalars(select(SchemaMigration.version)).all())

    latest = max(applied) if applied else 0
    for version, name, fn in _MIGRATIONS:
        if version in applied:
            continue
        fn(engine)  # type: ignore[operator]
        with Session(engine) as session:
            session.add(
                SchemaMigration(version=version, name=name, applied_at=_utc_now())
            )
            session.commit()
        latest = version

    # Verify foreign_keys pragma is active on this engine.
    with engine.connect() as conn:
        if engine.dialect.name == "sqlite":
            fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
            if fk != 1:
                raise RuntimeError("SQLite foreign_keys PRAGMA could not be enabled.")
    return latest
