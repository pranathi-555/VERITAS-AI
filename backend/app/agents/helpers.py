"""Shared helper utilities for VERITAS AI agents.

Centralizes text sanitization, prompt-injection scanning, URL safety checks,
and duplicate-ID validation so all agents follow identical security rules.
"""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlparse

from app.core.security import (
    detect_prompt_injection_signals,
    sanitize_model_output_text,
)


def sanitize_str_list(items: Iterable[str]) -> tuple[list[str], bool]:
    """Neutralize unsafe HTML/markup in every item of a string list."""
    cleaned: list[str] = []
    modified = False
    for item in items:
        sanitized, changed = sanitize_model_output_text(item)
        if changed:
            modified = True
        if sanitized.strip():
            cleaned.append(sanitized.strip())
    return cleaned, modified


def collect_injection_signals(texts: Iterable[str]) -> list[str]:
    """Aggregate unique sorted prompt-injection signals across multiple fields."""
    found: set[str] = set()
    for text in texts:
        if text:
            found.update(detect_prompt_injection_signals(text))
    return sorted(found)


def find_duplicate_ids(ids: Iterable[str]) -> list[str]:
    """Return sorted duplicate IDs preserving clarity for validation errors."""
    seen: set[str] = set()
    dupes: set[str] = set()
    for item in ids:
        if item in seen:
            dupes.add(item)
        seen.add(item)
    return sorted(dupes)


def is_safe_http_url(url: str | None) -> bool:
    """Return True only for syntactically valid http/https URLs."""
    if not url:
        return False
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)
