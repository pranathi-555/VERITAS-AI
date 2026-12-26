"""Pydantic v2 schemas for the Evidence Auditor Agent (Stage 3)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.agents.helpers import find_duplicate_ids
from app.schemas.agents import (
    AgentResponse,
    AgentStatus,
    ExecutionMetadata,
    UncertaintyAssessment,
)
from app.schemas.challenger import (
    MAX_CLAIMS_PER_REQUEST,
    MAX_EVIDENCE_ITEMS_PER_REQUEST,
    ChallengerResponse,
)

MAX_EXCERPT_LENGTH = 4000

EvidenceAuditStatus = Literal[
    "verified_support",
    "partial_support",
    "contradicts_claim",
    "irrelevant",
    "unverified_source",
    "insufficient_evidence",
    "not_assessable",
]


class EvidenceInputItem(BaseModel):
    """Caller-supplied or web-retrieved evidence item submitted to the Evidence Auditor."""

    evidence_id: str = Field(..., min_length=1, max_length=128)
    associated_claim_ids: list[str] = Field(
        default_factory=list,
        description="Claim ID(s) that this evidence item purports to address.",
    )
    source_title: str = Field(default="", max_length=500)
    url: str | None = Field(default=None, max_length=2000)
    canonical_url: str | None = Field(default=None, max_length=2000)
    publisher_domain: str | None = Field(default=None, max_length=255)
    published_date: str | None = Field(default=None, max_length=100)
    retrieved_at: str | None = Field(default=None, max_length=100)
    excerpt: str | None = Field(
        default=None,
        max_length=MAX_EXCERPT_LENGTH,
        description="Direct quotation, extracted content, or snippet.",
    )
    source_type: str = Field(default="unknown", max_length=100)
    externally_retrieved: bool = Field(
        default=False,
        description="Whether an automated retrieval system actually fetched this item.",
    )
    provenance: Literal["user_supplied", "web_retrieved"] = Field(
        default="user_supplied",
        description="Whether the item was supplied by the user or retrieved from the web.",
    )
    extraction_status: Literal[
        "extracted", "search_result_only", "extraction_failed", "skipped", "not_applicable"
    ] = Field(default="not_applicable")
    retrieval_verified: bool = Field(
        default=False,
        description="True only when page content was genuinely extracted (not proof the claim is true).",
    )


class EvidenceAssessment(BaseModel):
    """Audited relationship between one claim and one supplied evidence item."""

    model_config = ConfigDict(extra="forbid")

    assessment_id: str = Field(..., min_length=1)
    claim_id: str = Field(..., min_length=1)
    evidence_id: str = Field(..., min_length=1)
    source_provided: bool = Field(default=True)
    source_identifiable: bool = Field(default=False)
    source_title: str = Field(default="")
    url: str | None = Field(default=None)
    canonical_url: str | None = Field(default=None)
    publisher_domain: str | None = Field(default=None)
    published_date: str | None = Field(default=None)
    retrieved_at: str | None = Field(default=None)
    provenance: Literal["user_supplied", "web_retrieved"] = Field(default="user_supplied")
    extraction_status: Literal[
        "extracted", "search_result_only", "extraction_failed", "skipped", "not_applicable"
    ] = Field(default="not_applicable")
    retrieval_verified: bool = Field(default=False)
    url_verified: bool = Field(
        default=False,
        description="True only when page content was genuinely extracted by the retrieval provider.",
    )
    excerpt_available: bool = Field(default=False)
    excerpt: str | None = Field(
        default=None,
        description="Copied strictly from caller-supplied input; never invented.",
    )
    verification_status: EvidenceAuditStatus
    explanation: str = Field(..., min_length=1)
    limitations: list[str] = Field(default_factory=list)
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Uncalibrated heuristic confidence estimate, not a probability.",
    )


class ClaimEvidenceSummary(BaseModel):
    """Aggregated audit counts and summary for a single claim."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(..., min_length=1)
    claim_text: str = Field(..., min_length=1)
    overall_status: EvidenceAuditStatus
    total_evidence_items: int = Field(..., ge=0)
    supporting_count: int = Field(default=0, ge=0)
    partial_count: int = Field(default=0, ge=0)
    contradicting_count: int = Field(default=0, ge=0)
    irrelevant_count: int = Field(default=0, ge=0)
    unverified_count: int = Field(default=0, ge=0)
    insufficient_count: int = Field(default=0, ge=0)
    summary: str = Field(..., min_length=1)
    limitations: list[str] = Field(default_factory=list)


