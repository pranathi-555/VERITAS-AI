"""Web evidence retrieval provider abstraction (Stage 7)."""

from __future__ import annotations

from typing import Protocol

from app.schemas.retrieval import RetrievalResult


class EvidenceRetrievalError(Exception):
    """Safe typed exception raised by retrieval providers."""

    def __init__(
        self,
        *,
        code: str,
        safe_message: str,
        http_status: int,
        retryable: bool = False,
    ) -> None:
        super().__init__(safe_message)
        self.code = code
        self.safe_message = safe_message
        self.http_status = http_status
        self.retryable = retryable


class EvidenceRetrievalProvider(Protocol):
    """Provider-agnostic interface so Tavily can be replaced cleanly."""

    provider_name: str

    @property
    def configured(self) -> bool:
        """Return True if the provider has a valid non-placeholder API key."""
        ...

    def retrieve(
        self,
        *,
        queries: list[str],
        max_results: int = 5,
        extract_content: bool = True,
        search_depth: str = "basic",
    ) -> RetrievalResult:
        """Search and optionally extract public web content for the given queries."""
        ...
