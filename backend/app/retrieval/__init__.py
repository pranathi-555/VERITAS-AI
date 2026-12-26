"""Web evidence retrieval package (Stage 7)."""

from app.retrieval.base import EvidenceRetrievalError, EvidenceRetrievalProvider
from app.retrieval.matcher import associate_evidence_with_claims
from app.retrieval.tavily import (
    TavilyRetrievalProvider,
    get_retrieval_provider,
    reset_retrieval_provider,
)
from app.retrieval.url_safety import extract_domain, validate_public_http_url

__all__ = [
    "EvidenceRetrievalError",
    "EvidenceRetrievalProvider",
    "TavilyRetrievalProvider",
    "associate_evidence_with_claims",
    "extract_domain",
    "get_retrieval_provider",
    "reset_retrieval_provider",
    "validate_public_http_url",
]
