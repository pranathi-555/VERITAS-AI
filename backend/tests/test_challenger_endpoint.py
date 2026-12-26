"""API tests for POST /api/v1/agents/challenge."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest

from app.api.v1 import get_rate_limiter
from app.core.config import DEFAULT_GEMINI_MODEL, Settings
from app.core.security import SlidingWindowRateLimiter
from app.main import app
from app.schemas.challenger import ChallengerDraftOutput, ClaimChallengeDraft
from app.services.gemini_client import (
    CallMetadata,
    GeminiAuthError,
    GeminiConfigurationError,
    GeminiQuotaError,
    GeminiService,
    GeminiTimeoutError,
    get_gemini_service,
)


def _researcher_json(claims=None) -> dict:
    return {
        "agent_id": "researcher-v1",
        "agent_role": "researcher",
        "summary": "Initial claims extracted.",
        "claims": claims
        if claims is not None
        else [
            {
                "claim_id": "CLM-001",
                "claim_text": "Solar panel efficiency increased in recent years.",
                "claim_type": "factual",
                "supporting_evidence": [],
                "contradicting_evidence": [],
                "verification_status": "needs_evidence",
                "is_hypothesis": False,
                "needed_evidence": ["NREL efficiency chart"],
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
            "latency_ms": 120.0,
            "attempts": 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "external_retrieval_used": False,
            "prompt_injection_signals": [],
            "sanitized_markup_detected": False,
            "guardrail_notes": [],
        },
    }


class _StubGeminiService(GeminiService):
    def __init__(self, *, draft=None, error=None) -> None:
        super().__init__(settings=Settings(gemini_api_key=SecretStr("AIzaSyHiddenTestKey012345")))
        self._draft = draft
        self._error = error

    def generate_structured_json(self, **kwargs):
        if self._error is not None:
            raise self._error
        return self._draft, CallMetadata(
            request_id=kwargs.get("request_id") or "req-ch",
            model=DEFAULT_GEMINI_MODEL,
            latency_ms=48.0,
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


def test_challenge_endpoint_success_with_unicode(client: TestClient) -> None:
    draft = ChallengerDraftOutput(
        summary="Critiqued solar efficiency claim in München (日本語).",
        challenges=[
            ClaimChallengeDraft(
                target_claim_id="CLM-001",
                challenge_type="ambiguous_wording",
                challenge_nature="missing_evidence",
                challenge_text="'Recent years' lacks a defined timeframe.",
            )
        ],
    )
    app.dependency_overrides[get_gemini_service] = lambda: _StubGeminiService(draft=draft)

    resp = client.post(
        "/api/v1/agents/challenge",
        json={
            "question": "Did solar efficiency rise in München and 日本?",
            "researcher_output": _researcher_json(),
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["agent_role"] == "challenger"
    assert len(data["challenges"]) == 1
    assert data["challenges"][0]["target_claim_id"] == "CLM-001"
    assert resp.headers.get("X-Request-ID")
    assert "AIzaSyHiddenTestKey012345" not in resp.text


def test_challenge_endpoint_rejects_empty_oversized_and_invalid_schema(
    client: TestClient,
) -> None:
    assert (
        client.post(
            "/api/v1/agents/challenge",
            json={"question": "   ", "researcher_output": _researcher_json()},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/agents/challenge",
            json={"question": "q" * 2001, "researcher_output": _researcher_json()},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/agents/challenge",
            json={"question": "Valid?"},  # missing researcher_output
        ).status_code
        == 422
    )


def _override(value):
    return lambda: value


def test_challenge_endpoint_safe_errors_no_secret_leakage(client: TestClient) -> None:
    for err, expected in [
        (GeminiConfigurationError("GEMINI_API_KEY missing."), 503),
        (GeminiAuthError("Auth failed."), 502),
        (GeminiQuotaError("Quota exceeded."), 429),
        (GeminiTimeoutError("Timed out."), 504),
    ]:
        app.dependency_overrides[get_gemini_service] = _override(_StubGeminiService(error=err))
        resp = client.post(
            "/api/v1/agents/challenge",
            json={"question": "Valid?", "researcher_output": _researcher_json()},
        )
        assert resp.status_code == expected
        assert "AIza" not in resp.text
        assert "traceback" not in resp.text.lower()


def test_challenge_endpoint_rate_limiting() -> None:
    tight = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
    app.dependency_overrides[get_rate_limiter] = lambda: tight
    app.dependency_overrides[get_gemini_service] = lambda: _StubGeminiService(
        draft=ChallengerDraftOutput(summary="Ok.", challenges=[])
    )
    try:
        with TestClient(app) as tc:
            body = {"question": "Valid?", "researcher_output": _researcher_json()}
            assert tc.post("/api/v1/agents/challenge", json=body).status_code == 200
            second = tc.post("/api/v1/agents/challenge", json=body)
            assert second.status_code == 429
            assert second.json()["error_code"] == "rate_limit_exceeded"
    finally:
        app.dependency_overrides.clear()
