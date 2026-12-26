"""Pydantic v2 response schemas for Stage 8 persisted debate history APIs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.debate import DebateAuditEvent, DebateResponse, OverallDebateStatus


class PersistedDebateSummary(BaseModel):
    """Lightweight summary row returned by GET /api/v1/debates."""

    model_config = ConfigDict(extra="forbid")

    debate_id: str
    request_id: str
    question: str
    overall_status: OverallDebateStatus
    overall_verdict: str
    adversarial_enabled: bool = False
    retrieval_enabled: bool = False
    claim_count: int = Field(default=0, ge=0)
    evidence_count: int = Field(default=0, ge=0)
    unassigned_evidence_count: int = Field(default=0, ge=0)
    consensus_summary: dict[str, int] = Field(default_factory=dict)
    created_at: str
    updated_at: str
    completed_at: str | None = None


class DebateListResponse(BaseModel):
    """Paginated response returned by GET /api/v1/debates."""

    model_config = ConfigDict(extra="forbid")

    items: list[PersistedDebateSummary] = Field(default_factory=list)
    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)
    has_more: bool = False
    sort: Literal["newest", "oldest"] = "newest"


class DebateDetailResponse(BaseModel):
    """Complete reopened debate returned by GET /api/v1/debates/{debate_id}."""

    model_config = ConfigDict(extra="forbid")

    debate_id: str
    overall_verdict: str
    created_at: str
    updated_at: str
    completed_at: str | None = None
    adversarial_enabled: bool = False
    retrieval_enabled: bool = False
    debate: DebateResponse


class DebateAuditResponse(BaseModel):
    """Ordered UTC audit events returned by GET /api/v1/debates/{debate_id}/audit."""

    model_config = ConfigDict(extra="forbid")

    debate_id: str
    total: int = Field(..., ge=0)
    events: list[DebateAuditEvent] = Field(default_factory=list)


class PersistedEvidenceItem(BaseModel):
    """Persisted evidence source including unassigned preservation flag."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    source_title: str
    original_url: str | None = None
    canonical_url: str | None = None
    publisher_domain: str | None = None
    published_date: str | None = None
    retrieved_at: str | None = None
    snippet: str = ""
    extracted_content: str | None = None
    excerpt: str = ""
    provenance: str = "user_supplied"
    extraction_status: str = "not_applicable"
    relevance_score: float | None = None
    url_verified: bool = False
    is_unassigned: bool = True
    associated_claim_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class DebateEvidenceResponse(BaseModel):
    """Response returned by GET /api/v1/debates/{debate_id}/evidence."""

    model_config = ConfigDict(extra="forbid")

    debate_id: str
    total: int = Field(..., ge=0)
    unassigned_count: int = Field(default=0, ge=0)
    items: list[PersistedEvidenceItem] = Field(default_factory=list)


class PersistedClaimItem(BaseModel):
    """Persisted atomic claim with verdict and assigned evidence IDs."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    claim_text: str
    claim_type: str
    is_synthetic: bool = False
    verification_status: str
    final_status: str
    rule_id: str | None = None
    confidence: float | None = None
    explanation: str = ""
    assigned_evidence_ids: list[str] = Field(default_factory=list)


class DebateClaimsResponse(BaseModel):
    """Response returned by GET /api/v1/debates/{debate_id}/claims."""

    model_config = ConfigDict(extra="forbid")

    debate_id: str
    total: int = Field(..., ge=0)
    items: list[PersistedClaimItem] = Field(default_factory=list)
