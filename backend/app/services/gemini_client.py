"""Reusable production-quality Google Gemini client service.

Uses the official `google-genai` SDK with:
- Shared, lazy-initialized configured client (re-created only if config changes).
- Request timeouts in milliseconds via `HttpOptions.timeout`.
- SDK-level retries disabled (`attempts=1`) so our explicit bounded retry loop
  controls exponential backoff, jitter, Retry-After respect, and safe error mapping.
- Strict Pydantic validation of structured JSON outputs.
- Safe error messages with secret redaction and zero stack-trace leakage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import random
import threading
import time
from typing import TypeVar
import uuid

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import DEFAULT_GEMINI_MODEL, Settings, get_settings
from app.core.security import redact_secrets
from app.schemas.agents import GeminiPingOutput, TokenUsage

T = TypeVar("T", bound=BaseModel)

_SAFETY_FINISH_REASONS = frozenset(
    {
        "SAFETY",
        "PROHIBITED_CONTENT",
        "BLOCKLIST",
        "SPII",
        "IMAGE_SAFETY",
        "IMAGE_PROHIBITED_CONTENT",
        "MODEL_ARMOR",
        "RECITATION",
    }
)


@dataclass(frozen=True)
class CallMetadata:
    """Measured execution metadata for a single logical Gemini call."""

    request_id: str
    model: str
    latency_ms: float
    attempts: int
    timestamp: str
    usage: TokenUsage | None = None


class GeminiError(Exception):
    """Base exception carrying a safe, client-facing message and HTTP mapping."""

    def __init__(
        self,
        *,
        code: str,
        safe_message: str,
        http_status: int,
        retryable: bool = False,
        attempts: int = 1,
    ) -> None:
        super().__init__(safe_message)
        self.code = code
        self.safe_message = safe_message
        self.http_status = http_status
        self.retryable = retryable
        self.attempts = attempts


class GeminiConfigurationError(GeminiError):
    def __init__(self, safe_message: str) -> None:
        super().__init__(
            code="gemini_not_configured",
            safe_message=safe_message,
            http_status=503,
            retryable=False,
        )


class GeminiAuthError(GeminiError):
    def __init__(self, safe_message: str, *, attempts: int = 1) -> None:
        super().__init__(
            code="gemini_auth_error",
            safe_message=safe_message,
            http_status=502,
            retryable=False,
            attempts=attempts,
        )


class GeminiModelUnavailableError(GeminiError):
    def __init__(self, safe_message: str, *, attempts: int = 1) -> None:
        super().__init__(
            code="gemini_model_unavailable",
            safe_message=safe_message,
            http_status=502,
            retryable=False,
            attempts=attempts,
        )


class GeminiQuotaError(GeminiError):
    def __init__(self, safe_message: str, *, attempts: int = 1) -> None:
        super().__init__(
            code="gemini_quota_exceeded",
            safe_message=safe_message,
            http_status=429,
            retryable=True,
            attempts=attempts,
        )


class GeminiTimeoutError(GeminiError):
    def __init__(self, safe_message: str, *, attempts: int = 1) -> None:
        super().__init__(
            code="gemini_timeout",
            safe_message=safe_message,
            http_status=504,
            retryable=True,
            attempts=attempts,
        )


class GeminiSafetyRefusalError(GeminiError):
    def __init__(self, safe_message: str, *, attempts: int = 1) -> None:
        super().__init__(
            code="gemini_safety_refusal",
            safe_message=safe_message,
            http_status=422,
            retryable=False,
            attempts=attempts,
        )


class GeminiInvalidResponseError(GeminiError):
    def __init__(self, safe_message: str, *, attempts: int = 1) -> None:
        super().__init__(
            code="gemini_invalid_response",
            safe_message=safe_message,
            http_status=502,
            retryable=False,
            attempts=attempts,
        )


class GeminiNetworkError(GeminiError):
    def __init__(self, safe_message: str, *, attempts: int = 1) -> None:
        super().__init__(
            code="gemini_network_error",
            safe_message=safe_message,
            http_status=503,
            retryable=True,
            attempts=attempts,
        )


class GeminiServiceError(GeminiError):
    def __init__(
        self, safe_message: str, *, retryable: bool = True, attempts: int = 1
    ) -> None:
        super().__init__(
            code="gemini_service_error",
            safe_message=safe_message,
            http_status=503 if retryable else 502,
            retryable=retryable,
            attempts=attempts,
        )


def _extract_enum_name(value: object) -> str:
    if value is None:
        return ""
    name = getattr(value, "name", None)
    if isinstance(name, str):
        return name.upper()
    return str(value).upper().split(".")[-1]


def _extract_retry_after(error: BaseException, max_delay: float) -> float | None:
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if not raw:
        return None
    try:
        delay = float(raw)
    except ValueError:
        return None
    return max(0.0, min(delay, max_delay))


def _extract_usage(response: object) -> TokenUsage | None:
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return None
    return TokenUsage(
        prompt_tokens=getattr(meta, "prompt_token_count", None),
        output_tokens=getattr(meta, "candidates_token_count", None),
        total_tokens=getattr(meta, "total_token_count", None),
    )


def _classify_exception(
    exc: BaseException,
    *,
    api_key: str,
    model: str,
    attempts: int,
) -> GeminiError:
    """Map SDK/network exceptions to safe typed GeminiError instances."""
    raw_msg = redact_secrets(str(exc), secrets=(api_key,))
    lowered = raw_msg.lower()

    if isinstance(exc, GeminiError):
        return exc

    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return GeminiTimeoutError(
            "The Gemini API request timed out. Please retry shortly.",
            attempts=attempts,
        )

    if isinstance(exc, (ConnectionError, OSError, httpx.NetworkError)):
        return GeminiNetworkError(
            "Unable to reach the Gemini API due to a network error.",
            attempts=attempts,
        )

    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        if code in (401, 403) or "api key not valid" in lowered or "unauthenticated" in lowered:
            return GeminiAuthError(
                "Gemini API authentication failed. Verify GEMINI_API_KEY in your local .env file.",
                attempts=attempts,
            )
        if code == 404 or ("not found" in lowered and "model" in lowered):
            return GeminiModelUnavailableError(
                f"Configured Gemini model '{model}' is unavailable for this account. "
                "Update GEMINI_MODEL in your local .env file.",
                attempts=attempts,
            )
        if code == 429 or "resource_exhausted" in lowered or "quota" in lowered or "rate limit" in lowered:
            return GeminiQuotaError(
                "Gemini API rate limit or quota exceeded. Please wait before retrying.",
                attempts=attempts,
            )
        if code in (408, 504) or "deadline_exceeded" in lowered:
            return GeminiTimeoutError(
                "The Gemini API request timed out upstream. Please retry shortly.",
                attempts=attempts,
            )
        if code in (500, 502, 503, 529):
            return GeminiServiceError(
                "Gemini API is temporarily unavailable. Please retry shortly.",
                retryable=True,
                attempts=attempts,
            )
        return GeminiServiceError(
            f"Gemini API rejected the request (status {code or 'unknown'}).",
            retryable=False,
            attempts=attempts,
        )

    if "timeout" in lowered or "timed out" in lowered:
        return GeminiTimeoutError(
            "The Gemini API request timed out. Please retry shortly.",
            attempts=attempts,
        )

    return GeminiServiceError(
        "Unexpected error while communicating with the Gemini API.",
        retryable=False,
        attempts=attempts,
    )


class GeminiService:
    """Shared service wrapper around the official `google-genai` SDK."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings
        self._client: genai.Client | None = None
        self._client_fingerprint: tuple[str, int] | None = None
        self._lock = threading.Lock()

    def _current_settings(self) -> Settings:
        return self._settings if self._settings is not None else get_settings()

    def _get_client(self, settings: Settings) -> genai.Client:
        if not settings.gemini_configured:
            raise GeminiConfigurationError(
                "GEMINI_API_KEY is missing or still set to a placeholder. "
                "Add a valid key to your local .env file and restart or retry."
            )

        api_key = settings.get_gemini_api_key()
        timeout_ms = settings.gemini_timeout_seconds * 1000
        fingerprint = (api_key, timeout_ms)

        with self._lock:
            if self._client is None or self._client_fingerprint != fingerprint:
                http_options = genai_types.HttpOptions(
                    timeout=timeout_ms,
                    retry_options=genai_types.HttpRetryOptions(attempts=1),
                )
                self._client = genai.Client(api_key=api_key, http_options=http_options)
                self._client_fingerprint = fingerprint
            return self._client

    def _compute_backoff(
        self,
        *,
        attempt_index: int,
        initial_delay: float,
        max_delay: float,
        retry_after: float | None,
    ) -> float:
        if retry_after is not None:
            return min(retry_after, max_delay)
        base = min(initial_delay * (2**attempt_index), max_delay)
        if base <= 0:
            return 0.0
        jitter = random.uniform(0.0, base * 0.25)
        return min(base + jitter, max_delay)

    def _extract_validated_text(
        self,
        response: object,
        *,
        attempts: int,
    ) -> str:
        # Check prompt-level block first
        prompt_feedback = getattr(response, "prompt_feedback", None)
        block_reason = getattr(prompt_feedback, "block_reason", None)
        if block_reason is not None and _extract_enum_name(block_reason) not in (
            "",
            "BLOCK_REASON_UNSPECIFIED",
        ):
            raise GeminiSafetyRefusalError(
                "The request was blocked by the Gemini safety filter.",
                attempts=attempts,
            )

        candidates = getattr(response, "candidates", None) or []
        if candidates:
            finish_reason = _extract_enum_name(getattr(candidates[0], "finish_reason", None))
            if finish_reason in _SAFETY_FINISH_REASONS:
                raise GeminiSafetyRefusalError(
                    "The model refused to complete the request due to safety policies.",
                    attempts=attempts,
                )

        text = getattr(response, "text", None)
        if not isinstance(text, str) or not text.strip():
            raise GeminiInvalidResponseError(
                "Gemini returned an empty response.",
                attempts=attempts,
            )
        return text.strip()

    def generate_structured_json(
        self,
        *,
        prompt: str,
        system_instruction: str,
        response_model: type[T],
        model: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
        request_id: str | None = None,
    ) -> tuple[T, CallMetadata]:
        """Call Gemini requesting structured JSON and validate strictly with Pydantic."""
        settings = self._current_settings()
        client = self._get_client(settings)
        api_key = settings.get_gemini_api_key()
        selected_model = (model or settings.gemini_model).strip() or DEFAULT_GEMINI_MODEL
        req_id = request_id or uuid.uuid4().hex
        max_attempts = 1 + settings.gemini_max_retries

        config = genai_types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            response_mime_type="application/json",
            response_json_schema=response_model.model_json_schema(),
        )

        start = time.perf_counter()
        last_error: GeminiError | None = None

        for attempt_idx in range(max_attempts):
            attempt_num = attempt_idx + 1
            try:
                response = client.models.generate_content(
                    model=selected_model,
                    contents=prompt,
                    config=config,
                )
                raw_text = self._extract_validated_text(response, attempts=attempt_num)
                try:
                    # Parse JSON first to detect syntax errors cleanly, then validate schema.
                    parsed_payload = json.loads(raw_text)
                    validated = response_model.model_validate(parsed_payload)
                except (json.JSONDecodeError, TypeError, ValidationError):
                    raise GeminiInvalidResponseError(
                        "Gemini returned malformed or schema-invalid JSON.",
                        attempts=attempt_num,
                    ) from None

                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                metadata = CallMetadata(
                    request_id=req_id,
                    model=selected_model,
                    latency_ms=latency_ms,
                    attempts=attempt_num,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    usage=_extract_usage(response),
                )
                return validated, metadata

            except GeminiError as err:
                last_error = err
                if not err.retryable or attempt_num >= max_attempts:
                    raise
                delay = self._compute_backoff(
                    attempt_index=attempt_idx,
                    initial_delay=settings.gemini_retry_initial_delay,
                    max_delay=settings.gemini_retry_max_delay,
                    retry_after=None,
                )
                if delay > 0:
                    time.sleep(delay)

            except Exception as exc:
                mapped = _classify_exception(
                    exc,
                    api_key=api_key,
                    model=selected_model,
                    attempts=attempt_num,
                )
                last_error = mapped
                if not mapped.retryable or attempt_num >= max_attempts:
                    raise mapped from None
                retry_after = _extract_retry_after(exc, settings.gemini_retry_max_delay)
                delay = self._compute_backoff(
                    attempt_index=attempt_idx,
                    initial_delay=settings.gemini_retry_initial_delay,
                    max_delay=settings.gemini_retry_max_delay,
                    retry_after=retry_after,
                )
                if delay > 0:
                    time.sleep(delay)

        assert last_error is not None
        raise last_error

    def test_connectivity(
        self,
        *,
        model: str | None = None,
        request_id: str | None = None,
    ) -> tuple[GeminiPingOutput, CallMetadata]:
        """Execute a minimal real Gemini API request to verify live connectivity."""
        return self.generate_structured_json(
            prompt='Respond with JSON matching {"status": "ok"}.',
            system_instruction="You are a minimal health probe. Output only valid JSON.",
            response_model=GeminiPingOutput,
            model=model,
            temperature=0.0,
            max_output_tokens=64,
            request_id=request_id,
        )


_shared_lock = threading.Lock()
_shared_service: GeminiService | None = None


def get_gemini_service() -> GeminiService:
    """Return the shared application-wide GeminiService instance."""
    global _shared_service
    with _shared_lock:
        if _shared_service is None:
            _shared_service = GeminiService()
        return _shared_service


def reset_gemini_service() -> None:
    """Reset the shared GeminiService instance (for test isolation)."""
    global _shared_service
    with _shared_lock:
        _shared_service = None
