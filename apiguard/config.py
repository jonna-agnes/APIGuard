"""Central configuration for APIGuard.

APIGuard is API-agnostic: there is no built-in target. The user types the URL of
whatever HTTP/HTTPS API they want to test.
"""
from __future__ import annotations

import os
from pathlib import Path

# --- Request defaults -------------------------------------------------------
# A timeout is essential: without one, `requests` can wait forever on a hung server.
DEFAULT_TIMEOUT_S = 15.0
MIN_TIMEOUT_S = 1.0
MAX_TIMEOUT_S = 120.0
SLOW_RESPONSE_MS = 2000  # responses slower than this are flagged as "slow"

HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
# Methods that normally carry a request body.
BODY_METHODS = {"POST", "PUT", "PATCH"}

# Host names that are never on the public internet (RFC 6761 / RFC 6762).
# IP address ranges are not listed here: Python's ipaddress module supplies them.
LOOPBACK_HOSTNAMES = ("localhost",)
PRIVATE_HOSTNAME_SUFFIXES = (".local", ".internal", ".lan", ".home.arpa")

# --- AI helper (OpenRouter) ----------------------------------------------------------
# Used only for errors the rules don't cover, and when you ask for an AI explanation or a
# follow-up. The key lives in .streamlit/secrets.toml as OPENROUTER_API_KEY; the model can be
# changed there with OPENROUTER_MODEL without touching the code.
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
AI_DEFAULT_MODEL = "anthropic/claude-opus-5.5"
AI_REASONING_EFFORT = "low"  # short explanations don't need deep thinking; keeps answers fast
AI_MAX_TOKENS = 1500  # short answers; also the most one answer can cost
AI_TIMEOUT_S = 90.0
AI_MAX_BODY_CHARS = 4000  # how much of the response body the AI sees

USER_AGENT = "APIGuard/1.0 (portfolio API troubleshooting toolkit)"

# --- Storage ----------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HISTORY_FILE = PROJECT_ROOT / "data" / "history.json"


def history_file() -> Path:
    """History location; override with the APIGUARD_HISTORY_FILE environment variable (used by tests)."""
    return Path(os.environ.get("APIGUARD_HISTORY_FILE", DEFAULT_HISTORY_FILE))
MAX_HISTORY_RECORDS = 500
MAX_BODY_CHARS_DISPLAY = 200_000  # protect the browser from huge responses
MAX_BODY_CHARS_STORED = 20_000  # keep the history file small

# --- Colours (shared by CSS and charts) ---------------------------------------
COLOR_PRIMARY = "#2563EB"
COLOR_SUCCESS = "#16A34A"
COLOR_ERROR = "#DC2626"
COLOR_WARNING = "#D97706"
