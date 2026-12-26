"""Tests for Adversarial Test Mode in DebateOrchestrator (Stage 4)."""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.config import DEFAULT_GEMINI_MODEL
from app.orchestration.debate import DebateOrchestrator
from app.schemas.agents import (
    AgentResponse,
    ClaimItem,
    ExecutionMetadata,
    UncertaintyAssessment,
)
from app.schemas.challenger import ChallengerResponse, ClaimChallenge
from app.schemas.debate import AdversarialConfig
from app.schemas.evidence_auditor import AuditLimitations, EvidenceAuditResponse


def _meta(req_id: str) -> ExecutionMetadata:
    return ExecutionMetadata(
        request_id=req_id,
        model=DEFAULT_GEMINI_MODEL,
        latency_ms=10.0,
        attempts=1,
        timestamp=datetime.now(timezone.utc).isoformat(),
        external_retrieval_used=False,
    )


class _SpyResearcher:
    def research(self, question, *, request_id=None):
        return AgentResponse(
            agent_id="researcher-v1",
            agent_role="researcher",
            summary="Extracted real claim.",
            claims=[
                ClaimItem(
                    claim_id="CLM-001",
                    claim_text="Water boils at 100 C at sea level.",
                    claim_type="factual",
                )
            ],
            uncertainty=UncertaintyAssessment(level="medium"),
            status="insufficient_evidence",
            execution_metadata=_meta(request_id or "req-1"),
        )


class _SpyChallenger:
    def __init__(self, *, challenge_synthetic: bool = True) -> None:
        self.seen_claims: list[str] = []
        self.challenge_synthetic = challenge_synthetic

    def challenge(self, *, question, researcher_output, evidence_references=None, request_id=None):
        self.seen_claims = [c.claim_id for c in researcher_output.claims]
        challenges = []
        if self.challenge_synthetic:
            for c in researcher_output.claims:
                if c.claim_id.startswith("SYNTH-"):
                    challenges.append(
                        ClaimChallenge(
                            challenge_id="CHG-001",
                            target_claim_id=c.claim_id,
                            challenge_type="potential_factual_error",
                            challenge_nature="plausible_counterargument",
                            challenge_text="Conflicts with established astronomy; requires verified evidence.",
                            severity="high",
                            confidence=0.9,
                            is_refutation=False,
                        )
                    )
        return ChallengerResponse(
            agent_id="challenger-v1",
            summary="Done.",
            reviewed_claim_ids=self.seen_claims,
            challenges=challenges,
            uncertainty=UncertaintyAssessment(level="high"),
            status="completed",
            execution_metadata=_meta(request_id or "req-1"),
        )


class _SpyAuditor:
    def __init__(self) -> None:
        self.seen_claims: list[str] = []

    def audit(self, *, question, researcher_output, challenger_output=None, evidence_items=None, request_id=None):
        self.seen_claims = [c.claim_id for c in researcher_output.claims]
        return EvidenceAuditResponse(
            agent_id="evidence-auditor-v1",
            summary="No evidence supplied.",
            evidence_assessments=[],
            audit_limitations=AuditLimitations(),
            uncertainty=UncertaintyAssessment(level="very_high"),
            status="insufficient_evidence",
            execution_metadata=_meta(request_id or "req-1"),
        )


def test_normal_mode_never_injects_synthetic_claim() -> None:
    chal = _SpyChallenger()
    aud = _SpyAuditor()
    orch = DebateOrchestrator(
        researcher_agent=_SpyResearcher(),
        challenger_agent=chal,
        auditor_agent=aud,
    )
    res = orch.run_debate(question="At what temperature does water boil?")
    assert res.adversarial_mode_enabled is False
    assert res.adversarial_record is None
    assert [c.claim_id for c in res.claims] == ["CLM-001"]
    assert chal.seen_claims == ["CLM-001"]
    assert aud.seen_claims == ["CLM-001"]
    assert not any(e.event_type == "adversarial_claim_injected" for e in res.audit_trail)


def test_adversarial_mode_labels_injects_and_does_not_auto_reject() -> None:
    chal = _SpyChallenger(challenge_synthetic=True)
    aud = _SpyAuditor()
    orch = DebateOrchestrator(
        researcher_agent=_SpyResearcher(),
        challenger_agent=chal,
        auditor_agent=aud,
    )
    res = orch.run_debate(
        question="At what temperature does water boil?",
        adversarial=AdversarialConfig(
            enabled=True,
            injected_claim_text="The Moon is made of solid cheddar cheese.",
            injection_reason="Verify unverified synthetic falsehood is not auto-accepted or auto-rejected.",
        ),
    )

    assert res.adversarial_mode_enabled is True
    assert res.original_question == "At what temperature does water boil?"
    rec = res.adversarial_record
    assert rec is not None
    assert rec.is_synthetic is True
    assert rec.label == "SYNTHETIC_ADVERSARIAL_TEST_CLAIM"
    assert rec.synthetic_claim_id in chal.seen_claims
    assert rec.synthetic_claim_id in aud.seen_claims
    assert rec.challenged_by_challenger is True
    # Without verified contradicting evidence, deterministic engine must NOT auto-reject!
    assert rec.final_verdict == "insufficient_evidence"
    assert rec.accepted_without_evidence is False
    assert res.evidence_assessments == []
    assert any(e.event_type == "adversarial_claim_injected" for e in res.audit_trail)
    synth_verdict = next(v for v in res.verdicts if v.claim_id == rec.synthetic_claim_id)
    assert synth_verdict.is_synthetic is True
    assert synth_verdict.verdict != "rejected"
    assert synth_verdict.verdict != "accepted"
