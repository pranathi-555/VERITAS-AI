"""Pydantic v2 schemas for Stage 7 real web evidence retrieval (Tavily)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ExtractionStatus = Literal[
    "extracted",
    "search_result_only",
    "extraction_failed",
    "skipped",
]

EvidenceProvenance = Literal["web_retrieved", "user_supplied"]

RetrievalStatus = Literal[
    "completed",
    "partial",
    "unavailable",
    "failed",
    "skipped",
]


class RetrievalConfig(BaseModel):
    """Opt-in web evidence retrieval configuration for debates."""

    enabled: bool = Field(
        default=False,
        description="When True, retrieves real external web evidence via the configured provider.",
    )
    max_sources: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum number of deduplicated web sources to retrieve.",
    )
    extract_content: bool = Field(
        default=True,
        description="When True, calls provider extraction for validated source URLs.",
    )
    search_depth: Literal["basic", "advanced"] = Field(default="basic")
    search_individual_claims: bool = Field(
        default=False,
        description="When True, runs bounded follow-up searches for up to 2 claims.",
    )


class RetrievedEvidenceItem(BaseModel):
    """A single real source retrieved from a web search provider."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(..., min_length=1)
    source_title: str = Field(default="")
    original_url: str
    canonical_url: str
    publisher_domain: str | None = None
    published_date: str | None = None
    retrieved_at: str = Field(..., description="UTC ISO-8601 retrieval timestamp.")
    snippet: str = Field(default="")
    extracted_content: str | None = None
    excerpt: str = Field(
        default="",
        description="Best safe excerpt for auditing (extracted content preferred over snippet).",
    )
    extraction_status: ExtractionStatus = "search_result_only"
    provenance: EvidenceProvenance = "web_retrieved"
    associated_claim_ids: list[str] = Field(default_factory=list)
    relevance_score: float | None = Field(default=None, ge=0.0)
    url_verified: bool = Field(
        default=False,
        description="True only when page content was genuinely extracted by the retrieval provider.",
    )
    limitations: list[str] = Field(default_factory=list)
    prompt_injection_signals: list[str] = Field(default_factory=list)
    sanitized_markup_detected: bool = False


class RetrievalResult(BaseModel):
    """Aggregate result returned by an evidence retrieval provider."""

    model_config = ConfigDict(extra="forbid")

    provider: str = "tavily"
    enabled: bool = True
    status: RetrievalStatus
    queries_executed: list[str] = Field(default_factory=list)
    sources: list[RetrievedEvidenceItem] = Field(default_factory=list)
    failed_urls: list[str] = Field(default_factory=list)
    skipped_unsafe_urls: list[str] = Field(default_factory=list)
    duplicate_urls_removed: int = Field(default=0, ge=0)
    latency_ms: float = Field(default=0.0, ge=0.0)
    warnings: list[str] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None


class EvidenceSearchRequest(BaseModel):
    """Request body for POST /api/v1/evidence/search."""

    query: str = Field(..., description="Search query to retrieve web evidence for.")
    max_results: int = Field(default=5, ge=1, le=10)
    extract_content: bool = Field(default=True)
    search_depth: Literal["basic", "advanced"] = Field(default="basic")

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        from app.core.security import sanitize_untrusted_text

        cleaned = sanitize_untrusted_text(value)
        if not cleaned:
            raise ValueError("Query must not be empty or whitespace only.")
        if len(cleaned) > 400:
            raise ValueError(
                f"Query exceeds maximum length of 400 characters (received {len(cleaned)})."
            )
        return cleaned


class EvidenceSearchResponse(BaseModel):
    """Response body for POST /api/v1/evidence/search."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    query: str
    retrieval_result: RetrievalResult
