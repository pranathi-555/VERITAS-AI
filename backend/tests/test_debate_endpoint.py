"""API tests for POST /api/v1/debate (mocked orchestrator)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
import pytest

from app.api.v1 import get_debate_orchestrator, get_rate_limiter
from app.core.config import DEFAULT_GEMINI_MODEL
from app.core.security import SlidingWindowRateLimiter
from app.main import app
from app.orchestration.debate import DebateOrchestrator
from app.schemas.agents import (
    AgentResponse,
    ClaimItem,
    ExecutionMetadata,
    UncertaintyAssessment,
)
from app.schemas.challenger import ChallengerResponse
from app.schemas.evidence_auditor import AuditLimitations, EvidenceAuditResponse
from app.services.gemini_client import GeminiTimeoutError


def _override(val):
    return lambda: val


def _meta(req_id: str) -> ExecutionMetadata:
    return ExecutionMetadata(
        request_id=req_id,
        model=DEFAULT_GEMINI_MODEL,
        latency_ms=12.0,
        attempts=1,
        timestamp=datetime.now(timezone.utc).isoformat(),
        external_retrieval_used=False,
    )


def _make_orchestrator(*, researcher_error=None) -> DebateOrchestrator:
    class _R:
        def research(self, question, *, request_id=None):
            if researcher_error:
                raise researcher_error
            return AgentResponse(
                agent_id="researcher-v1",
                agent_role="researcher",
                summary="Summary.",
                claims=[ClaimItem(claim_id="CLM-001", claim_text="Claim.", claim_type="factual")],
                uncertainty=UncertaintyAssessment(level="high"),
                status="insufficient_evidence",
                execution_metadata=_meta(request_id or "req-1"),
            )

    class _C:
        def challenge(self, *, question, researcher_output, evidence_references=None, request_id=None):
            return ChallengerResponse(
                agent_id="challenger-v1",
                summary="Challenged.",
                reviewed_claim_ids=[c.claim_id for c in researcher_output.claims],
                challenges=[],
                uncertainty=UncertaintyAssessment(level="medium"),
                status="completed",
                execution_metadata=_meta(request_id or "req-1"),
            )

    class _A:
        def audit(self, *, question, researcher_output, challenger_output=None, evidence_items=None, request_id=None):
            return EvidenceAuditResponse(
                agent_id="evidence-auditor-v1",
                summary="Audited.",
                evidence_assessments=[],
                audit_limitations=AuditLimitations(),
                uncertainty=UncertaintyAssessment(level="high"),
                status="insufficient_evidence",
                execution_metadata=_meta(request_id or "req-1"),
            )

    return DebateOrchestrator(researcher_agent=_R(), challenger_agent=_C(), auditor_agent=_A())


@pytest.fixture
def client():
    limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
    app.dependency_overrides[get_rate_limiter] = _override(limiter)
    app.dependency_overrides[get_debate_orchestrator] = _override(_make_orchestrator())
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def test_debate_endpoint_success(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/debate",
        json={"question": "Does regular aerobic exercise reduce resting blood pressure?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["debate_id"].startswith("DBT-")
    assert data["overall_status"] == "completed"
    assert data["consensus_summary"]["insufficient_evidence"] == 1
    assert data["adversarial_mode_enabled"] is False
    assert data["adversarial_record"] is None
    assert len(data["audit_trail"]) >= 5
    assert resp.headers.get("X-Request-ID")
    assert "AIza" not in resp.text


def test_debate_endpoint_validation_rejects_bad_inputs(client: TestClient) -> None:
    assert client.post("/api/v1/debate", json={"question": "   "}).status_code == 422
    assert client.post("/api/v1/debate", json={"question": "x" * 2001}).status_code == 422
    # Duplicate evidence IDs
    assert (
        client.post(
            "/api/v1/debate",
            json={
                "question": "Valid?",
                "evidence_items": [
                    {"evidence_id": "EV-1", "source_title": "A"},
                    {"evidence_id": "EV-1", "source_title": "B"},
                ],
            },
        ).status_code
        == 422
    )


def test_debate_endpoint_agent_failure_returns_failed_status_without_secrets(
    client: TestClient,
) -> None:
    app.dependency_overrides[get_debate_orchestrator] = _override(
        _make_orchestrator(researcher_error=GeminiTimeoutError("Timed out."))
    )
    resp = client.post("/api/v1/debate", json={"question": "Valid?"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_status"] == "failed"
    assert data["verdicts"] == []
    assert "traceback" not in resp.text.lower()


def test_debate_endpoint_rate_limiting() -> None:
    tight = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
    app.dependency_overrides[get_rate_limiter] = _override(tight)
    app.dependency_overrides[get_debate_orchestrator] = _override(_make_orchestrator())
    try:
        with TestClient(app) as tc:
            assert tc.post("/api/v1/debate", json={"question": "First?"}).status_code == 200
            second = tc.post("/api/v1/debate", json={"question": "Second?"})
            assert second.status_code == 429
            assert second.json()["error_code"] == "rate_limit_exceeded"
    finally:
        app.dependency_overrides.clear()
