"""Pydantic v2 schemas for the Challenger Agent (Stage 3)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.agents.helpers import find_duplicate_ids
from app.schemas.agents import (
    AgentResponse,
    AgentStatus,
    EvidenceReference,
    ExecutionMetadata,
    UncertaintyAssessment,
)

MAX_CLAIMS_PER_REQUEST = 50
MAX_EVIDENCE_ITEMS_PER_REQUEST = 50

ChallengeType = Literal[
    "unsupported_assumption",
    "missing_evidence",
    "logical_inconsistency",
    "contradictory_evidence",
    "ambiguous_wording",
    "outdated_information",
    "scope_limitation",
    "potential_factual_error",
]

ChallengeNature = Literal[
    "verified_contradiction",
    "plausible_counterargument",
    "missing_evidence",
    "unresolved_question",
]

CounterargumentBasis = Literal[
    "logical_analysis",
    "alternative_hypothesis",
    "supplied_evidence",
    "scope_limit",
]

ChallengeSeverity = Literal["low", "medium", "high"]

UNCALIBRATED_CONFIDENCE_NOTE = (
    "Model-generated confidence scores (0.0–1.0) are uncalibrated heuristic "
    "estimates, not statistical probabilities. A challenge is not proof that a claim is false."
)


class CounterargumentItem(BaseModel):
    """A single structured counterargument against a claim."""

    model_config = ConfigDict(extra="forbid")

    argument_text: str = Field(..., min_length=1)
    basis: CounterargumentBasis = Field(default="logical_analysis")
    referenced_evidence_ids: list[str] = Field(default_factory=list)


class ClaimChallenge(BaseModel):
    """Structured challenge raised by the Challenger Agent for a single claim."""

    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(..., min_length=1)
    target_claim_id: str = Field(..., min_length=1)
    is_claim_clear: bool = Field(default=True)
    ambiguity_notes: list[str] = Field(default_factory=list)
    challenge_type: ChallengeType
    challenge_nature: ChallengeNature
    challenge_text: str = Field(..., min_length=1)
    unsupported_assumptions: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    counterarguments: list[CounterargumentItem] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    evidence_to_strengthen: list[str] = Field(default_factory=list)
    evidence_to_weaken: list[str] = Field(default_factory=list)
    severity: ChallengeSeverity = Field(default="medium")
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Uncalibrated heuristic confidence in this critique (0.0=low, 1.0=high).",
    )
    is_refutation: bool = Field(
        default=False,
        description="True only when directly refuted by verified contradicting evidence.",
    )


# --- Internal strict JSON schema expected directly from Gemini ---


class ClaimChallengeDraft(BaseModel):
    """Challenge payload returned directly by Gemini before ID/guardrail checks."""

    model_config = ConfigDict(extra="forbid")

    target_claim_id: str = Field(..., min_length=1)
    is_claim_clear: bool = Field(default=True)
    ambiguity_notes: list[str] = Field(default_factory=list)
    challenge_type: ChallengeType
    challenge_nature: ChallengeNature
    challenge_text: str = Field(..., min_length=1)
    unsupported_assumptions: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    counterarguments: list[CounterargumentItem] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    evidence_to_strengthen: list[str] = Field(default_factory=list)
    evidence_to_weaken: list[str] = Field(default_factory=list)
    severity: ChallengeSeverity = Field(default="medium")
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    is_refutation: bool = Field(default=False)


class ChallengerDraftOutput(BaseModel):
    """Strict structured output validated immediately after Gemini responds."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=1)
    challenges: list[ClaimChallengeDraft] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    uncertainty_level: Literal["low", "medium", "high", "very_high"] = Field(
        default="high"
    )
    uncertainty_reasons: list[str] = Field(default_factory=list)
    insufficient_information: bool = Field(default=False)


class ChallengerResponse(BaseModel):
    """Validated public response returned by the Challenger Agent."""

    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(..., min_length=1)
    agent_role: Literal["challenger"] = "challenger"
    summary: str = Field(..., min_length=1)
    reviewed_claim_ids: list[str] = Field(default_factory=list)
    challenges: list[ClaimChallenge] = Field(default_factory=list)
    flagged_unknown_claim_ids: list[str] = Field(default_factory=list)
    evidence_references: list[EvidenceReference] = Field(default_factory=list)
    uncertainty: UncertaintyAssessment
    status: AgentStatus
    confidence_note: str = Field(default=UNCALIBRATED_CONFIDENCE_NOTE)
    execution_metadata: ExecutionMetadata


class ChallengeRequest(BaseModel):
    """Request body for POST /api/v1/agents/challenge."""

    question: str = Field(..., description="Original research question.")
    researcher_output: AgentResponse = Field(
        ..., description="Validated structured output from the Researcher Agent."
    )
    available_claim_ids: list[str] | None = Field(
        default=None,
        description="Optional explicit allowlist of claim IDs to challenge.",
    )
    evidence_references: list[EvidenceReference] = Field(
        default_factory=list,
        description="Optional caller-supplied evidence references.",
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
    def validate_ids_and_limits(self) -> ChallengeRequest:
        claims = self.researcher_output.claims
        if len(claims) > MAX_CLAIMS_PER_REQUEST:
            raise ValueError(
                f"Too many claims (max {MAX_CLAIMS_PER_REQUEST}, received {len(claims)})."
            )
        dup_claims = find_duplicate_ids(c.claim_id for c in claims)
        if dup_claims:
            raise ValueError(f"Duplicate claim_id(s) in researcher_output: {dup_claims}")

        if self.available_claim_ids is not None:
            if len(self.available_claim_ids) > MAX_CLAIMS_PER_REQUEST:
                raise ValueError(
                    f"Too many available_claim_ids (max {MAX_CLAIMS_PER_REQUEST})."
                )
            dup_avail = find_duplicate_ids(self.available_claim_ids)
            if dup_avail:
                raise ValueError(f"Duplicate available_claim_ids: {dup_avail}")

        if len(self.evidence_references) > MAX_EVIDENCE_ITEMS_PER_REQUEST:
            raise ValueError(
                f"Too many evidence_references (max {MAX_EVIDENCE_ITEMS_PER_REQUEST})."
            )
        dup_ev = find_duplicate_ids(e.evidence_id for e in self.evidence_references)
        if dup_ev:
            raise ValueError(f"Duplicate evidence_id(s) in evidence_references: {dup_ev}")
        return self
