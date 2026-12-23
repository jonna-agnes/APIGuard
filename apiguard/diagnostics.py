"""Rule-based error checker.

Looks at a response (status code, body, headers, time taken) and explains in plain words:
  * what went wrong
  * how to fix it
"""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from apiguard.config import LOOPBACK_HOSTNAMES, PRIVATE_HOSTNAME_SUFFIXES, SLOW_RESPONSE_MS
from apiguard.models import RequestResult


@dataclass
class Diagnosis:
    level: str  # success | warning | error  (used for the colour)
    title: str
    problem: str  # what went wrong
    fixes: list[str]  # how to fix it
    notes: list[str] = field(default_factory=list)  # extra facts found in this response
    matched_rule: bool = True  # False = no specific rule fits, so the AI explains it instead


# Each rule: (title, what went wrong, how to fix it)
STATUS_RULES: dict[int, tuple[str, str, list[str]]] = {
    400: ("Bad request", "The API didn't accept the data you sent.",
          ["Check the body for missing or misspelled fields",
           "Make sure the JSON is valid",
           "Read the error message in the response"]),
    401: ("Not logged in", "The API needs login details (a token or key), and they were missing or wrong.",
          ["Add your token or API key in the Auth tab",
           "Check the token is correct and not expired"]),
    403: ("Access denied", "You're logged in, but not allowed to do this.",
          ["Check your account or key has permission for this",
           "Ask the API owner for access"]),
    404: ("Not found", "Nothing exists at this URL.",
          ["Check the URL for typos",
           "Check the ID in the URL really exists",
           "Compare the path with the API docs"]),
    405: ("Wrong method", "This URL doesn't support the method you used.",
          ["Try a different method (for example GET instead of POST)",
           "Check the API docs for which methods are allowed"]),
    408: ("Request took too long", "The server stopped waiting for your request.",
          ["Try again", "Check your internet connection"]),
    409: ("Conflict", "The request clashes with existing data (for example, it already exists).",
          ["Check if the item already exists",
           "Load the latest data and try again"]),
    415: ("Wrong body format", "The API doesn't accept the format of your body.",
          ["Add the header Content-Type: application/json",
           "Send the body as JSON"]),
    422: ("Invalid data", "The body is valid JSON, but some values are not allowed.",
          ["Read the error message to see which field is wrong",
           "Check the value types and allowed values in the API docs"]),
    429: ("Too many requests", "You sent too many requests in a short time.",
          ["Wait a little and try again", "Send requests more slowly"]),
    500: ("Server error", "Something broke on the API's server. It's not caused by your request.",
          ["Try again in a few minutes",
           "If it keeps happening, contact the API owner"]),
    502: ("Bad gateway", "A server in between couldn't get a proper answer from the API.",
          ["Try again in a few minutes", "Check the API's status page"]),
    503: ("Service unavailable", "The API is down or too busy right now.",
          ["Wait and try again", "Check the API's status page"]),
    504: ("Gateway timeout", "The API took too long to answer.",
          ["Try again later", "If it keeps happening, contact the API owner"]),
}

# Failures where no response arrived at all.
NETWORK_RULES: dict[str, tuple[str, str, list[str]]] = {
    "timeout": ("No answer in time", "The API didn't respond before the time limit.",
                ["Try again", "Check the URL is correct", "The API may be slow or down"]),
    "dns": ("Address not found", "This web address couldn't be found.",
            ["Check the URL for typos", "Check your internet connection"]),
    "connection": ("Couldn't connect", "The server couldn't be reached.",
                   ["Check the URL and port number", "Make sure the server is running",
                    "Check your internet or VPN"]),
    "ssl": ("Security certificate problem", "The site's HTTPS certificate isn't trusted.",
            ["Check you're using the right https:// address",
             "For a local server, try http:// instead"]),
    "invalid_url": ("Invalid URL", "The URL isn't valid, so nothing was sent.",
                    ["Make sure it starts with http:// or https://", "Remove spaces or odd characters"]),
    "redirects": ("Redirect loop", "The URL keeps redirecting to itself.",
                  ["Try the final URL directly", "Check http vs https in the URL"]),
    "other": ("Request failed", "Something went wrong while sending the request.",
              ["Try again", "Check the URL"]),
}


# Timeouts / connection failures to an address that isn't on the public internet.
# Worded neutrally: the app only looks at the URL the user typed and never guesses
# anything about the user's own network.
LOCAL_RULES: dict[str, tuple[str, str, list[str]]] = {
    "loopback": ("No server answered on this device",
                 "This address points to the device running APIGuard, but nothing answered on it.",
                 ["Check the server program is running",
                  "Check the port number is correct"]),
    "private": ("Server not reachable from here",
                "This address isn't on the public internet, so it can only be reached from certain "
                "networks. No connection could be made to it from this device.",
                ["Check this device has access to the network the server is on",
                 "Check the server is running and the address and port are correct",
                 "Ask the server's owner how it should be accessed"]),
}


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
