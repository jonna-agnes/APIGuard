"""The ONLY module that sends HTTP requests.

Flow:  validate_spec()  ->  send_request()  ->  RequestResult (masked, safe to show/store)

Key API concepts used here:
* Method   - the verb (GET reads, POST creates, PUT replaces, PATCH partially updates, DELETE removes).
* Headers  - metadata such as Content-Type (format of the body) and Authorization (who you are).
* Query    - key=value pairs after '?' in the URL, usually filters or paging.
* Body     - the payload (JSON here) sent with POST/PUT/PATCH.
* Status   - 2xx success, 3xx redirect, 4xx the request was wrong, 5xx the server failed.
* Timeout  - how long we are willing to wait. A request with no response has NO status code;
             it fails with an exception (timeout, DNS, connection refused, SSL...).

No automatic retries: `requests` does not retry by default and we keep it that way, because
repeating POST/PUT/PATCH/DELETE could create duplicates or change data twice.
"""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests
from requests.auth import HTTPBasicAuth

from apiguard import security
from apiguard.config import (
    BODY_METHODS,
    HTTP_METHODS,
    MAX_BODY_CHARS_DISPLAY,
    MAX_TIMEOUT_S,
    MIN_TIMEOUT_S,
    USER_AGENT,
)
from apiguard.models import RequestResult, RequestSpec

_DNS_MARKERS = (
    "nameresolutionerror", "failed to resolve", "getaddrinfo failed", "name or service not known",
    "nodename nor servname", "no address associated", "temporary failure in name resolution",
)


# --------------------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------------------
def body_is_json(headers: dict[str, str]) -> bool:
    """The body is treated as JSON unless the user set a non-JSON Content-Type."""
    for k, v in headers.items():
        if k.lower() == "content-type":
            return "json" in v.lower()
    return True


def validate_spec(spec: RequestSpec) -> list[str]:
    """Return a list of human-readable problems. Empty list = OK to send."""
    errors: list[str] = []
    if spec.method not in HTTP_METHODS:
        errors.append(f"Unsupported method '{spec.method}'. Use one of {', '.join(HTTP_METHODS)}.")

    url = spec.url.strip()
    if not url:
        errors.append("URL is empty.")
    elif "{" in url or "}" in url:
        errors.append("URL still contains a placeholder such as {id}. Replace it with a real value.")
    elif " " in url:
        errors.append("URL contains spaces. Encode them (%20) or remove them.")
    else:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            errors.append("URL must start with http:// or https://.")
        elif not parts.hostname:
            errors.append("URL has no host name (e.g. api.example.com).")

    if not (MIN_TIMEOUT_S <= spec.timeout_s <= MAX_TIMEOUT_S):
        errors.append(f"Timeout must be between {MIN_TIMEOUT_S:g} and {MAX_TIMEOUT_S:g} seconds.")

    for name in spec.headers:
        if not security.is_valid_header_name(name):
            errors.append(f"Header name '{name}' is invalid (no spaces, colons or special characters).")
    for name in spec.params:
        if not name.strip():
            errors.append("A query parameter has an empty name.")

    auth = spec.auth
    if auth.kind == "bearer" and not auth.bearer_token.strip():
        errors.append("Bearer authentication selected but the token is empty.")
    elif auth.kind == "basic" and not auth.basic_user:
        errors.append("Basic authentication selected but the username is empty.")
    elif auth.kind == "api_key":
        if not auth.api_key_name.strip() or not auth.api_key_value:
            errors.append("API key authentication needs both a key name and a value.")
        elif auth.api_key_location == "header" and not security.is_valid_header_name(auth.api_key_name):
            errors.append(f"API key header name '{auth.api_key_name}' is invalid.")

    if spec.method in BODY_METHODS and spec.body.strip() and body_is_json(spec.headers):
        try:
            json.loads(spec.body)
        except ValueError as exc:
            errors.append(f"Request body is not valid JSON: {exc}")
    return errors


