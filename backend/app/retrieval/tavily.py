"""Modular Tavily web search and content extraction provider (Stage 7).

Uses Tavily's documented REST API (`POST /search` and `POST /extract`) over
`httpx.Client` with:
- Backend-only Bearer authentication (never logged or returned)
- Bounded retries with exponential backoff + jitter for transient errors
- Defensive SSRF-safe URL validation BEFORE extraction
- Canonical URL deduplication and strict source/excerpt limits
- Prompt-injection scanning and HTML neutralization on all retrieved content
"""

from __future__ import annotations

from datetime import datetime, timezone
import random
import threading
import time
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.security import (
    detect_prompt_injection_signals,
    redact_secrets,
    sanitize_model_output_text,
    sanitize_untrusted_text,
)
from app.retrieval.base import EvidenceRetrievalError
from app.retrieval.url_safety import extract_domain, validate_public_http_url
from app.schemas.retrieval import (
    ExtractionStatus,
    RetrievalResult,
    RetrievedEvidenceItem,
)

_MAX_SAFE_QUERIES = 3


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_retry_after(response: httpx.Response | None, max_delay: float) -> float | None:
    if response is None:
        return None
    raw = response.headers.get("retry-after") or response.headers.get("Retry-After")
    if not raw:
        return None
    try:
        return max(0.0, min(float(raw), max_delay))
    except ValueError:
        return None


def _sanitize_retrieved_text(raw: str | None, max_chars: int) -> tuple[str, list[str], bool]:
    """Sanitize untrusted retrieved webpage text and record prompt-injection signals."""
    if not raw:
        return "", [], False
    normalized = sanitize_untrusted_text(raw, max_length=max_chars)
    signals = detect_prompt_injection_signals(normalized)
    safe, modified = sanitize_model_output_text(normalized)
    if len(safe) > max_chars:
        safe = safe[:max_chars]
    return safe, signals, modified


