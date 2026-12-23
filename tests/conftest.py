"""Shared test helpers. `make_result` builds RequestResult objects for OFFLINE unit tests only
(the app itself never fabricates results - it only displays real responses)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from apiguard.models import RequestResult  # noqa: E402


def make_result(**overrides) -> RequestResult:
    base = dict(
        id="t1", timestamp="2026-12-18T10:00:00.000+05:30", method="GET",
        url="https://api.example.com/users/1", params={}, request_headers={}, request_body=None,
        auth_kind="none", timeout_s=15.0, elapsed_ms=120.0, success=True, category="success",
        status_code=200, reason="OK", content_type="application/json", size_bytes=50,
        body_text='{"id": 1}', is_json=True,
    )
    base.update(overrides)
    return RequestResult(**base)
