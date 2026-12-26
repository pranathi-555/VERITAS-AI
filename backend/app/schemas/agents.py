"""Reusable structured Pydantic schemas for VERITAS AI agents and Stage 2 APIs."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ClaimType = Literal[
    "factual",
    "statistical",
    "causal",
    "historical",
    "hypothesis",
    "assumption",
    "other",
]

VerificationStatus = Literal[
    "unverified",
    "needs_evidence",
    "supported",
    "partially_supported",
    "contradicted",
    "fabricated_citation",
    "abstained",
]

AgentRole = Literal["researcher", "challenger", "evidence_auditor"]

AgentStatus = Literal["completed", "insufficient_evidence", "refused", "error"]

UncertaintyLevel = Literal["low", "medium", "high", "very_high"]


class EvidenceReference(BaseModel):
    """Structured reference to a real piece of retrieved evidence."""

    evidence_id: str = Field(..., min_length=1)
    source_title: str = Field(..., min_length=1)
    url: str | None = Field(default=None)
    snippet: str = Field(default="")
    source_type: str = Field(default="unknown")
    reliability_note: str = Field(default="")
    verified: bool = Field(default=False)


class ClaimItem(BaseModel):
    """Atomic claim extracted or evaluated by an agent."""

    claim_id: str = Field(..., min_length=1)
    claim_text: str = Field(..., min_length=1)
    claim_type: ClaimType
    supporting_evidence: list[str] = Field(
        default_factory=list,
        description="Evidence IDs supporting this claim (empty when no retrieval occurred).",
    )
    contradicting_evidence: list[str] = Field(
        default_factory=list,
        description="Evidence IDs contradicting this claim.",
    )
    verification_status: VerificationStatus = Field(default="needs_evidence")
    is_hypothesis: bool = Field(
        default=False,
        description="True when the statement is a hypothesis or tentative explanation, not an established fact.",
    )
    needed_evidence: list[str] = Field(
        default_factory=list,
        description="Concrete evidence or primary sources needed to verify this claim.",
    )


class ChallengeItem(BaseModel):
    """Counterargument, assumption critique, or contradiction flagged by an agent."""

    challenge_id: str = Field(..., min_length=1)
    target_claim_id: str | None = Field(default=None)
    challenge_text: str = Field(..., min_length=1)
    challenge_type: str = Field(default="assumption")
    severity: Literal["low", "medium", "high"] = Field(default="medium")


class UncertaintyAssessment(BaseModel):
    """Explicit statement of what the agent does not know or could not verify."""

    level: UncertaintyLevel = Field(default="high")
    reasons: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    recommended_checks: list[str] = Field(default_factory=list)


class TokenUsage(BaseModel):
    """Non-sensitive token usage counts returned by the model provider."""

    prompt_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class ExecutionMetadata(BaseModel):
    """Audit and performance metadata attached to every agent execution."""

    request_id: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    latency_ms: float = Field(..., ge=0.0)
    attempts: int = Field(..., ge=1)
    timestamp: str = Field(..., description="UTC ISO-8601 completion timestamp")
    external_retrieval_used: bool = Field(default=False)
    prompt_injection_signals: list[str] = Field(default_factory=list)
    sanitized_markup_detected: bool = Field(default=False)
    guardrail_notes: list[str] = Field(default_factory=list)
    usage: TokenUsage | None = Field(default=None)


class AgentResponse(BaseModel):
    """Standard validated output schema shared by all three VERITAS AI agents."""

    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(..., min_length=1)
    agent_role: AgentRole
    summary: str = Field(..., min_length=1)
    claims: list[ClaimItem] = Field(default_factory=list)
    evidence_references: list[EvidenceReference] = Field(default_factory=list)
    challenges: list[ChallengeItem] = Field(default_factory=list)
    uncertainty: UncertaintyAssessment
    status: AgentStatus
    execution_metadata: ExecutionMetadata


# --- Internal strict JSON schema expected directly from the Researcher LLM call ---


class ResearcherClaimDraft(BaseModel):
    """Claim structure requested directly from Gemini for the Researcher Agent."""

    model_config = ConfigDict(extra="forbid")

    claim_text: str = Field(..., min_length=1)
    claim_type: ClaimType
    is_hypothesis: bool = Field(default=False)
    verification_status: VerificationStatus = Field(default="needs_evidence")
    needed_evidence: list[str] = Field(default_factory=list)


class ResearcherDraftOutput(BaseModel):
    """Strict structured JSON validated immediately after Gemini responds."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=1)
    claims: list[ResearcherClaimDraft] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    recommended_checks: list[str] = Field(default_factory=list)
    uncertainty_level: UncertaintyLevel = Field(default="high")
    uncertainty_reasons: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = Field(default=True)
    evidence_references: list[EvidenceReference] = Field(default_factory=list)


# --- API request/response models for Stage 2 endpoints ---


class GeminiPingOutput(BaseModel):
    """Minimal structured JSON used by POST /api/v1/gemini/test."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"]


class GeminiTestResponse(BaseModel):
    """Safe response from POST /api/v1/gemini/test. Never includes secrets."""

    status: Literal["ok"]
    reachable: bool
    model: str
    latency_ms: float = Field(..., ge=0.0)
    attempts: int = Field(..., ge=1)
    request_id: str
    message: str


class SafeErrorResponse(BaseModel):
    """Safe error payload returned for handled API errors."""

    error_code: str
    message: str
    request_id: str
    retryable: bool = False


class ResearchRequest(BaseModel):
    """Request body for POST /api/v1/agents/research."""

    question: str = Field(
        ...,
        description="Research question to decompose into atomic claims and evidence needs.",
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
