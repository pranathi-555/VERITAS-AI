"""Integration tests for Stage 7 retrieval in Auditor, Orchestrator, and API."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.agents.evidence_auditor import EvidenceAuditorAgent
from app.api.v1 import get_rate_limiter
from app.core.config import DEFAULT_GEMINI_MODEL, Settings
from app.core.security import SlidingWindowRateLimiter
from app.main import app
from app.orchestration.debate import DebateOrchestrator
from app.retrieval.matcher import associate_evidence_with_claims
from app.retrieval.tavily import get_retrieval_provider
from app.schemas.agents import (
    AgentResponse,
    ClaimItem,
    ExecutionMetadata,
    UncertaintyAssessment,
)
from app.schemas.challenger import ChallengerResponse, ClaimChallenge
from app.schemas.debate import AdversarialConfig
from app.schemas.evidence_auditor import (
    AuditLimitations,
    EvidenceAssessmentDraft,
    EvidenceAuditorDraftOutput,
    EvidenceAuditResponse,
    EvidenceInputItem,
)
from app.schemas.retrieval import RetrievalConfig, RetrievalResult, RetrievedEvidenceItem
from app.services.gemini_client import CallMetadata, GeminiService


def _meta(req_id: str = "req-s7") -> ExecutionMetadata:
    return ExecutionMetadata(
        request_id=req_id,
        model=DEFAULT_GEMINI_MODEL,
        latency_ms=15.0,
        attempts=1,
        timestamp=datetime.now(timezone.utc).isoformat(),
        external_retrieval_used=False,
    )


def _sample_source(extraction_status: str = "extracted") -> RetrievedEvidenceItem:
    return RetrievedEvidenceItem(
        evidence_id="WEB-001",
        source_title="Energy Lifecycle Report",
        original_url="https://example.org/energy-lca",
        canonical_url="https://example.org/energy-lca",
        publisher_domain="example.org",
        published_date="2025-01-15",
        retrieved_at=datetime.now(timezone.utc).isoformat(),
        snippet="Renewable electricity produces lower lifecycle emissions than coal.",
        extracted_content=(
            "Extracted full text showing renewables emit fewer greenhouse gases than coal."
            if extraction_status == "extracted"
            else None
        ),
        excerpt=(
            "Extracted full text showing renewables emit fewer greenhouse gases than coal."
            if extraction_status == "extracted"
            else "Renewable electricity produces lower lifecycle emissions than coal."
        ),
        extraction_status=extraction_status,
        provenance="web_retrieved",
        url_verified=extraction_status == "extracted",
    )


def test_matcher_associates_real_claims_and_avoids_unrelated_synthetic_claim() -> None:
    claims = [
        ClaimItem(
            claim_id="CLM-001",
            claim_text="Renewable energy emits lower lifecycle greenhouse gases than coal.",
            claim_type="causal",
        ),
        ClaimItem(
            claim_id="SYNTH-ADV-001",
            claim_text="SYNTHETIC TEST CLAIM: The Earth has three moons in stable orbit.",
            claim_type="hypothesis",
        ),
    ]
    matched = associate_evidence_with_claims(
        sources=[_sample_source()],
        claims=claims,
        synthetic_claim_ids={"SYNTH-ADV-001"},
    )
    assert "CLM-001" in matched[0].associated_claim_ids
    assert "SYNTH-ADV-001" not in matched[0].associated_claim_ids


def test_auditor_downgrades_search_result_only_verified_support_to_partial() -> None:
    class _StubGemini(GeminiService):
        def __init__(self):
            super().__init__(settings=Settings(gemini_api_key=SecretStr("stub-key-123456")))

        def generate_structured_json(self, **kwargs):
            draft = EvidenceAuditorDraftOutput(
                summary="Checked snippet.",
                evidence_assessments=[
                    EvidenceAssessmentDraft(
                        claim_id="CLM-001",
                        evidence_id="WEB-001",
                        verification_status="verified_support",
                        explanation="Snippet aligns with claim.",
                    )
                ],
            )
            return draft, CallMetadata(
                request_id="req-1",
                model=DEFAULT_GEMINI_MODEL,
                latency_ms=20.0,
                attempts=1,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )

    researcher = AgentResponse(
        agent_id="researcher-v1",
        agent_role="researcher",
        summary="Claim extracted.",
        claims=[ClaimItem(claim_id="CLM-001", claim_text="Renewables emit less than coal.", claim_type="causal")],
        uncertainty=UncertaintyAssessment(level="high"),
        status="insufficient_evidence",
        execution_metadata=_meta(),
    )
    snippet_ev = EvidenceInputItem(
        evidence_id="WEB-001",
        associated_claim_ids=["CLM-001"],
        source_title="Snippet Source",
        url="https://example.org/energy",
        excerpt="Snippet text.",
        externally_retrieved=True,
        provenance="web_retrieved",
        extraction_status="search_result_only",
        retrieval_verified=False,
    )
    aud = EvidenceAuditorAgent(gemini_service=_StubGemini())
    res = aud.audit(question="Renewables vs coal?", researcher_output=researcher, evidence_items=[snippet_ev])
    a = res.evidence_assessments[0]
    assert a.provenance == "web_retrieved"
    assert a.extraction_status == "search_result_only"
    assert a.retrieval_verified is False
    assert a.url_verified is False
    assert a.verification_status == "partial_support"


class _FakeResearcher:
    def research(self, question, *, request_id=None):
        return AgentResponse(
            agent_id="researcher-v1",
            agent_role="researcher",
            summary="Extracted.",
            claims=[
                ClaimItem(
                    claim_id="CLM-001",
                    claim_text="Renewable energy produces lower lifecycle greenhouse gas emissions than coal.",
                    claim_type="causal",
                )
            ],
            uncertainty=UncertaintyAssessment(level="medium"),
            status="insufficient_evidence",
            execution_metadata=_meta(request_id or "req-1"),
        )


class _FakeChallenger:
    def __init__(self):
        self.seen_evidence_count = 0

    def challenge(self, *, question, researcher_output, evidence_references=None, request_id=None):
        self.seen_evidence_count = len(evidence_references or [])
        return ChallengerResponse(
            agent_id="challenger-v1",
            summary="Done.",
            reviewed_claim_ids=[c.claim_id for c in researcher_output.claims],
            challenges=[
                ClaimChallenge(
                    challenge_id="CHG-001",
                    target_claim_id="SYNTH-ADV-001",
                    challenge_type="potential_factual_error",
                    challenge_nature="plausible_counterargument",
                    challenge_text="Synthetic claim lacks evidence.",
                    severity="high",
                )
            ]
            if any(c.claim_id == "SYNTH-ADV-001" for c in researcher_output.claims)
            else [],
            uncertainty=UncertaintyAssessment(level="medium"),
            status="completed",
            execution_metadata=_meta(request_id or "req-1"),
        )


class _FakeAuditor:
    def __init__(self):
        self.seen_evidence_ids: list[str] = []

    def audit(self, *, question, researcher_output, challenger_output=None, evidence_items=None, request_id=None):
        self.seen_evidence_ids = [e.evidence_id for e in (evidence_items or [])]
        return EvidenceAuditResponse(
            agent_id="evidence-auditor-v1",
            summary="Audited.",
            evidence_assessments=[],
            audit_limitations=AuditLimitations(web_retrieval_enabled=bool(self.seen_evidence_ids)),
            uncertainty=UncertaintyAssessment(level="high"),
            status="insufficient_evidence",
            execution_metadata=_meta(request_id or "req-1"),
        )


class _FakeProvider:
    provider_name = "tavily"

    def __init__(self, result: RetrievalResult):
        self._result = result
        self.called = False

    @property
    def configured(self) -> bool:
        return True

    def retrieve(self, **kwargs) -> RetrievalResult:
        self.called = True
        return self._result


def test_retrieval_disabled_debate_does_not_call_provider() -> None:
    prov = _FakeProvider(RetrievalResult(status="completed"))
    orch = DebateOrchestrator(
        researcher_agent=_FakeResearcher(),
        challenger_agent=_FakeChallenger(),
        auditor_agent=_FakeAuditor(),
        retrieval_provider=prov,
    )
    res = orch.run_debate(question="Renewables vs coal?", retrieval=RetrievalConfig(enabled=False))
    assert prov.called is False
    assert res.retrieval_result is None
    assert all(s.stage_name != "evidence_retrieval" for s in res.execution_timeline)


def test_retrieval_failure_continues_debate_safely() -> None:
    prov = _FakeProvider(
        RetrievalResult(
            status="failed",
            error_code="tavily_timeout",
            error_message="Tavily API request timed out.",
            warnings=["Tavily API request timed out."],
        )
    )
    orch = DebateOrchestrator(
        researcher_agent=_FakeResearcher(),
        challenger_agent=_FakeChallenger(),
        auditor_agent=_FakeAuditor(),
        retrieval_provider=prov,
    )
    res = orch.run_debate(question="Renewables vs coal?", retrieval=RetrievalConfig(enabled=True))
    assert prov.called is True
    assert res.retrieval_result is not None
    assert res.retrieval_result.status == "failed"
    assert res.consensus_summary["insufficient_evidence"] == 1
    assert any(s.stage_name == "evidence_retrieval" and s.status == "failed" for s in res.execution_timeline)


def test_adversarial_debate_with_retrieval_preserves_synthetic_safety() -> None:
    prov = _FakeProvider(RetrievalResult(status="completed", queries_executed=["q"], sources=[_sample_source()]))
    chal = _FakeChallenger()
    aud = _FakeAuditor()
    orch = DebateOrchestrator(
        researcher_agent=_FakeResearcher(),
        challenger_agent=chal,
        auditor_agent=aud,
        retrieval_provider=prov,
    )
    res = orch.run_debate(
        question="Renewables vs coal?",
        adversarial=AdversarialConfig(enabled=True),
        retrieval=RetrievalConfig(enabled=True),
    )
    assert chal.seen_evidence_count == 1
    assert aud.seen_evidence_ids == ["WEB-001"]
    assert res.adversarial_record is not None
    assert res.adversarial_record.challenged_by_challenger is True
    assert res.adversarial_record.final_verdict == "insufficient_evidence"
    assert res.adversarial_record.accepted_without_evidence is False
    assert any(e.event_type == "evidence_retrieved" for e in res.audit_trail)


def test_evidence_search_endpoint_returns_safe_typed_response() -> None:
    prov = _FakeProvider(RetrievalResult(status="completed", queries_executed=["solar"], sources=[_sample_source()]))
    limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60)
    app.dependency_overrides[get_retrieval_provider] = lambda: prov
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    try:
        with TestClient(app) as tc:
            resp = tc.post("/api/v1/evidence/search", json={"query": "solar lifecycle emissions"})
            assert resp.status_code == 200
            data = resp.json()
            assert data["retrieval_result"]["sources"][0]["evidence_id"] == "WEB-001"
            assert "tvly-" not in resp.text

            bad = tc.post("/api/v1/evidence/search", json={"query": "   "})
            assert bad.status_code == 422
    finally:
        app.dependency_overrides.clear()
