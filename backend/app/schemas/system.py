"""System and health endpoint response schemas."""

from pydantic import BaseModel, Field


class RootResponse(BaseModel):
    """Response returned by GET /."""

    service: str = Field(..., examples=["VERITAS AI"])
    tagline: str = Field(
        ...,
        examples=["Adversarial Multi-Agent Intelligence and Evidence Verification System"],
    )
    version: str = Field(..., examples=["0.1.0"])
    status: str = Field(..., examples=["online"])
    docs_url: str = Field(..., examples=["/docs"])
    health_url: str = Field(..., examples=["/health"])


class HealthResponse(BaseModel):
    """Response returned by GET /health. Never exposes secret values."""

    status: str = Field(..., examples=["healthy"])
    service: str = Field(..., examples=["VERITAS AI"])
    version: str = Field(..., examples=["0.1.0"])
    environment: str = Field(..., examples=["development"])
    timestamp: str = Field(..., description="UTC ISO-8601 server timestamp")
    gemini_configured: bool = Field(
        ...,
        description="Whether a non-placeholder GEMINI_API_KEY is available in the environment",
    )
    gemini_model: str = Field(..., examples=["gemini-3.5-flash-lite"])
    tavily_configured: bool = Field(
        default=False,
        description="Whether a non-placeholder TAVILY_API_KEY is available in the environment",
    )