class TavilyRetrievalProvider:
    """Tavily implementation of `EvidenceRetrievalProvider`."""

    provider_name = "tavily"

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._settings = settings
        self._external_client = http_client

    def _current_settings(self) -> Settings:
        return self._settings if self._settings is not None else get_settings()

    @property
    def configured(self) -> bool:
        return self._current_settings().tavily_configured

    def _backoff(self, attempt_idx: int, initial: float, max_delay: float, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, max_delay)
        base = min(initial * (2**attempt_idx), max_delay)
        if base <= 0:
            return 0.0
        return min(base + random.uniform(0.0, base * 0.25), max_delay)

    def _post_json(
        self,
        *,
        endpoint: str,
        payload: dict[str, Any],
        settings: Settings,
    ) -> dict[str, Any]:
        api_key = settings.get_tavily_api_key()
        if not settings.tavily_configured:
            raise EvidenceRetrievalError(
                code="tavily_not_configured",
                safe_message="TAVILY_API_KEY is not configured on the backend.",
                http_status=503,
                retryable=False,
            )

        url = f"{settings.tavily_base_url}{endpoint}"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        max_attempts = 1 + settings.tavily_max_retries
        timeout = httpx.Timeout(settings.tavily_timeout_seconds)

        def _do_request(client: httpx.Client) -> httpx.Response:
            return client.post(url, json=payload, headers=headers, timeout=timeout)

        last_err: EvidenceRetrievalError | None = None
        for attempt_idx in range(max_attempts):
            attempt_num = attempt_idx + 1
            response: httpx.Response | None = None
            try:
                if self._external_client is not None:
                    response = _do_request(self._external_client)
                else:
                    with httpx.Client() as client:
                        response = _do_request(client)

                status = response.status_code
                if 200 <= status < 300:
                    try:
                        data = response.json()
                    except ValueError:
                        raise EvidenceRetrievalError(
                            code="tavily_invalid_response",
                            safe_message="Evidence provider returned malformed JSON.",
                            http_status=502,
                            retryable=False,
                        ) from None
                    if not isinstance(data, dict):
                        raise EvidenceRetrievalError(
                            code="tavily_invalid_response",
                            safe_message="Evidence provider returned an unexpected response structure.",
                            http_status=502,
                            retryable=False,
                        )
                    return data

                if status in (401, 403):
                    raise EvidenceRetrievalError(
                        code="tavily_auth_error",
                        safe_message="Tavily authentication failed. Check TAVILY_API_KEY in your local .env file.",
                        http_status=502,
                        retryable=False,
                    )
                if status == 432:
                    raise EvidenceRetrievalError(
                        code="tavily_quota_exceeded",
                        safe_message="Tavily API plan quota exceeded.",
                        http_status=429,
                        retryable=False,
                    )
                if status == 429:
                    last_err = EvidenceRetrievalError(
                        code="tavily_rate_limited",
                        safe_message="Tavily API rate limit reached. Please retry shortly.",
                        http_status=429,
                        retryable=True,
                    )
                elif status >= 500:
                    last_err = EvidenceRetrievalError(
                        code="tavily_provider_error",
                        safe_message="Tavily API is temporarily unavailable.",
                        http_status=503,
                        retryable=True,
                    )
                else:
                    raise EvidenceRetrievalError(
                        code="tavily_request_rejected",
                        safe_message=f"Evidence search request was rejected (status {status}).",
                        http_status=502,
                        retryable=False,
                    )

                if attempt_num >= max_attempts:
                    raise last_err
                delay = self._backoff(
                    attempt_idx,
                    settings.tavily_retry_initial_delay,
                    settings.tavily_retry_max_delay,
                    _extract_retry_after(response, settings.tavily_retry_max_delay),
                )
                if delay > 0:
                    time.sleep(delay)

            except EvidenceRetrievalError:
                raise
            except (httpx.TimeoutException, TimeoutError):
                last_err = EvidenceRetrievalError(
                    code="tavily_timeout",
                    safe_message="Tavily API request timed out.",
                    http_status=504,
                    retryable=True,
                )
                if attempt_num >= max_attempts:
                    raise last_err from None
                delay = self._backoff(
                    attempt_idx,
                    settings.tavily_retry_initial_delay,
                    settings.tavily_retry_max_delay,
                    None,
                )
                if delay > 0:
                    time.sleep(delay)
            except (httpx.NetworkError, ConnectionError, OSError):
                last_err = EvidenceRetrievalError(
                    code="tavily_network_error",
                    safe_message="Unable to reach Tavily API due to a network error.",
                    http_status=503,
                    retryable=True,
                )
                if attempt_num >= max_attempts:
                    raise last_err from None
                delay = self._backoff(
                    attempt_idx,
                    settings.tavily_retry_initial_delay,
                    settings.tavily_retry_max_delay,
                    None,
                )
                if delay > 0:
                    time.sleep(delay)
            except Exception as exc:
                raise EvidenceRetrievalError(
                    code="tavily_unexpected_error",
                    safe_message=f"Unexpected retrieval failure: {type(exc).__name__}.",
                    http_status=502,
                    retryable=False,
                ) from None

        assert last_err is not None
        raise last_err

    def retrieve(
        self,
        *,
        queries: list[str],
        max_results: int = 5,
        extract_content: bool = True,
        search_depth: str = "basic",
    ) -> RetrievalResult:
        """Search Tavily, validate URLs defensively, deduplicate, and optionally extract content."""
        settings = self._current_settings()
        start = time.perf_counter()

        clean_queries: list[str] = []
        seen_q: set[str] = set()
        for q in queries:
            cleaned = sanitize_untrusted_text(q, max_length=400)
            key = cleaned.lower()
            if cleaned and key not in seen_q:
                clean_queries.append(cleaned)
                seen_q.add(key)
            if len(clean_queries) >= _MAX_SAFE_QUERIES:
                break

        if not settings.tavily_configured:
            return RetrievalResult(
                provider=self.provider_name,
                enabled=True,
                status="unavailable",
                queries_executed=[],
                warnings=["Web evidence retrieval is unavailable: TAVILY_API_KEY is not configured."],
                error_code="tavily_not_configured",
                error_message="TAVILY_API_KEY is not configured on the backend.",
                latency_ms=round((time.perf_counter() - start) * 1000.0, 2),
            )

        if not clean_queries:
            return RetrievalResult(
                provider=self.provider_name,
                enabled=True,
                status="skipped",
                queries_executed=[],
                warnings=["No valid search queries provided."],
                latency_ms=round((time.perf_counter() - start) * 1000.0, 2),
            )

        effective_max_results = max(1, min(max_results, settings.tavily_max_results_per_debate))
        depth = "advanced" if search_depth == "advanced" else "basic"

        raw_candidates: dict[str, dict[str, Any]] = {}
        duplicate_count = 0
        skipped_unsafe: list[str] = []
        warnings: list[str] = []
        queries_run: list[str] = []

        try:
            for query in clean_queries:
                search_payload = {
                    "query": query,
                    "search_depth": depth,
                    "topic": "general",
                    "max_results": effective_max_results,
                    "include_published_date": True,
                    "include_raw_content": False,
                }
                data = self._post_json(
                    endpoint="/search",
                    payload=search_payload,
                    settings=settings,
                )
                queries_run.append(query)
                results = data.get("results")
                if results is None:
                    results = []
                if not isinstance(results, list):
                    raise EvidenceRetrievalError(
                        code="tavily_invalid_response",
                        safe_message="Tavily search response field 'results' was not a list.",
                        http_status=502,
                        retryable=False,
                    )

                for item in results:
                    if not isinstance(item, dict):
                        continue
                    raw_url = str(item.get("url") or "").strip()
                    is_safe, canonical_url, reason = validate_public_http_url(raw_url)
                    if not is_safe or not canonical_url:
                        skipped_unsafe.append(raw_url or "<empty-url>")
                        warnings.append(f"Skipped unsafe/invalid URL ({reason}).")
                        continue
                    if canonical_url in raw_candidates:
                        duplicate_count += 1
                        continue
                    if len(raw_candidates) >= effective_max_results:
                        continue
                    raw_candidates[canonical_url] = item
        except EvidenceRetrievalError as err:
            return RetrievalResult(
                provider=self.provider_name,
                enabled=True,
                status="failed",
                queries_executed=queries_run,
                sources=[],
                skipped_unsafe_urls=skipped_unsafe,
                duplicate_urls_removed=duplicate_count,
                warnings=warnings + [err.safe_message],
                error_code=err.code,
                error_message=err.safe_message,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 2),
            )

        # Optional bounded batch extraction on already-validated public URLs only.
        extracted_map: dict[str, str] = {}
        failed_extract_urls: set[str] = set()
        if extract_content and raw_candidates:
            urls_to_extract = list(raw_candidates.keys())[: settings.tavily_max_extract_urls]
            try:
                extract_payload = {
                    "urls": urls_to_extract,
                    "extract_depth": "basic",
                    "include_images": False,
                    "format": "text",
                }
                ex_data = self._post_json(
                    endpoint="/extract",
                    payload=extract_payload,
                    settings=settings,
                )
                ex_results = ex_data.get("results") or []
                if isinstance(ex_results, list):
                    for ex_item in ex_results:
                        if not isinstance(ex_item, dict):
                            continue
                        ex_url = str(ex_item.get("url") or "").strip()
                        ex_ok, ex_canon, _ = validate_public_http_url(ex_url)
                        raw_content = ex_item.get("raw_content")
                        if ex_ok and ex_canon and isinstance(raw_content, str) and raw_content.strip():
                            extracted_map[ex_canon] = raw_content
                        elif ex_ok and ex_canon:
                            failed_extract_urls.add(ex_canon)
                ex_failed = ex_data.get("failed_results") or []
                if isinstance(ex_failed, list):
                    for fail_item in ex_failed:
                        if isinstance(fail_item, dict):
                            f_url = str(fail_item.get("url") or "").strip()
                            f_ok, f_canon, _ = validate_public_http_url(f_url)
                            if f_ok and f_canon:
                                failed_extract_urls.add(f_canon)
                            elif f_url:
                                failed_extract_urls.add(f_url)
            except EvidenceRetrievalError as err:
                warnings.append(
                    f"Page content extraction failed ({err.safe_message}); "
                    "retaining search-result snippets only."
                )
                failed_extract_urls.update(urls_to_extract)

        retrieved_at = _utc_now()
        sources: list[RetrievedEvidenceItem] = []
        max_excerpt = settings.tavily_max_excerpt_chars

        for idx, (canonical_url, item) in enumerate(raw_candidates.items(), start=1):
            orig_url = str(item.get("url") or canonical_url).strip()
            raw_title = str(item.get("title") or "").strip()
            raw_snippet = str(item.get("content") or "").strip()
            raw_pub_date = item.get("published_date")
            published_date = (
                sanitize_untrusted_text(str(raw_pub_date), max_length=100) or None
                if raw_pub_date
                else None
            )
            score_val = item.get("score")
            relevance = float(score_val) if isinstance(score_val, (int, float)) and score_val >= 0 else None

            safe_title, t_sig, t_mod = _sanitize_retrieved_text(raw_title, 400)
            safe_snippet, s_sig, s_mod = _sanitize_retrieved_text(raw_snippet, max_excerpt)

            raw_extracted = extracted_map.get(canonical_url)
            safe_extracted: str | None = None
            e_sig: list[str] = []
            e_mod = False
            if raw_extracted:
                cleaned_ext, e_sig, e_mod = _sanitize_retrieved_text(raw_extracted, max_excerpt)
                safe_extracted = cleaned_ext or None

            item_limitations: list[str] = []
            if safe_extracted:
                ex_status: ExtractionStatus = "extracted"
                excerpt = safe_extracted
                url_verified = True
                item_limitations.append(
                    "Page content was retrieved via Tavily; retrieval alone does not prove factual accuracy."
                )
            elif canonical_url in failed_extract_urls:
                ex_status = "extraction_failed"
                excerpt = safe_snippet
                url_verified = False
                item_limitations.append(
                    "Full-page extraction failed; only the search result snippet is available."
                )
            else:
                ex_status = "search_result_only"
                excerpt = safe_snippet
                url_verified = False
                item_limitations.append(
                    "Search-result snippet only; full page content was not extracted."
                )

            all_signals = sorted(set(t_sig) | set(s_sig) | set(e_sig))
            any_mod = t_mod or s_mod or e_mod
            if all_signals:
                item_limitations.append(
                    "Prompt-injection signal(s) detected in retrieved webpage text and treated as untrusted data."
                )
            if any_mod:
                item_limitations.append(
                    "Potentially unsafe HTML/markup was neutralized from retrieved text."
                )

            sources.append(
                RetrievedEvidenceItem(
                    evidence_id=f"WEB-{idx:03d}",
                    source_title=safe_title or extract_domain(canonical_url) or "Untitled web source",
                    original_url=orig_url,
                    canonical_url=canonical_url,
                    publisher_domain=extract_domain(canonical_url),
                    published_date=published_date,
                    retrieved_at=retrieved_at,
                    snippet=safe_snippet,
                    extracted_content=safe_extracted,
                    excerpt=excerpt,
                    extraction_status=ex_status,
                    provenance="web_retrieved",
                    associated_claim_ids=[],
                    relevance_score=relevance,
                    url_verified=url_verified,
                    limitations=item_limitations,
                    prompt_injection_signals=all_signals,
                    sanitized_markup_detected=any_mod,
                )
            )

        if failed_extract_urls and any(s.extraction_status == "extracted" for s in sources):
            status_val = "partial"
        elif failed_extract_urls and extract_content and sources:
            status_val = "partial"
        else:
            status_val = "completed"

        return RetrievalResult(
            provider=self.provider_name,
            enabled=True,
            status=status_val,
            queries_executed=queries_run,
            sources=sources,
            failed_urls=sorted(failed_extract_urls),
            skipped_unsafe_urls=skipped_unsafe,
            duplicate_urls_removed=duplicate_count,
            latency_ms=round((time.perf_counter() - start) * 1000.0, 2),
            warnings=warnings,
        )


_provider_lock = threading.Lock()
_shared_provider: TavilyRetrievalProvider | None = None


def get_retrieval_provider() -> TavilyRetrievalProvider:
    """Return the shared backend retrieval provider instance."""
    global _shared_provider
    with _provider_lock:
        if _shared_provider is None:
            _shared_provider = TavilyRetrievalProvider()
        return _shared_provider


def reset_retrieval_provider() -> None:
    """Reset the shared retrieval provider (for test isolation)."""
    global _shared_provider
    with _provider_lock:
        _shared_provider = None
