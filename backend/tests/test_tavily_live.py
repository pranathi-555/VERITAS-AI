"""Live Tavily search + extraction integration test (opt-in only; skipped by default).

Run manually with:
    .\\venv\\Scripts\\python.exe -m pytest -m live tests/test_tavily_live.py -v
"""

import pytest

from app.core.config import get_settings
from app.retrieval.tavily import TavilyRetrievalProvider


@pytest.mark.live
def test_live_tavily_search_and_extract() -> None:
    settings = get_settings()
    if not settings.tavily_configured:
        pytest.skip("TAVILY_API_KEY is not configured locally")

    provider = TavilyRetrievalProvider(settings=settings)
    result = provider.retrieve(
        queries=["renewable energy vs coal lifecycle greenhouse gas emissions IPCC"],
        max_results=2,
        extract_content=True,
        search_depth="basic",
    )
    assert result.status in ("completed", "partial")
    assert len(result.sources) >= 1
    first = result.sources[0]
    assert first.canonical_url.startswith(("http://", "https://"))
    assert first.provenance == "web_retrieved"
    assert first.retrieved_at
