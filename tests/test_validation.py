from apiguard.http_client import validate_spec
from apiguard.models import AuthConfig, RequestSpec


def test_valid_spec_has_no_errors():
    assert validate_spec(RequestSpec("GET", "https://api.example.com/users")) == []


def test_bad_inputs_are_reported():
    assert any("http" in e for e in validate_spec(RequestSpec("GET", "api.example.com")))
    assert any("placeholder" in e for e in validate_spec(RequestSpec("GET", "https://h.com/users/{id}")))
    assert any("JSON" in e for e in validate_spec(RequestSpec("POST", "https://h.com", body="{bad")))
    assert any("Timeout" in e for e in validate_spec(RequestSpec("GET", "https://h.com", timeout_s=0)))
    assert any("token" in e for e in validate_spec(RequestSpec("GET", "https://h.com", auth=AuthConfig("bearer"))))


def test_non_json_content_type_allows_plain_body():
    spec = RequestSpec("POST", "https://h.com", headers={"Content-Type": "text/plain"}, body="hello")
    assert validate_spec(spec) == []
