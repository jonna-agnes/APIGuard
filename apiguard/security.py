"""Secret masking.

Rule: secrets may be SENT to the API, but must never be SHOWN in the UI or SAVED in history.
Everything that leaves `http_client.send_request` has passed through these functions.
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

MASK = "••••••••"

# Header names that always carry credentials.
_SENSITIVE_HEADERS = {
    "authorization", "proxy-authorization", "x-api-key", "api-key", "apikey",
    "x-auth-token", "x-access-token", "cookie", "set-cookie",
}
# Any header/param/JSON key containing one of these words is treated as sensitive.
_SENSITIVE_WORDS = ("token", "secret", "password", "passwd", "api_key", "apikey", "api-key", "auth", "cookie", "session")
# Query parameters that commonly carry credentials.
_SENSITIVE_PARAMS = {"key", "api_key", "apikey", "token", "access_token", "password", "secret", "client_secret", "sig", "signature"}
# Header names that contain a sensitive word but are not secrets themselves.
_SAFE_HEADERS = {"www-authenticate", "x-ratelimit-reset", "x-ratelimit-limit", "x-ratelimit-remaining"}


def is_sensitive_header(name: str) -> bool:
    n = name.strip().lower()
    if n in _SAFE_HEADERS:
        return False
    return n in _SENSITIVE_HEADERS or any(w in n for w in _SENSITIVE_WORDS)


def is_sensitive_key(name: str) -> bool:
    """For query parameters and JSON keys."""
    n = name.strip().lower()
    return n in _SENSITIVE_PARAMS or any(w in n for w in _SENSITIVE_WORDS if w not in ("auth", "session"))


def mask_header_value(name: str, value: str) -> str:
    # Keep the scheme ("Bearer", "Basic") so the log still shows HOW you authenticated.
    if name.strip().lower() in ("authorization", "proxy-authorization") and " " in value.strip():
        scheme = value.strip().split(" ", 1)[0]
        return f"{scheme} {MASK}"
    return MASK


def mask_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k: (mask_header_value(k, v) if is_sensitive_header(k) else v) for k, v in headers.items()}


def mask_params(params: dict[str, str]) -> dict[str, str]:
    return {k: (MASK if is_sensitive_key(k) else v) for k, v in params.items()}


def mask_url(url: str) -> str:
    """Mask sensitive query-string values and any user:password@ in the URL."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    netloc = parts.netloc
    if "@" in netloc:
        netloc = f"{MASK}@{netloc.rsplit('@', 1)[1]}"
    query = parts.query
    if query:
        pairs = parse_qsl(query, keep_blank_values=True)
        query = urlencode([(k, MASK if is_sensitive_key(k) else v) for k, v in pairs], safe="•")
    return urlunsplit((parts.scheme, netloc, parts.path, query, parts.fragment))


def redact_text(text: str, secrets: list[str]) -> str:
    """Replace exact secret values wherever they appear (e.g. an API echoing your token)."""
    for s in sorted({s for s in secrets if s and len(s) >= 4}, key=len, reverse=True):
        text = text.replace(s, MASK)
    return text


def mask_json(obj: Any, secrets: list[str]) -> Any:
    """Recursively mask values of sensitive keys and any known secret strings."""
    if isinstance(obj, dict):
        return {k: (MASK if is_sensitive_key(str(k)) and isinstance(v, (str, int, float)) and v != ""
                    else mask_json(v, secrets)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [mask_json(v, secrets) for v in obj]
    if isinstance(obj, str):
        return redact_text(obj, secrets)
    return obj


def sanitize_body(text: str, is_json: bool, secrets: list[str]) -> str:
    """Return a display/storage-safe version of a request or response body."""
    if not text:
        return text
    if is_json:
        try:
            return json.dumps(mask_json(json.loads(text), secrets), indent=2, ensure_ascii=False)
        except ValueError:
            pass
    return redact_text(text, secrets)


_HEADER_NAME_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")


def is_valid_header_name(name: str) -> bool:
    """RFC 9110 'token' characters only - no spaces or colons."""
    return bool(_HEADER_NAME_RE.match(name))
