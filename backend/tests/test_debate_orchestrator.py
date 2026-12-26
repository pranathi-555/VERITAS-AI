"""Unit tests for DebateOrchestrator execution order, failures, and audit trail."""

from __future__ import annotations

import asyncio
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
from app.schemas.evidence_auditor import (
    AuditLimitations,
    EvidenceAssessment,
    EvidenceAuditResponse,
    EvidenceInputItem,
)
from app.services.gemini_client import GeminiTimeoutError


def _meta(req_id: str) -> ExecutionMetadata:
    return ExecutionMetadata(
        request_id=req_id,
        model=DEFAULT_GEMINI_MODEL,
        latency_ms=25.0,
        attempts=1,
        timestamp=datetime.now(timezone.utc).isoformat(),
        external_retrieval_used=False,
    )


class _FakeResearcher:
    def __init__(self, call_log: list[str], *, claims=None, error=None) -> None:
        self.call_log = call_log
        self.claims = claims if claims is not None else [
            ClaimItem(claim_id="CLM-001", claim_text="Claim one.", claim_type="factual"),
            ClaimItem(claim_id="CLM-002", claim_text="Claim two.", claim_type="causal"),
        ]
        self.error = error

    def research(self, question: str, *, request_id=None) -> AgentResponse:
        self.call_log.append("researcher")
        if self.error:
            raise self.error
        return AgentResponse(
            agent_id="researcher-v1",
            agent_role="researcher",
            summary="Two claims extracted.",
            claims=self.claims,
            uncertainty=UncertaintyAssessment(level="high"),
            status="insufficient_evidence",
            execution_metadata=_meta(request_id or "req-1"),
        )


class _FakeChallenger:
    def __init__(self, call_log: list[str], *, challenges=None, error=None) -> None:
        self.call_log = call_log
        self.challenges = challenges or []
        self.error = error
        self.received_claim_ids: list[str] = []

    def challenge(self, *, question, researcher_output, evidence_references=None, request_id=None):
        self.call_log.append("challenger")
        self.received_claim_ids = [c.claim_id for c in researcher_output.claims]
        if self.error:
            raise self.error
        return ChallengerResponse(
            agent_id="challenger-v1",
            summary="Challenge complete.",
            reviewed_claim_ids=self.received_claim_ids,
            challenges=self.challenges,
            uncertainty=UncertaintyAssessment(level="medium"),
            status="completed",
            execution_metadata=_meta(request_id or "req-1"),
        )


class _FakeAuditor:
    def __init__(self, call_log: list[str], *, assessments=None, error=None) -> None:
        self.call_log = call_log
        self.assessments = assessments or []
        self.error = error
        self.received_challenger = None

    def audit(self, *, question, researcher_output, challenger_output=None, evidence_items=None, request_id=None):
        self.call_log.append("evidence_auditor")
        self.received_challenger = challenger_output
        if self.error:
            raise self.error
        return EvidenceAuditResponse(
            agent_id="evidence-auditor-v1",
            summary="Audit complete.",
            evidence_assessments=self.assessments,
            audit_limitations=AuditLimitations(),
            uncertainty=UncertaintyAssessment(level="medium"),
            status="completed" if self.assessments else "insufficient_evidence",
            execution_metadata=_meta(request_id or "req-1"),
        )


