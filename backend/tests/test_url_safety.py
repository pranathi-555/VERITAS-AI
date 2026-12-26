"""Unit tests for SSRF-safe URL validation and canonicalization (Stage 7)."""

import pytest

from app.retrieval.url_safety import extract_domain, validate_public_http_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "not-a-url",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://example.com/file",
        "http://user:pass@example.com/page",
        "http://localhost/admin",
        "http://sub.localhost:8000/",
        "http://service.internal/secret",
        "http://printer.local/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://127.0.0.1:8010/health",
        "http://[::1]/",
        "http://10.0.0.5/internal",
        "http://172.16.0.1/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://0.0.0.0/",
        "http://[::ffff:127.0.0.1]/",
        "http://2130706433/",  # integer 127.0.0.1
        "http://0x7f000001/",  # hex 127.0.0.1
        "https://example.com/has space",
    ],
)
def test_rejects_unsafe_or_malformed_urls(bad_url: str) -> None:
    ok, canon, reason = validate_public_http_url(bad_url)
    assert ok is False
    assert canon is None
    assert reason


def test_canonicalizes_public_urls_and_strips_tracking() -> None:
    ok, canon, reason = validate_public_http_url(
        "HTTPS://Example.ORG:443/article/?utm_source=x&b=2&fbclid=abc&a=1#section"
    )
    assert ok is True
    assert reason is None
    assert canon == "https://example.org/article?a=1&b=2"


def test_extract_domain_normalizes_www() -> None:
    assert extract_domain("https://www.Nature.com/articles/123") == "nature.com"
    assert extract_domain("https://ipcc.ch/report") == "ipcc.ch"
    assert extract_domain(None) is None
