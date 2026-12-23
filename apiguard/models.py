"""Plain data containers used across APIGuard.

`RequestSpec` describes what the user WANTS to send.
`RequestResult` records what ACTUALLY happened (already masked - safe to display and store).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from apiguard.config import DEFAULT_TIMEOUT_S


@dataclass
class AuthConfig:
    """Authentication settings. Lives only in memory - never written to history."""

    kind: str = "none"  # none | bearer | basic | api_key
    bearer_token: str = ""
    basic_user: str = ""
    basic_password: str = ""
    api_key_name: str = "X-API-Key"
    api_key_value: str = ""
    api_key_location: str = "header"  # header | query

    def secret_values(self) -> list[str]:
        """Raw secret strings, so they can be redacted anywhere they appear."""
        return [s for s in (self.bearer_token, self.basic_password, self.api_key_value) if s]


@dataclass
class RequestSpec:
    method: str
    url: str
    params: dict[str, str] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    auth: AuthConfig = field(default_factory=AuthConfig)
    body: str = ""
    timeout_s: float = DEFAULT_TIMEOUT_S


# Error categories. "success" means the server answered with 2xx/3xx.
CATEGORY_LABELS = {
    "success": "Success",
    "client_error": "Client error",
    "server_error": "Server error",
    "timeout": "Timed out",
    "connection": "Couldn't connect",
    "dns": "Address not found",
    "ssl": "Certificate error",
    "invalid_url": "Invalid URL",
    "redirects": "Too many redirects",
    "other": "Other error",
}


@dataclass
class RequestResult:
    """Everything captured about one request/response. All secrets already masked."""

    id: str
    timestamp: str  # ISO 8601 with UTC offset
    method: str
    url: str  # requested URL (query string masked)
    params: dict[str, str]
    request_headers: dict[str, str]  # headers actually sent, masked
    request_body: str | None
    auth_kind: str
    timeout_s: float
    elapsed_ms: float
    success: bool
    category: str
    status_code: int | None = None
    reason: str = ""
    final_url: str = ""
    redirect_count: int = 0
    response_headers: dict[str, str] = field(default_factory=dict)
    content_type: str = ""
    size_bytes: int = 0
    body_text: str = ""
    body_truncated: bool = False
    is_json: bool = False
    exception_type: str = ""
    error_message: str = ""

    # ---- convenience -------------------------------------------------------
    @property
    def status_label(self) -> str:
        if self.status_code is None:
            return CATEGORY_LABELS.get(self.category, "Error")
        return f"{self.status_code} {self.reason}".strip()

    def parsed_json(self) -> Any | None:
        if not self.is_json or self.body_truncated:
            return None
        try:
            return json.loads(self.body_text)
        except ValueError:
            return None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RequestResult":
        known = {f for f in cls.__dataclass_fields__}  # ignore unknown keys from older files
        return cls(**{k: v for k, v in data.items() if k in known})
