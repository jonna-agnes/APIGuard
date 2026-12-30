"""Rule-based error checker.

Looks at a response (status code, body, headers, time taken) and explains in plain words:
  * what went wrong
  * how to fix it
"""
from __future__ import annotations

import ipaddress
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from backend.config import LOOPBACK_HOSTNAMES, PRIVATE_HOSTNAME_SUFFIXES, SLOW_RESPONSE_MS
from backend.models import RequestResult


@dataclass
class Diagnosis:
    level: str  # success | warning | error  (used for the colour)
    title: str
    problem: str  # what went wrong
    fixes: list[str]  # how to fix it
    notes: list[str] = field(default_factory=list)  # extra facts found in this response
    matched_rule: bool = True  # False = no specific rule fits, so the AI explains it instead


RULES_DIR = Path(__file__).parent / "rules"
Rule = tuple[str, str, list[str]]  # (title, what went wrong, how to fix it)


def _load_rules(filename: str) -> dict[str, Rule]:
    """Rules live in backend/rules/*.json so wording can change without touching code."""
    raw = json.loads((RULES_DIR / filename).read_text(encoding="utf-8"))
    return {key: (r["title"], r["problem"], r["fixes"]) for key, r in raw.items()}


STATUS_RULES: dict[int, Rule] = {int(k): v for k, v in _load_rules("status_rules.json").items()}
# Failures where no response arrived at all (timeout, dns, connection...).
NETWORK_RULES: dict[str, Rule] = _load_rules("network_rules.json")
# Timeouts / connection failures to an address that isn't on the public internet. Worded neutrally:
# the app only looks at the URL the user typed and never guesses anything about the user's network.
LOCAL_RULES: dict[str, Rule] = _load_rules("local_rules.json")


def local_address_kind(url: str) -> str | None:
    """'loopback' for this device, 'private' for a non-public address, else None.

    IP ranges come from Python's ipaddress module (the official IANA lists), not from this file.
    """
    try:
        host = (urlsplit(url.strip()).hostname or "").lower()
    except ValueError:
        return None
    if host in LOOPBACK_HOSTNAMES or host.endswith(tuple("." + h for h in LOOPBACK_HOSTNAMES)):
        return "loopback"
    if host.endswith(PRIVATE_HOSTNAME_SUFFIXES):
        return "private"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    if ip.is_loopback:
        return "loopback"
    if ip.is_private or ip.is_link_local:
        return "private"
    return None


def _generic_rule(status: int) -> tuple[str, str, list[str]]:
    if 300 <= status < 400:
        return ("Redirect", "The API pointed to a different URL.", ["Use the new URL from the Location header"])
    if status < 500:
        return ("Request rejected", "The API rejected the request.",
                ["Read the error message in the response", "Check the API docs"])
    return ("Server error", "The API's server had a problem.", ["Try again later"])


def _header(headers: dict[str, str], name: str) -> str | None:
    for k, v in headers.items():
        if k.lower() == name.lower():
            return v
    return None


def api_message(result: RequestResult) -> str | None:
    """The API's own error message, if the JSON body has one."""
    data: Any = result.parsed_json()
    if isinstance(data, dict):
        for key in ("message", "detail", "error_description", "title", "error"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()[:300]
    return None


def _notes(result: RequestResult) -> list[str]:
    notes = []
    if result.status_code is None:
        notes.append("There's no status code (like 404 or 500) because the server never replied. "
                     "Status codes are sent by the server, and this request didn't reach it.")
    msg = api_message(result)
    if msg and not result.success:
        notes.append(f'The API says: "{msg}"')
    if result.status_code == 401 and result.auth_kind == "none":
        notes.append("You didn't add any login details to this request.")
    wait = _header(result.response_headers, "Retry-After")
    if wait and result.status_code in (429, 503):
        notes.append(f"The API asks you to wait {wait} seconds before trying again.")
    allow = _header(result.response_headers, "Allow")
    if allow and result.status_code == 405:
        notes.append(f"Methods this URL accepts: {allow}")
    if result.status_code and "text/html" in result.content_type.lower():
        notes.append("This is a web page (HTML), not API data. You may have entered a website address "
                     "instead of an API URL.")
    if result.success and result.elapsed_ms > SLOW_RESPONSE_MS:
        notes.append(f"It worked, but it was slow ({result.elapsed_ms / 1000:.1f} seconds).")
    return notes


def diagnose(result: RequestResult) -> Diagnosis:
    if result.success:
        return Diagnosis("success", "It worked", "The API accepted the request and answered.", [], _notes(result))
    if result.status_code is None:
        matched = result.category in NETWORK_RULES and result.category != "other"
        title, problem, fixes = NETWORK_RULES.get(result.category, NETWORK_RULES["other"])
        local = local_address_kind(result.url) if result.category in ("timeout", "connection") else None
        if local:
            title, problem, fixes = LOCAL_RULES[local]
        return Diagnosis("error", title, problem, fixes, _notes(result), matched)
    matched = result.status_code in STATUS_RULES
    title, problem, fixes = STATUS_RULES.get(result.status_code) or _generic_rule(result.status_code)
    level = "warning" if result.status_code < 500 else "error"
    return Diagnosis(level, f"{result.status_code} {title}", problem, fixes, _notes(result), matched)