# --------------------------------------------------------------------------------------
# Sending
# --------------------------------------------------------------------------------------
def _build_request(spec: RequestSpec) -> requests.Request:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json, */*;q=0.8"}
    headers.update({k.strip(): v for k, v in spec.headers.items() if k.strip()})
    params = {k.strip(): v for k, v in spec.params.items() if k.strip()}
    auth = None

    # Authentication: each scheme puts the credential in a different place.
    a = spec.auth
    if a.kind == "bearer":
        headers["Authorization"] = f"Bearer {a.bearer_token.strip()}"
    elif a.kind == "basic":
        auth = HTTPBasicAuth(a.basic_user, a.basic_password)  # base64(user:pass)
    elif a.kind == "api_key":
        if a.api_key_location == "query":
            params[a.api_key_name.strip()] = a.api_key_value
        else:
            headers[a.api_key_name.strip()] = a.api_key_value

    data = None
    if spec.method in BODY_METHODS and spec.body.strip():
        data = spec.body.encode("utf-8")
        if not any(k.lower() == "content-type" for k in headers):
            headers["Content-Type"] = "application/json"  # tell the server what format the body is in
    return requests.Request(spec.method, spec.url.strip(), headers=headers, params=params, data=data, auth=auth)


def _classify_exception(exc: Exception) -> tuple[str, str]:
    """Map a requests exception to (category, plain-English message)."""
    text = str(exc)
    low = text.lower()
    # Order matters: SSLError and ConnectTimeout are both subclasses of ConnectionError.
    if isinstance(exc, requests.exceptions.SSLError):
        return "ssl", "The secure (TLS/SSL) connection could not be established."
    if isinstance(exc, requests.exceptions.ConnectTimeout):
        return "timeout", "Timed out while trying to CONNECT to the server (no connection was made)."
    if isinstance(exc, requests.exceptions.ReadTimeout):
        return "timeout", "Connected, but the server did not send a response within the timeout."
    if isinstance(exc, requests.exceptions.TooManyRedirects):
        return "redirects", "The server kept redirecting (redirect loop)."
    if isinstance(exc, (requests.exceptions.MissingSchema, requests.exceptions.InvalidSchema,
                        requests.exceptions.InvalidURL, requests.exceptions.URLRequired)):
        return "invalid_url", "The URL is not valid."
    if isinstance(exc, requests.exceptions.ConnectionError):
        if any(m in low for m in _DNS_MARKERS):
            return "dns", "The host name could not be resolved to an IP address (DNS lookup failed)."
        if "refused" in low:
            return "connection", "The server actively refused the connection (nothing listening on that port)."
        if isinstance(exc, requests.exceptions.ProxyError):
            return "connection", "Could not connect through the configured proxy."
        return "connection", "The connection failed or was dropped before a response was received."
    if isinstance(exc, (requests.exceptions.InvalidHeader, requests.exceptions.InvalidJSONError)):
        return "invalid_url", "The request could not be built (invalid header or body)."
    return "other", "An unexpected error occurred while sending the request."


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def send_request(spec: RequestSpec) -> RequestResult:
    """Send ONE request (never retried) and return a masked RequestResult. Never raises."""
    secrets = spec.auth.secret_values()
    secrets += [v for k, v in spec.headers.items() if security.is_sensitive_header(k)]
    secrets += [v for k, v in spec.params.items() if security.is_sensitive_key(k)]

    timestamp = _now_iso()
    req = _build_request(spec)
    shown_body = None
    if req.data:
        shown_body = security.sanitize_body(spec.body, body_is_json(spec.headers), secrets)

    base = dict(
        id=uuid.uuid4().hex[:12],
        timestamp=timestamp,
        method=spec.method,
        url=security.mask_url(spec.url.strip()),
        params=security.mask_params({k: v for k, v in req.params.items()}),
        request_headers=security.mask_headers(dict(req.headers)),
        request_body=shown_body,
        auth_kind=spec.auth.kind,
        timeout_s=spec.timeout_s,
    )

    session = requests.Session()
    start = time.perf_counter()  # high-resolution clock, ideal for measuring durations
    try:
        prepared = session.prepare_request(req)
        # Record the headers exactly as they will go on the wire (incl. Basic auth, Content-Length).
        base["request_headers"] = security.mask_headers(dict(prepared.headers))
        response = session.send(prepared, timeout=spec.timeout_s, allow_redirects=True)
        raw = response.content  # reading the body is part of the measured time
        elapsed_ms = (time.perf_counter() - start) * 1000
    except Exception as exc:  # noqa: BLE001 - every failure must become a result, not a crash
        elapsed_ms = (time.perf_counter() - start) * 1000
        category, message = _classify_exception(exc)
        return RequestResult(
            **base, elapsed_ms=round(elapsed_ms, 1), success=False, category=category,
            exception_type=type(exc).__name__, error_message=f"{message} Details: {security.redact_text(str(exc), secrets)}",
        )
    finally:
        session.close()

    content_type = response.headers.get("Content-Type", "")
    text = response.text if raw else ""
    is_json = "json" in content_type.lower()
    if not is_json and text.lstrip()[:1] in ("{", "["):
        try:
            json.loads(text)
            is_json = True
        except ValueError:
            pass
    safe_text = security.sanitize_body(text, is_json, secrets)
    truncated = len(safe_text) > MAX_BODY_CHARS_DISPLAY
    if truncated:
        safe_text = safe_text[:MAX_BODY_CHARS_DISPLAY]

    resp_headers = security.mask_headers(dict(response.headers))
    resp_headers = {k: security.redact_text(v, secrets) for k, v in resp_headers.items()}

    status = response.status_code
    if 200 <= status < 400:
        category = "success"
    elif status < 500:
        category = "client_error"
    else:
        category = "server_error"

    return RequestResult(
        **base,
        elapsed_ms=round(elapsed_ms, 1),
        success=category == "success",
        category=category,
        status_code=status,
        reason=response.reason or "",
        final_url=security.mask_url(response.url),
        redirect_count=len(response.history),
        response_headers=resp_headers,
        content_type=content_type,
        size_bytes=len(raw),
        body_text=safe_text,
        body_truncated=truncated,
        is_json=is_json,
    )
