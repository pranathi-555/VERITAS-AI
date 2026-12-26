"""SQLAlchemy 2.x ORM models for VERITAS AI SQLite persistence (Stage 8).

Stores debates, atomic claims, evidence sources (preserving unassigned web sources),
normalized claim-evidence associations, agent assessments, and chronological audit
events. Never stores API keys, secrets, or environment variables.
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base declarative class for all VERITAS AI ORM models."""


class SchemaMigration(Base):
    """Tracks applied schema migration versions for safe, idempotent upgrades."""

    __tablename__ = "schema_migrations"

    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    applied_at: Mapped[str] = mapped_column(String(40), nullable=False)


class DebateRecord(Base):
    """Top-level persisted debate record and lossless replay payloads."""

    __tablename__ = "debates"
    __table_args__ = (
        Index("ix_debates_created_at_desc", "created_at"),
        Index("ix_debates_status_verdict", "overall_status", "overall_verdict"),
    )

    debate_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    overall_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    overall_verdict: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    confidence_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    limitations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    warnings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    consensus_summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    adversarial_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    retrieval_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    adversarial_record_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieval_result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_timeline_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    researcher_output_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    challenger_output_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    auditor_output_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)
    completed_at: Mapped[str | None] = mapped_column(String(40), nullable=True)

    claims: Mapped[list[ClaimRecord]] = relationship(
        back_populates="debate",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    evidence_sources: Mapped[list[EvidenceSourceRecord]] = relationship(
        back_populates="debate",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    assessments: Mapped[list[AgentAssessmentRecord]] = relationship(
        back_populates="debate",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    audit_events: Mapped[list[AuditEventRecord]] = relationship(
        back_populates="debate",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ClaimRecord(Base):
    """Persisted atomic claim and its deterministic consensus verdict."""

    __tablename__ = "claims"
    __table_args__ = (
        UniqueConstraint("debate_id", "claim_id", name="uq_claims_debate_claim"),
        Index("ix_claims_debate_status", "debate_id", "final_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    debate_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("debates.debate_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_id: Mapped[str] = mapped_column(String(64), nullable=False)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str] = mapped_column(String(32), nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False)
    final_status: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    claim_json: Mapped[str] = mapped_column(Text, nullable=False)
    verdict_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    debate: Mapped[DebateRecord] = relationship(back_populates="claims")
    evidence_links: Mapped[list[ClaimEvidenceLink]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class EvidenceSourceRecord(Base):
    """Persisted evidence source (user-supplied or web-retrieved, including unassigned)."""

    __tablename__ = "evidence_sources"
    __table_args__ = (
        UniqueConstraint("debate_id", "evidence_id", name="uq_evidence_debate_ev"),
        Index("ix_evidence_debate_unassigned", "debate_id", "is_unassigned"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    debate_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("debates.debate_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_id: Mapped[str] = mapped_column(String(128), nullable=False)
    source_title: Mapped[str] = mapped_column(Text, nullable=False, default="")
    original_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    canonical_url: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    publisher_domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    published_date: Mapped[str | None] = mapped_column(String(100), nullable=True)
    retrieved_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    snippet: Mapped[str] = mapped_column(Text, nullable=False, default="")
    extracted_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="user_supplied")
    extraction_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="not_applicable"
    )
    relevance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    url_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_unassigned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    limitations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    debate: Mapped[DebateRecord] = relationship(back_populates="evidence_sources")
    claim_links: Mapped[list[ClaimEvidenceLink]] = relationship(
        back_populates="evidence_source",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ClaimEvidenceLink(Base):
    """Normalized join table created ONLY for reliably matched claim-evidence pairs.

    Unassigned evidence sources intentionally have zero rows in this table.
    """

    __tablename__ = "claim_evidence_links"
    __table_args__ = (
        UniqueConstraint("claim_record_id", "evidence_record_id", name="uq_claim_evidence_link"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    debate_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("debates.debate_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_record_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_record_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("evidence_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    claim: Mapped[ClaimRecord] = relationship(back_populates="evidence_links")
    evidence_source: Mapped[EvidenceSourceRecord] = relationship(back_populates="claim_links")


class AgentAssessmentRecord(Base):
    """Persisted structured assessment from Researcher, Challenger, Auditor, or Consensus."""

    __tablename__ = "agent_assessments"
    __table_args__ = (
        UniqueConstraint("debate_id", "assessment_id", name="uq_assessment_debate_aid"),
        Index("ix_assessments_debate_role", "debate_id", "agent_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    debate_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("debates.debate_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_id: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_role: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    claim_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    assessment_status: Mapped[str] = mapped_column(String(64), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    referenced_evidence_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)

    debate: Mapped[DebateRecord] = relationship(back_populates="assessments")


class AuditEventRecord(Base):
    """Chronological UTC audit trail event persisted for a debate."""

    __tablename__ = "audit_events"
    __table_args__ = (
        UniqueConstraint("debate_id", "event_id", name="uq_audit_debate_eid"),
        Index("ix_audit_debate_timestamp", "debate_id", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    debate_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("debates.debate_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stage_name: Mapped[str] = mapped_column(String(32), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    related_entity_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    timestamp: Mapped[str] = mapped_column(String(40), nullable=False, index=True)

    debate: Mapped[DebateRecord] = relationship(back_populates="audit_events")
