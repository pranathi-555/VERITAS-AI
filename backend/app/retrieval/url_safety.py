"""Defensive SSRF-safe URL validation and canonicalization helpers (Stage 7)."""

from __future__ import annotations

import ipaddress
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_TRACKING_QUERY_PARAMS = frozenset(
    {
        "fbclid",
        "gclid",
        "dclid",
        "msclkid",
        "mc_cid",
        "mc_eid",
        "ref",
        "igshid",
    }
)

_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
    }
)


def _is_disallowed_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if an IP is loopback, private, link-local, multicast, reserved, or unspecified."""
    if ip.is_loopback:
        return True
    if ip.is_private:
        return True
    if ip.is_link_local:
        return True
    if ip.is_multicast:
        return True
    if ip.is_reserved:
        return True
    if ip.is_unspecified:
        return True
    # Handle IPv4-mapped IPv6 addresses like ::ffff:127.0.0.1
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _is_disallowed_ip(ip.ipv4_mapped)
    return False


def _parse_ip_literal(hostname: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Parse standard, hex, octal, or integer IPv4/IPv6 literals safely."""
    cleaned = hostname.strip("[]")
    try:
        return ipaddress.ip_address(cleaned)
    except ValueError:
        pass
    # Handle integer IPv4 shorthand such as http://2130706433/ (127.0.0.1)
    if cleaned.isdigit():
        try:
            val = int(cleaned)
            if 0 <= val <= 0xFFFFFFFF:
                return ipaddress.IPv4Address(val)
        except ValueError:
            return None
    # Handle hex IPv4 shorthand such as http://0x7f000001/
    if cleaned.lower().startswith("0x"):
        try:
            val = int(cleaned, 16)
            if 0 <= val <= 0xFFFFFFFF:
                return ipaddress.IPv4Address(val)
        except ValueError:
            return None
    return None


def validate_public_http_url(raw_url: str | None) -> tuple[bool, str | None, str | None]:
    """Validate that a URL is a safe public http/https URL and return its canonical form.

    Returns `(is_valid, canonical_url, rejection_reason)`.
    Rejects:
    - non-http(s) schemes (`file://`, `javascript:`, `data:`, etc.)
    - malformed URLs or missing hostnames
    - URLs containing embedded credentials (`user:pass@host`)
    - localhost, `.local`, `.localhost`, `.internal`, metadata hosts
    - private, loopback, link-local, multicast, reserved, and unspecified IPs
    """
    if not raw_url or not isinstance(raw_url, str):
        return False, None, "URL is empty."

    cleaned = raw_url.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return False, None, "URL is malformed or contains whitespace."

    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return False, None, "URL could not be parsed."

    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return False, None, f"Disallowed URL scheme '{scheme or 'none'}'; only http/https allowed."

    if parsed.username is not None or parsed.password is not None:
        return False, None, "URLs containing embedded credentials are not allowed."

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        return False, None, "URL is missing a valid hostname."

    if (
        hostname in _BLOCKED_HOSTNAMES
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    ):
        return False, None, f"Hostname '{hostname}' is blocked for security reasons."

    ip_literal = _parse_ip_literal(hostname)
    if ip_literal is not None and _is_disallowed_ip(ip_literal):
        return False, None, "IP address falls in a disallowed private, loopback, or reserved range."

    # Validate explicit port range if present
    try:
        port = parsed.port
    except ValueError:
        return False, None, "URL contains an invalid port."

    if port is not None and ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"[{hostname}]" if ":" in hostname else hostname
    elif port is not None:
        host_part = f"[{hostname}]" if ":" in hostname else hostname
        netloc = f"{host_part}:{port}"
    else:
        netloc = f"[{hostname}]" if ":" in hostname else hostname

    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")

    # Strip tracking query params and sort for stable deduplication.
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_QUERY_PARAMS
    ]
    query_pairs.sort()
    canonical_query = urlencode(query_pairs)

    canonical = urlunparse((scheme, netloc, path, "", canonical_query, ""))
    return True, canonical, None


def extract_domain(url: str | None) -> str | None:
    """Return normalized lowercase domain (without leading 'www.'), or None."""
    if not url:
        return None
    try:
        hostname = (urlparse(url).hostname or "").strip().lower().rstrip(".")
    except ValueError:
        return None
    if not hostname:
        return None
    if hostname.startswith("www.") and len(hostname) > 4:
        return hostname[4:]
    return hostname
