"""Live tests of the HTTP client against real public APIs. Run with:  pytest -m live

api.testingapis.com is used here only as a test fixture because it can produce auth failures,
503s, timeouts and rate limits on demand. The app itself has no built-in target API."""
import uuid

import pytest

from apiguard.http_client import send_request
from apiguard.models import AuthConfig, RequestSpec

pytestmark = pytest.mark.live

BASE_URL = "https://api.testingapis.com"
DEMO_BEARER_TOKEN = "apibee-token-123"  # published demo token, not a secret


def test_bearer_success_and_token_never_exposed():
    r = send_request(RequestSpec("GET", f"{BASE_URL}/api/auth/bearer", auth=AuthConfig("bearer", DEMO_BEARER_TOKEN)))
    assert r.status_code == 200
    blob = str(r.to_dict())
    assert DEMO_BEARER_TOKEN not in blob  # not in headers, body (API echoes it!) or anywhere else


def test_missing_bearer_gives_401():
    r = send_request(RequestSpec("GET", f"{BASE_URL}/api/auth/bearer"))
    assert r.status_code == 401 and not r.success and r.category == "client_error"


def test_status_simulator_503_has_retry_after():
    r = send_request(RequestSpec("GET", f"{BASE_URL}/api/status/503"))
    headers = {k.lower(): v for k, v in r.response_headers.items()}  # header names are case-insensitive
    assert r.status_code == 503 and headers.get("retry-after") == "5"


def test_client_timeout_is_captured_not_raised():
    r = send_request(RequestSpec("GET", f"{BASE_URL}/api/chaos/timeout", params={"seconds": "10"}, timeout_s=2))
    assert r.status_code is None and r.category == "timeout" and 1900 < r.elapsed_ms < 6000


def test_dns_failure_is_captured():
    r = send_request(RequestSpec("GET", "https://apiguard-test.invalid/", timeout_s=5))
    assert r.category == "dns"


def test_rate_limit_429_on_sixth_request():
    headers = {"X-Client-Id": f"apiguard-test-{uuid.uuid4().hex[:8]}"}
    codes = [send_request(RequestSpec("GET", f"{BASE_URL}/api/RateLimit", headers=headers)).status_code
             for _ in range(6)]
    assert codes[:5] == [200] * 5 and codes[5] == 429



def test_other_public_api_works():
    r = send_request(RequestSpec("GET", "https://jsonplaceholder.typicode.com/posts/1"))
    assert r.status_code == 200 and r.parsed_json()["id"] == 1
