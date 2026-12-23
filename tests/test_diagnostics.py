import pytest

from apiguard import diagnostics
from tests.conftest import make_result

STATUS_CODES = [400, 401, 403, 404, 405, 408, 409, 415, 422, 429, 500, 502, 503, 504]


@pytest.mark.parametrize("code", STATUS_CODES)
def test_every_common_status_has_a_plain_explanation(code):
    r = make_result(status_code=code, reason="X", success=False,
                    category="client_error" if code < 500 else "server_error")
    d = diagnostics.diagnose(r)
    assert d.title.startswith(str(code))
    assert d.problem and d.fixes


@pytest.mark.parametrize("cat", ["timeout", "connection", "dns", "ssl", "invalid_url", "redirects", "other"])
def test_no_response_failures_are_explained(cat):
    r = make_result(status_code=None, reason="", success=False, category=cat, body_text="", is_json=False)
    d = diagnostics.diagnose(r)
    assert d.level == "error" and d.problem and d.fixes


def test_success():
    d = diagnostics.diagnose(make_result())
    assert d.level == "success" and d.title == "It worked" and not d.fixes


def test_api_message_and_missing_login_are_shown():
    r = make_result(status_code=401, reason="Unauthorized", success=False, category="client_error",
                    body_text='{"message": "Token required"}')
    notes = diagnostics.diagnose(r).notes
    assert any("Token required" in n for n in notes)
    assert any("didn't add any login details" in n for n in notes)


def test_retry_after_and_html_notes():
    r = make_result(status_code=503, reason="Service Unavailable", success=False, category="server_error",
                    content_type="text/html", is_json=False, body_text="<html></html>",
                    response_headers={"Retry-After": "5"})
    notes = diagnostics.diagnose(r).notes
    assert any("wait 5 seconds" in n for n in notes)
    assert any("web page (HTML)" in n for n in notes)


def test_slow_success_is_flagged():
    assert any("slow" in n for n in diagnostics.diagnose(make_result(elapsed_ms=4500)).notes)


def test_website_instead_of_api_is_flagged_even_on_success():
    r = make_result(content_type="text/html; charset=utf-8", is_json=False, body_text="<!DOCTYPE html>")
    assert any("web page (HTML)" in n for n in diagnostics.diagnose(r).notes)


@pytest.mark.parametrize("url,kind", [
    ("http://192.168.1.150/", "private"), ("http://10.0.0.5:8080/api", "private"),
    ("http://172.20.1.1/", "private"), ("http://printer.local/", "private"),
    ("http://localhost:8000/", "loopback"), ("http://127.0.0.1/", "loopback"),
    ("https://api.github.com/", None), ("http://8.8.8.8/", None), ("not a url", None),
])
def test_local_address_kind(url, kind):
    assert diagnostics.local_address_kind(url) == kind


def test_timeout_on_private_ip_explains_local_network():
    r = make_result(url="http://192.168.1.150/", status_code=None, reason="", success=False,
                    category="timeout", body_text="", is_json=False)
    d = diagnostics.diagnose(r)
    assert d.title == "Server not reachable from here"
    text = " ".join([d.title, d.problem, *d.fixes, *d.notes]).lower()
    assert "wi-fi" not in text and "your network" not in text  # never guesses about the user's network
    assert any("no status code" in n for n in d.notes)


def test_refused_on_localhost_says_start_the_server():
    r = make_result(url="http://localhost:8000/", status_code=None, reason="", success=False,
                    category="connection", body_text="", is_json=False)
    assert diagnostics.diagnose(r).title == "No server answered on this device"


def test_public_timeout_keeps_generic_message():
    r = make_result(url="https://api.example.com/", status_code=None, reason="", success=False,
                    category="timeout", body_text="", is_json=False)
    assert diagnostics.diagnose(r).title == "No answer in time"


def test_responses_have_no_missing_status_note():
    assert not any("no status code" in n for n in diagnostics.diagnose(make_result()).notes)
