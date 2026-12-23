from apiguard import security
from apiguard.security import MASK


def test_authorization_header_keeps_scheme_but_hides_token():
    out = security.mask_headers({"Authorization": "Bearer abc123secret", "Accept": "application/json"})
    assert out["Authorization"] == f"Bearer {MASK}"
    assert out["Accept"] == "application/json"


def test_api_key_and_custom_secret_headers_are_masked():
    out = security.mask_headers({"X-API-Key": "k-123", "X-Client-Secret": "s", "WWW-Authenticate": "Bearer"})
    assert out["X-API-Key"] == MASK and out["X-Client-Secret"] == MASK
    assert out["WWW-Authenticate"] == "Bearer"  # not a secret


def test_query_params_and_url_are_masked():
    assert security.mask_params({"api_key": "k", "limit": "5"}) == {"api_key": MASK, "limit": "5"}
    url = security.mask_url("https://user:pw@h.com/p?api_key=abcd&page=2")
    assert "abcd" not in url and "pw" not in url and "page=2" in url


def test_json_body_keys_and_echoed_secrets_are_masked():
    text = '{"token": "apibee-token-123", "note": "your key is apibee-key-123", "author": "x"}'
    out = security.sanitize_body(text, True, ["apibee-key-123"])
    assert "apibee-token-123" not in out and "apibee-key-123" not in out
    assert '"author": "x"' in out  # 'author' contains 'auth' but is not sensitive


def test_header_name_validation():
    assert security.is_valid_header_name("X-Client-Id")
    assert not security.is_valid_header_name("Bad Header")
    assert not security.is_valid_header_name("a:b")