class AuditLimitations(BaseModel):
    """Explicit disclosure of verification capabilities and constraints."""

    model_config = ConfigDict(extra="forbid")

    independent_source_verification_available: bool = Field(default=False)
    web_retrieval_enabled: bool = Field(default=False)
    confidence_is_calibrated_probability: bool = Field(default=False)
    notes: list[str] = Field(default_factory=list)


# --- Internal strict JSON schema expected directly from Gemini ---


class EvidenceAssessmentDraft(BaseModel):
    """Assessment returned directly by Gemini before deterministic guardrails."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(..., min_length=1)
    evidence_id: str = Field(..., min_length=1)
    verification_status: EvidenceAuditStatus
    explanation: str = Field(..., min_length=1)
    limitations: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class EvidenceAuditorDraftOutput(BaseModel):
    """Strict structured output validated immediately after Gemini responds."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=1)
    evidence_assessments: list[EvidenceAssessmentDraft] = Field(default_factory=list)
    uncertainty_level: Literal["low", "medium", "high", "very_high"] = Field(
        default="high"
    )
    uncertainty_reasons: list[str] = Field(default_factory=list)
    audit_notes: list[str] = Field(default_factory=list)


class EvidenceAuditResponse(BaseModel):
    """Validated public response returned by the Evidence Auditor Agent."""

    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(..., min_length=1)
    agent_role: Literal["evidence_auditor"] = "evidence_auditor"
    summary: str = Field(..., min_length=1)
    evidence_assessments: list[EvidenceAssessment] = Field(default_factory=list)
    claim_summaries: list[ClaimEvidenceSummary] = Field(default_factory=list)
    flagged_unknown_claim_ids: list[str] = Field(default_factory=list)
    flagged_unknown_evidence_ids: list[str] = Field(default_factory=list)
    audit_limitations: AuditLimitations
    uncertainty: UncertaintyAssessment
    status: AgentStatus
    execution_metadata: ExecutionMetadata


class AuditRequest(BaseModel):
    """Request body for POST /api/v1/agents/audit."""

    question: str = Field(..., description="Original research question.")
    researcher_output: AgentResponse = Field(
        ..., description="Validated output from the Researcher Agent."
    )
    challenger_output: ChallengerResponse | None = Field(
        default=None,
        description="Optional validated output from the Challenger Agent.",
    )
    evidence_items: list[EvidenceInputItem] = Field(
        default_factory=list,
        description="Explicitly supplied evidence references and excerpts to audit.",
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        from app.core.config import get_settings
        from app.core.security import sanitize_untrusted_text

        cleaned = sanitize_untrusted_text(value)
        if not cleaned:
            raise ValueError("Question must not be empty or whitespace only.")
        max_len = get_settings().research_max_question_length
        if len(cleaned) > max_len:
            raise ValueError(
                f"Question exceeds maximum length of {max_len} characters "
                f"(received {len(cleaned)})."
            )
        return cleaned

    @model_validator(mode="after")
    def validate_ids_and_limits(self) -> AuditRequest:
        claims = self.researcher_output.claims
        if len(claims) > MAX_CLAIMS_PER_REQUEST:
            raise ValueError(
                f"Too many claims (max {MAX_CLAIMS_PER_REQUEST}, received {len(claims)})."
            )
        dup_claims = find_duplicate_ids(c.claim_id for c in claims)
        if dup_claims:
            raise ValueError(f"Duplicate claim_id(s) in researcher_output: {dup_claims}")

        if len(self.evidence_items) > MAX_EVIDENCE_ITEMS_PER_REQUEST:
            raise ValueError(
                f"Too many evidence_items (max {MAX_EVIDENCE_ITEMS_PER_REQUEST})."
            )
        dup_ev = find_duplicate_ids(e.evidence_id for e in self.evidence_items)
        if dup_ev:
            raise ValueError(f"Duplicate evidence_id(s) in evidence_items: {dup_ev}")
        return self