def test_orchestrator_runs_agents_in_order_and_passes_outputs() -> None:
    log: list[str] = []
    r = _FakeResearcher(log)
    c = _FakeChallenger(log)
    a = _FakeAuditor(
        log,
        assessments=[
            EvidenceAssessment(
                assessment_id="AUD-001",
                claim_id="CLM-001",
                evidence_id="EV-1",
                source_identifiable=True,
                source_title="Study",
                url="https://example.org/study",
                url_verified=False,
                excerpt_available=True,
                excerpt="Supports claim one.",
                verification_status="verified_support",
                explanation="Direct support.",
                confidence=0.8,
            )
        ],
    )
    orch = DebateOrchestrator(researcher_agent=r, challenger_agent=c, auditor_agent=a)
    res = orch.run_debate(
        question="Test question?",
        evidence_items=[
            EvidenceInputItem(
                evidence_id="EV-1",
                associated_claim_ids=["CLM-001"],
                source_title="Study",
                url="https://example.org/study",
                excerpt="Supports claim one.",
            )
        ],
    )

    assert log == ["researcher", "challenger", "evidence_auditor"]
    assert c.received_claim_ids == ["CLM-001", "CLM-002"]
    assert a.received_challenger is not None
    assert res.overall_status == "completed_with_limitations"  # unverified URL limitation preserved
    assert res.consensus_summary["accepted"] == 1
    assert res.consensus_summary["insufficient_evidence"] == 1
    # Check chronological event sequence
    event_types = [e.event_type for e in res.audit_trail]
    assert event_types == [
        "debate_started",
        "stage_completed",
        "stage_completed",
        "stage_completed",
        "consensus_calculated",
        "debate_completed",
    ]
    assert all(e.debate_id == res.debate_id for e in res.audit_trail)


def test_empty_evidence_completes_with_insufficient_evidence_verdicts() -> None:
    log: list[str] = []
    orch = DebateOrchestrator(
        researcher_agent=_FakeResearcher(log),
        challenger_agent=_FakeChallenger(log),
        auditor_agent=_FakeAuditor(log),
    )
    res = orch.run_debate(question="Question with no evidence?", evidence_items=[])
    assert res.overall_status == "completed"
    assert res.consensus_summary["insufficient_evidence"] == 2


def test_researcher_failure_skips_downstream_and_marks_failed() -> None:
    log: list[str] = []
    orch = DebateOrchestrator(
        researcher_agent=_FakeResearcher(log, error=GeminiTimeoutError("Timed out.")),
        challenger_agent=_FakeChallenger(log),
        auditor_agent=_FakeAuditor(log),
    )
    res = orch.run_debate(question="Question?")
    assert log == ["researcher"]
    assert res.overall_status == "failed"
    assert [s.status for s in res.execution_timeline] == [
        "failed",
        "skipped",
        "skipped",
        "skipped",
    ]
    assert any(e.event_type == "stage_failed" for e in res.audit_trail)


def test_challenger_timeout_and_auditor_failure_mark_partial() -> None:
    log1: list[str] = []
    orch1 = DebateOrchestrator(
        researcher_agent=_FakeResearcher(log1),
        challenger_agent=_FakeChallenger(log1, error=GeminiTimeoutError("Timed out.")),
        auditor_agent=_FakeAuditor(log1),
    )
    res1 = orch1.run_debate(question="Q?")
    assert res1.overall_status == "partial"
    assert any(s.stage_name == "challenger" and s.status == "failed" for s in res1.execution_timeline)

    log2: list[str] = []
    orch2 = DebateOrchestrator(
        researcher_agent=_FakeResearcher(log2),
        challenger_agent=_FakeChallenger(log2),
        auditor_agent=_FakeAuditor(log2, error=RuntimeError("boom")),
    )
    res2 = orch2.run_debate(question="Q?")
    assert res2.overall_status == "partial"
    assert all(v.verdict == "unresolved" for v in res2.verdicts)


def test_cancellation_recorded_cleanly_in_audit_trail() -> None:
    log: list[str] = []
    orch = DebateOrchestrator(
        researcher_agent=_FakeResearcher(log, error=asyncio.CancelledError()),
        challenger_agent=_FakeChallenger(log),
        auditor_agent=_FakeAuditor(log),
    )
    res = orch.run_debate(question="Cancelled?")
    assert res.overall_status == "failed"
    assert res.execution_timeline[0].status == "cancelled"
    assert any(e.event_type == "stage_cancelled" for e in res.audit_trail)
