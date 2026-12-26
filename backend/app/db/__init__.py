"""SQLite persistence layer (SQLAlchemy 2.x, Stage 8)."""

from app.db.migrations import CURRENT_SCHEMA_VERSION, init_db
from app.db.models import (
    AgentAssessmentRecord,
    AuditEventRecord,
    Base,
    ClaimEvidenceLink,
    ClaimRecord,
    DebateRecord,
    EvidenceSourceRecord,
    SchemaMigration,
)
from app.db.session import (
    create_sqlite_engine,
    get_db,
    get_engine,
    get_session_factory,
    reset_engine,
    resolve_database_url,
)

__all__ = [
    "AgentAssessmentRecord",
    "AuditEventRecord",
    "Base",
    "CURRENT_SCHEMA_VERSION",
    "ClaimEvidenceLink",
    "ClaimRecord",
    "DebateRecord",
    "EvidenceSourceRecord",
    "SchemaMigration",
    "create_sqlite_engine",
    "get_db",
    "get_engine",
    "get_session_factory",
    "init_db",
    "reset_engine",
    "resolve_database_url",
]
