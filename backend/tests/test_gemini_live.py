"""Live Gemini integration tests (opt-in only; skipped during normal pytest runs).

Run manually once GEMINI_API_KEY is configured in `.env` or `backend/.env`:
    .\\venv\\Scripts\\python.exe -m pytest -m live -v
"""

import pytest

from app.agents.researcher import ResearcherAgent
from app.core.config import get_settings
from app.services.gemini_client import GeminiService


@pytest.mark.live
def test_live_gemini_connectivity_and_researcher() -> None:
    settings = get_settings()
    if not settings.gemini_configured:
        pytest.skip("GEMINI_API_KEY is not configured in local environment or .env")

    service = GeminiService(settings=settings)
    ping, meta = service.test_connectivity()
    assert ping.status == "ok"
    assert meta.latency_ms > 0

    agent = ResearcherAgent(gemini_service=service)
    result = agent.research("Does regular aerobic exercise reduce resting blood pressure?")
    assert result.agent_role == "researcher"
    assert result.evidence_references == []
    assert result.execution_metadata.external_retrieval_used is False
    assert len(result.claims) >= 1
