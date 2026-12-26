"""API tests for POST /api/v1/agents/audit."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest

from app.api.v1 import get_rate_limiter
from app.core.config import DEFAULT_GEMINI_MODEL, Settings
from app.core.security import SlidingWindowRateLimiter
from app.main import app
from app.schemas.evidence_auditor import (
    EvidenceAssessmentDraft,
    EvidenceAuditorDraftOutput,
)
from app.services.gemini_client import (
    CallMetadata,
    GeminiConfigurationError,
    GeminiQuotaError,
    GeminiService,
    GeminiTimeoutError,
    get_gemini_service,
)


def _researcher_json() -> dict:
    return {
        "agent_id": "researcher-v1",
        "agent_role": "researcher",
        "summary": "Initial claims extracted.",
        "claims": [
            {
                "claim_id": "CLM-001",
                "claim_text": "Solar panel efficiency increased in recent years.",
                "claim_type": "factual",
                "supporting_evidence": [],
                "contradicting_evidence": [],
                "verification_status": "needs_evidence",
                "is_hypothesis": False,
                "needed_evidence": ["NREL chart"],
            }
        ],
        "evidence_references": [],
        "challenges": [],
        "uncertainty": {
            "level": "high",
            "reasons": ["No retrieval."],
            "missing_evidence": [],
            "assumptions": [],
            "recommended_checks": [],
        },
        "status": "insufficient_evidence",
        "execution_metadata": {
            "request_id": "req-r1",
            "model": DEFAULT_GEMINI_MODEL,
            "latency_ms": 100.0,
            "attempts": 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "external_retrieval_used": False,
            "prompt_injection_signals": [],
            "sanitized_markup_detected": False,
            "guardrail_notes": [],
        },
    }


def _evidence_json() -> list[dict]:
    return [
        {
            "evidence_id": "EV-001",
            "associated_claim_ids": ["CLM-001"],
            "source_title": "NREL Best Research-Cell Efficiency Chart",
            "url": "https://www.nrel.gov/pv/cell-efficiency.html",
            "excerpt": "Multi-junction cell efficiency records increased from 2015 to 2025.",
            "source_type": "government_report",
            "externally_retrieved": False,
        }
    ]


class _StubGeminiService(GeminiService):
    def __init__(self, *, draft=None, error=None) -> None:
        super().__init__(settings=Settings(gemini_api_key=SecretStr("AIzaSyHiddenAuditKey012345")))
        self._draft = draft
        self._error = error

    def generate_structured_json(self, **kwargs):
        if self._error is not None:
            raise self._error
        return self._draft, CallMetadata(
            request_id=kwargs.get("request_id") or "req-aud",
            model=DEFAULT_GEMINI_MODEL,
            latency_ms=51.0,
            attempts=1,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )


@pytest.fixture
def client():
    limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def test_audit_endpoint_success(client: TestClient) -> None:
    draft = EvidenceAuditorDraftOutput(
        summary="One excerpt directly supports CLM-001 (URL unverified).",
        evidence_assessments=[
            EvidenceAssessmentDraft(
                claim_id="CLM-001",
                evidence_id="EV-001",
                verification_status="verified_support",
                explanation="Excerpt documents rising cell efficiency records.",
                confidence=0.85,
            )
        ],
    )
    app.dependency_overrides[get_gemini_service] = lambda: _StubGeminiService(draft=draft)

    resp = client.post(
        "/api/v1/agents/audit",
        json={
            "question": "Did solar efficiency improve?",
            "researcher_output": _researcher_json(),
            "evidence_items": _evidence_json(),
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["agent_role"] == "evidence_auditor"
    assert data["status"] == "completed"
    assert data["evidence_assessments"][0]["url_verified"] is False
    assert data["claim_summaries"][0]["supporting_count"] == 1
    assert data["audit_limitations"]["independent_source_verification_available"] is False
    assert resp.headers.get("X-Request-ID")
    assert "AIzaSyHiddenAuditKey012345" not in resp.text


def test_audit_endpoint_empty_evidence_returns_insufficient_evidence(
    client: TestClient,
) -> None:
    app.dependency_overrides[get_gemini_service] = lambda: _StubGeminiService(
        error=GeminiConfigurationError("Should not even be called when evidence is empty.")
    )
    resp = client.post(
        "/api/v1/agents/audit",
        json={
            "question": "Did solar efficiency improve?",
            "researcher_output": _researcher_json(),
            "evidence_items": [],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "insufficient_evidence"
    assert data["evidence_assessments"] == []


def test_audit_endpoint_rejects_empty_oversized_and_invalid_inputs(
    client: TestClient,
) -> None:
    assert (
        client.post(
            "/api/v1/agents/audit",
            json={"question": "", "researcher_output": _researcher_json()},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/agents/audit",
            json={"question": "x" * 2001, "researcher_output": _researcher_json()},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/agents/audit",
            json={
                "question": "Valid?",
                "researcher_output": _researcher_json(),
                "evidence_items": [{"evidence_id": "E1", "excerpt": "z" * 4001}],
            },
        ).status_code
        == 422
    )


def _override(value):
    return lambda: value


def test_audit_endpoint_safe_errors_and_rate_limiting() -> None:
    for err, expected in [
        (GeminiConfigurationError("Missing key."), 503),
        (GeminiQuotaError("Quota exceeded."), 429),
        (GeminiTimeoutError("Timed out."), 504),
    ]:
        limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60)
        app.dependency_overrides[get_rate_limiter] = _override(limiter)
        app.dependency_overrides[get_gemini_service] = _override(_StubGeminiService(error=err))
        try:
            with TestClient(app) as tc:
                resp = tc.post(
                    "/api/v1/agents/audit",
                    json={
                        "question": "Valid?",
                        "researcher_output": _researcher_json(),
                        "evidence_items": _evidence_json(),
                    },
                )
                assert resp.status_code == expected
                assert "AIza" not in resp.text
        finally:
            app.dependency_overrides.clear()

    tight = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
    app.dependency_overrides[get_rate_limiter] = lambda: tight
    app.dependency_overrides[get_gemini_service] = lambda: _StubGeminiService(
        draft=EvidenceAuditorDraftOutput(summary="Ok.", evidence_assessments=[])
    )
    try:
        with TestClient(app) as tc:
            body = {
                "question": "Valid?",
                "researcher_output": _researcher_json(),
                "evidence_items": _evidence_json(),
            }
            assert tc.post("/api/v1/agents/audit", json=body).status_code == 200
            second = tc.post("/api/v1/agents/audit", json=body)
            assert second.status_code == 429
            assert second.json()["error_code"] == "rate_limit_exceeded"
    finally:
        app.dependency_overrides.clear()
