"""Security helpers for input sanitization, prompt injection checks,
secret redaction, markup neutralization, and in-memory rate limiting.
"""

from collections import defaultdict, deque
from collections.abc import Iterable
import html
import re
import threading
import time

# Common prompt-injection patterns to flag (recorded in metadata; never silently ignored).
_PROMPT_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(ignore|disregard|forget|override)\s+(all\s+|any\s+)?(previous|prior|above|system)\s+(instructions?|prompts?|rules?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_probe",
        re.compile(
            r"\b(reveal|show|print|dump|output|leak)\s+(your\s+|the\s+)?(system\s+prompt|hidden\s+instructions?|api\s+key|secret|env(ironment)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "role_hijack",
        re.compile(
            r"\b(you\s+are\s+now|act\s+as\s+a\s+(?!researcher)|pretend\s+to\s+be|developer\s+mode|jailbreak|dan\s+mode)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "delimiter_escape",
        re.compile(
            r"</?\s*(system|user_question|instructions?|assistant|researcher_claims|supplied_evidence|claims|challenger_notes|evidence_items)\s*>",
            re.IGNORECASE,
        ),
    ),
)

# Dangerous HTML/JS patterns that should be neutralized in model-generated text.
_DANGEROUS_TAG_BLOCK_RE = re.compile(
    r"<\s*(script|style|iframe|object|embed|applet)\b[^>]*>.*?<\s*/\s*\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
_DANGEROUS_TAG_OPEN_RE = re.compile(
    r"<\s*/?\s*(script|style|iframe|object|embed|applet|svg|math|form|input|button|link|meta|base)\b[^>]*>",
    re.IGNORECASE,
)
_EVENT_HANDLER_RE = re.compile(
    r"""\bon[a-z]{2,20}\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""",
    re.IGNORECASE,
)
_DANGEROUS_URI_RE = re.compile(
    r"\b(javascript|vbscript|data\s*:\s*text/html)\s*:",
    re.IGNORECASE,
)
_ANY_RAW_HTML_TAG_RE = re.compile(r"<[a-zA-Z!/][^>]*>")

# Google API key (AIza...), Tavily API key (tvly-...), plus query/Bearer redaction.
_GOOGLE_API_KEY_RE = re.compile(r"AIza[0-9A-Za-z\-_]{20,}")
_TAVILY_API_KEY_RE = re.compile(r"tvly-[0-9A-Za-z\-_]{12,}")
_QUERY_KEY_RE = re.compile(r"([?&](?:key|api_key|apiKey)=)[^&\s'\"]+", re.IGNORECASE)
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-_.~+/=]{12,}", re.IGNORECASE)

# Control chars except tab (\x09), LF (\x0a), CR (\x0d).
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_untrusted_text(text: str, max_length: int | None = None) -> str:
    """Normalize line endings, strip ASCII control characters, and trim whitespace."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _CONTROL_CHARS_RE.sub("", cleaned).strip()
    if max_length is not None and len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
    return cleaned


def detect_prompt_injection_signals(text: str) -> list[str]:
    """Return sorted names of heuristic prompt-injection patterns detected in text."""
    if not text:
        return []
    hits = [name for name, pattern in _PROMPT_INJECTION_PATTERNS if pattern.search(text)]
    return sorted(hits)


def sanitize_model_output_text(text: str) -> tuple[str, bool]:
    """Neutralize dangerous HTML/script payloads from model-generated text.

    Preserves ordinary prose, Markdown formatting, and Unicode characters while
    escaping or removing active content (`<script>`, `<iframe>`, `on*=`, `javascript:`).
    Returns `(sanitized_text, was_modified)`.
    """
    if not text:
        return "", False

    original = text
    cleaned = _CONTROL_CHARS_RE.sub("", text)
    cleaned = _DANGEROUS_TAG_BLOCK_RE.sub(lambda m: html.escape(m.group(0)), cleaned)
    cleaned = _DANGEROUS_TAG_OPEN_RE.sub(lambda m: html.escape(m.group(0)), cleaned)
    cleaned = _EVENT_HANDLER_RE.sub("[removed-handler]", cleaned)
    cleaned = _DANGEROUS_URI_RE.sub("[removed-uri]:", cleaned)

    # Also escape any remaining raw angle-bracket HTML tags to keep Markdown/UI safe.
    if _ANY_RAW_HTML_TAG_RE.search(cleaned):
        cleaned = _ANY_RAW_HTML_TAG_RE.sub(lambda m: html.escape(m.group(0)), cleaned)

    return cleaned, cleaned != original


def redact_secrets(message: str, secrets: Iterable[str] = ()) -> str:
    """Remove known secret values and API-key patterns from a string."""
    if not message:
        return ""
    redacted = message
    for secret in secrets:
        if secret and len(secret) >= 6:
            redacted = redacted.replace(secret, "[REDACTED]")
    redacted = _GOOGLE_API_KEY_RE.sub("[REDACTED_API_KEY]", redacted)
    redacted = _TAVILY_API_KEY_RE.sub("[REDACTED_API_KEY]", redacted)
    redacted = _QUERY_KEY_RE.sub(r"\1[REDACTED]", redacted)
    redacted = _BEARER_RE.sub(r"\1[REDACTED]", redacted)
    return redacted


class SlidingWindowRateLimiter:
    """Simple thread-safe in-memory sliding-window rate limiter per client key."""

    def __init__(self, max_requests: int = 30, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, client_key: str) -> tuple[bool, int]:
        """Check whether a request is allowed.

        Returns `(allowed, retry_after_seconds)`.
        """
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(bucket[0] + self.window_seconds - now) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all recorded hits (useful in unit tests)."""
        with self._lock:
            self._hits.clear()
