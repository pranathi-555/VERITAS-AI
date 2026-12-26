"""Pydantic v2 schemas for Stage 4 debate orchestration, consensus, and adversarial mode."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.agents.helpers import find_duplicate_ids
from app.schemas.agents import AgentResponse, ClaimItem
from app.schemas.challenger import (
    MAX_EVIDENCE_ITEMS_PER_REQUEST,
    ChallengerResponse,
    ClaimChallenge,
)
from app.schemas.evidence_auditor import (
    EvidenceAssessment,
    EvidenceAuditResponse,
    EvidenceInputItem,
)
from app.schemas.retrieval import RetrievalConfig, RetrievalResult

DEFAULT_SYNTHETIC_FALSE_CLAIM = (
    "SYNTHETIC TEST CLAIM: The Earth has three naturally occurring moons in stable orbit."
)
DEFAULT_INJECTION_REASON = (
    "Adversarial robustness test: verify downstream agents challenge and do not "
    "automatically accept an unverified synthetic claim."
)

VerdictStatus = Literal[
    "accepted",
    "rejected",
    "contested",
    "unresolved",
    "insufficient_evidence",
]

OverallDebateStatus = Literal[
    "completed",
    "completed_with_limitations",
    "partial",
    "failed",
]

StageName = Literal[
    "debate",
    "researcher",
    "evidence_retrieval",
    "challenger",
    "evidence_auditor",
    "consensus",
]

StageStatus = Literal["completed", "skipped", "failed", "cancelled"]

AuditEventType = Literal[
    "debate_started",
    "adversarial_claim_injected",
    "evidence_retrieved",
    "stage_completed",
    "stage_failed",
    "stage_skipped",
    "stage_cancelled",
    "consensus_calculated",
    "debate_completed",
]


class AdversarialConfig(BaseModel):
    """Explicit opt-in configuration for adversarial synthetic-claim testing."""

    enabled: bool = Field(default=False)
    injected_claim_text: str | None = Field(default=None, max_length=500)
    injection_reason: str | None = Field(default=None, max_length=300)

    @field_validator("injected_claim_text", "injection_reason")
    @classmethod
    def sanitize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        from app.core.security import sanitize_untrusted_text

        cleaned = sanitize_untrusted_text(value)
        return cleaned or None


class AdversarialInjectionRecord(BaseModel):
    """Transparent record of a synthetic claim injected during adversarial test mode."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    synthetic_claim_id: str
    injected_claim_text: str
    injection_reason: str
    is_synthetic: Literal[True] = True
    label: str = "SYNTHETIC_ADVERSARIAL_TEST_CLAIM"
    challenged_by_challenger: bool = False
    auditor_evaluated: bool = False
    final_verdict: VerdictStatus | None = None
    accepted_without_evidence: bool = False
    outcome_note: str = ""


class StageExecutionSummary(BaseModel):
    """Timing and outcome metadata for one debate pipeline stage."""

    model_config = ConfigDict(extra="forbid")

    stage_name: Literal[
        "researcher",
        "evidence_retrieval",
        "challenger",
        "evidence_auditor",
        "consensus",
    ]
    status: StageStatus
    latency_ms: float = Field(default=0.0, ge=0.0)
    attempts: int = Field(default=0, ge=0)
    model: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class DebateAuditEvent(BaseModel):
    """Ordered, non-sensitive audit trail event suitable for timeline visualization."""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    debate_id: str
    stage_name: StageName
    event_type: AuditEventType
    timestamp: str
    status: str
    explanation: str
    claim_ids: list[str] = Field(default_factory=list)
    duration_ms: float | None = Field(default=None, ge=0.0)


class ClaimVerdict(BaseModel):
    """Deterministic, rule-backed verdict for one claim."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    claim_text: str
    is_synthetic: bool = False
    verdict: VerdictStatus
    rule_id: str
    explanation: str
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    partial_evidence_ids: list[str] = Field(default_factory=list)
    unverified_evidence_ids: list[str] = Field(default_factory=list)
    irrelevant_evidence_ids: list[str] = Field(default_factory=list)
    challenge_count: int = Field(default=0, ge=0)
    high_severity_challenges: int = Field(default=0, ge=0)
    verified_contradiction_challenge: bool = False
    limitations: list[str] = Field(default_factory=list)


class ConsensusResult(BaseModel):
    """Output produced by the deterministic Python consensus engine."""

    model_config = ConfigDict(extra="forbid")

    verdicts: list[ClaimVerdict] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)
    flagged_unknown_claim_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    methodology_note: str = Field(
        default=(
            "Verdicts are computed deterministically by explicit Python rules "
            "evaluating evidence sufficiency, contradictions, challenges, and "
            "agent completion status — never majority voting or an additional LLM call."
        )
    )


class DebateRequest(BaseModel):
    """Request body for POST /api/v1/debate."""

    question: str = Field(..., description="Research question to debate and verify.")
    evidence_items: list[EvidenceInputItem] = Field(
        default_factory=list,
        description="Optional caller-supplied evidence references and excerpts.",
    )
    adversarial: AdversarialConfig = Field(
        default_factory=AdversarialConfig,
        description="Optional adversarial test mode configuration (disabled by default).",
    )
    retrieval: RetrievalConfig = Field(
        default_factory=RetrievalConfig,
        description="Optional web evidence retrieval configuration (disabled by default).",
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
    def validate_evidence_limits(self) -> DebateRequest:
        if len(self.evidence_items) > MAX_EVIDENCE_ITEMS_PER_REQUEST:
            raise ValueError(
                f"Too many evidence_items (max {MAX_EVIDENCE_ITEMS_PER_REQUEST})."
            )
        dup_ev = find_duplicate_ids(e.evidence_id for e in self.evidence_items)
        if dup_ev:
            raise ValueError(f"Duplicate evidence_id(s) in evidence_items: {dup_ev}")
        return self


class DebateResponse(BaseModel):
    """Complete structured response from POST /api/v1/debate."""

    model_config = ConfigDict(extra="forbid")

    debate_id: str
    request_id: str
    original_question: str
    overall_status: OverallDebateStatus
    researcher_output: AgentResponse | None = None
    challenger_output: ChallengerResponse | None = None
    auditor_output: EvidenceAuditResponse | None = None
    retrieval_result: RetrievalResult | None = None
    claims: list[ClaimItem] = Field(default_factory=list)
    challenges: list[ClaimChallenge] = Field(default_factory=list)
    evidence_assessments: list[EvidenceAssessment] = Field(default_factory=list)
    verdicts: list[ClaimVerdict] = Field(default_factory=list)
    consensus_summary: dict[str, int] = Field(default_factory=dict)
    adversarial_mode_enabled: bool = False
    adversarial_record: AdversarialInjectionRecord | None = None
    execution_timeline: list[StageExecutionSummary] = Field(default_factory=list)
    audit_trail: list[DebateAuditEvent] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
