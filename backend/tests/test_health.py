"""Tests for foundational FastAPI endpoints (GET /, GET /health, GET /docs)."""

from datetime import datetime

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint_returns_metadata() -> None:
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "VERITAS AI"
    assert data["status"] == "online"
    assert data["docs_url"] == "/docs"
    assert data["health_url"] == "/health"


def test_health_endpoint_returns_healthy_without_secrets() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "VERITAS AI"
    assert isinstance(data["gemini_configured"], bool)
    assert "gemini_api_key" not in data
    # Verify timestamp is valid ISO-8601
    parsed_ts = datetime.fromisoformat(data["timestamp"])
    assert parsed_ts.tzinfo is not None


def test_docs_endpoint_serves_swagger_ui() -> None:
    response = client.get("/docs")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Swagger UI" in response.text


def test_gemini_configured_ignores_placeholder_key(monkeypatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key_here")
    assert get_settings().gemini_configured is False

    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert get_settings().gemini_configured is False

    monkeypatch.setenv("GEMINI_API_KEY", "test-non-placeholder-value")
    assert get_settings().gemini_configured is True
