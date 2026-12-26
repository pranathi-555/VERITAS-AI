"""Unit tests for the deterministic Python consensus engine (Stage 4)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.consensus.engine import evaluate_consensus
from app.core.config import DEFAULT_GEMINI_MODEL
from app.schemas.agents import (
    AgentResponse,
    ClaimItem,
    ExecutionMetadata,
    UncertaintyAssessment,
)
from app.schemas.challenger import ChallengerResponse, ClaimChallenge
from app.schemas.evidence_auditor import (
    AuditLimitations,
    EvidenceAssessment,
    EvidenceAuditResponse,
)


def _exec_meta(req_id: str = "req-1") -> ExecutionMetadata:
    return ExecutionMetadata(
        request_id=req_id,
        model=DEFAULT_GEMINI_MODEL,
        latency_ms=10.0,
        attempts=1,
        timestamp=datetime.now(timezone.utc).isoformat(),
        external_retrieval_used=False,
    )


def _researcher(claims: list[ClaimItem]) -> AgentResponse:
    return AgentResponse(
        agent_id="researcher-v1",
        agent_role="researcher",
        summary="Claims extracted.",
        claims=claims,
        uncertainty=UncertaintyAssessment(level="medium"),
        status="completed",
        execution_metadata=_exec_meta(),
    )


def _challenger(challenges: list[ClaimChallenge]) -> ChallengerResponse:
    return ChallengerResponse(
        agent_id="challenger-v1",
        summary="Challenges produced.",
        challenges=challenges,
        uncertainty=UncertaintyAssessment(level="medium"),
        status="completed",
        execution_metadata=_exec_meta(),
    )


def _auditor(assessments: list[EvidenceAssessment]) -> EvidenceAuditResponse:
    return EvidenceAuditResponse(
        agent_id="evidence-auditor-v1",
        summary="Evidence audited.",
        evidence_assessments=assessments,
        audit_limitations=AuditLimitations(),
        uncertainty=UncertaintyAssessment(level="medium"),
        status="completed",
        execution_metadata=_exec_meta(),
    )


def _claim(cid: str = "CLM-001", text: str = "Exercise reduces BP.") -> ClaimItem:
    return ClaimItem(claim_id=cid, claim_text=text, claim_type="causal")


def _assessment(
    ev_id: str,
    status: str,
    *,
    claim_id: str = "CLM-001",
    identifiable: bool = True,
    excerpt_available: bool = True,
    url: str | None = "https://example.org/doc",
) -> EvidenceAssessment:
    return EvidenceAssessment(
        assessment_id=f"AUD-{ev_id}",
        claim_id=claim_id,
        evidence_id=ev_id,
        source_identifiable=identifiable,
        source_title="Source" if identifiable else "",
        url=url,
        url_verified=False,
        excerpt_available=excerpt_available,
        excerpt="Direct excerpt text." if excerpt_available else None,
        verification_status=status,
        explanation="Audit explanation.",
        confidence=0.8,
    )


def _challenge(
    ch_id: str = "CHG-001",
    *,
    claim_id: str = "CLM-001",
    severity: str = "medium",
    ctype: str = "missing_evidence",
    nature: str = "plausible_counterargument",
    is_refutation: bool = False,
) -> ClaimChallenge:
    return ClaimChallenge(
        challenge_id=ch_id,
        target_claim_id=claim_id,
        challenge_type=ctype,
        challenge_nature=nature,
        challenge_text="Challenge text.",
        severity=severity,
        confidence=0.7,
        is_refutation=is_refutation,
    )


def test_supported_claim_is_accepted_and_preserves_unverified_url_limitation() -> None:
    res = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([]),
        auditor_output=_auditor([_assessment("EV-1", "verified_support")]),
    )
    v = res.verdicts[0]
    assert v.verdict == "accepted"
    assert v.rule_id == "RULE-ACCEPT-SUPPORTED"
    assert v.supporting_evidence_ids == ["EV-1"]
    assert any("URL verification" in lim for lim in v.limitations)
    assert res.summary["accepted"] == 1


def test_verified_contradicting_evidence_rejects_claim() -> None:
    res = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([]),
        auditor_output=_auditor([_assessment("EV-2", "contradicts_claim")]),
    )
    v = res.verdicts[0]
    assert v.verdict == "rejected"
    assert v.rule_id == "RULE-REJECT-CONTRADICTED"
    assert v.contradicting_evidence_ids == ["EV-2"]


def test_conflicting_evidence_marks_claim_contested() -> None:
    res = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([]),
        auditor_output=_auditor(
            [
                _assessment("EV-1", "verified_support"),
                _assessment("EV-2", "contradicts_claim"),
            ]
        ),
    )
    v = res.verdicts[0]
    assert v.verdict == "contested"
    assert v.rule_id == "RULE-CONTESTED-CONFLICTING-EVIDENCE"


def test_high_severity_challenge_vs_support_marks_contested() -> None:
    res = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([_challenge(severity="high")]),
        auditor_output=_auditor([_assessment("EV-1", "verified_support")]),
    )
    v = res.verdicts[0]
    assert v.verdict == "contested"
    assert v.rule_id == "RULE-CONTESTED-CHALLENGE-VS-SUPPORT"


def test_plausible_counterargument_and_challenger_disagreement_without_evidence() -> None:
    res = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger(
            [_challenge(severity="high", ctype="potential_factual_error")]
        ),
        auditor_output=_auditor([]),
    )
    v = res.verdicts[0]
    assert v.verdict == "insufficient_evidence"
    assert v.rule_id == "RULE-INSUFFICIENT-NO-EVIDENCE"
    assert "not proof" in v.explanation.lower()


def test_no_evidence_irrelevant_and_unverified_source_outcomes() -> None:
    no_ev = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([]),
        auditor_output=_auditor([]),
    )
    assert no_ev.verdicts[0].verdict == "insufficient_evidence"

    irr = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([]),
        auditor_output=_auditor([_assessment("EV-IRR", "irrelevant")]),
    )
    assert irr.verdicts[0].verdict == "insufficient_evidence"

    unver = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([]),
        auditor_output=_auditor(
            [_assessment("EV-U", "unverified_source", excerpt_available=False)]
        ),
    )
    assert unver.verdicts[0].verdict == "insufficient_evidence"

    # Unverified source + material challenge -> unresolved
    unver_chal = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([_challenge(severity="medium")]),
        auditor_output=_auditor(
            [_assessment("EV-U", "unverified_source", excerpt_available=False)]
        ),
    )
    assert unver_chal.verdicts[0].verdict == "unresolved"


def test_missing_excerpt_cannot_accept_even_if_labeled_verified_support() -> None:
    res = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([]),
        auditor_output=_auditor(
            [_assessment("EV-NOEX", "verified_support", excerpt_available=False)]
        ),
    )
    assert res.verdicts[0].verdict == "insufficient_evidence"
    assert res.verdicts[0].unverified_evidence_ids == ["EV-NOEX"]


def test_agent_failures_never_become_agreement_or_acceptance() -> None:
    r_failed = evaluate_consensus(
        researcher_output=None,
        challenger_output=None,
        auditor_output=None,
    )
    assert r_failed.verdicts == []

    a_failed = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=_challenger([]),
        auditor_output=None,
        auditor_succeeded=False,
    )
    assert a_failed.verdicts[0].verdict == "unresolved"
    assert a_failed.verdicts[0].rule_id == "RULE-UNRESOLVED-AUDITOR-FAILED"

    c_failed = evaluate_consensus(
        researcher_output=_researcher([_claim()]),
        challenger_output=None,
        auditor_output=_auditor([_assessment("EV-1", "verified_support")]),
        challenger_succeeded=False,
    )
    assert c_failed.verdicts[0].verdict == "unresolved"
    assert c_failed.verdicts[0].rule_id == "RULE-UNRESOLVED-CHALLENGER-FAILED-WITH-SUPPORT"


def test_unknown_claim_ids_flagged_and_duplicate_claim_ids_rejected() -> None:
    res = evaluate_consensus(
        researcher_output=_researcher([_claim("CLM-001")]),
        challenger_output=_challenger([_challenge(claim_id="CLM-UNKNOWN")]),
        auditor_output=_auditor([_assessment("EV-1", "irrelevant", claim_id="CLM-GHOST")]),
    )
    assert res.flagged_unknown_claim_ids == ["CLM-GHOST", "CLM-UNKNOWN"]

    with pytest.raises(ValueError, match="Duplicate claim_id"):
        evaluate_consensus(
            researcher_output=_researcher([_claim("CLM-001"), _claim("CLM-001")]),
            challenger_output=_challenger([]),
            auditor_output=_auditor([]),
        )


def test_deterministic_repeatability_and_no_majority_vote_shortcut() -> None:
    # Even if Researcher and Challenger both have zero objections,
    # zero supporting evidence must NEVER result in 'accepted'.
    r = _researcher([_claim()])
    c = _challenger([])
    a = _auditor([])
    out1 = evaluate_consensus(researcher_output=r, challenger_output=c, auditor_output=a)
    out2 = evaluate_consensus(researcher_output=r, challenger_output=c, auditor_output=a)
    assert out1.model_dump() == out2.model_dump()
    assert out1.verdicts[0].verdict == "insufficient_evidence"
