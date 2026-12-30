"""How responses and headers are presented."""
import pytest
from streamlit.testing.v1 import AppTest

from frontend import components as c
from tests.conftest import make_result


@pytest.mark.parametrize("ctype,body,expected", [
    ("text/html; charset=utf-8", "<p>hi</p>", True),
    ("", "  <!DOCTYPE html><html>", True),
    ("text/plain", "<html><body>", True),
    ("application/json", '{"a": 1}', False),
    ("text/plain", "hello", False),
])
def test_web_pages_are_recognised(ctype, body, expected):
    assert c.is_web_page(make_result(content_type=ctype, body_text=body, is_json=False)) is expected


def test_page_title():
    assert c.page_title("<html><head><title>\n  OpenRouter &amp; Co </title>") == "OpenRouter & Co"
    assert c.page_title("<html>no title</html>") == ""


def test_long_text_is_previewed():
    short = "a\nb\nc"
    assert c.split_preview(short) == (short, False)
    long = "\n".join(f"line {i}" for i in range(100))
    preview, cut = c.split_preview(long)
    assert cut and len(preview.splitlines()) == c.PREVIEW_LINES
    one_huge_line = "x" * 10_000
    preview, cut = c.split_preview(one_huge_line)
    assert cut and len(preview) == 3_000


def test_key_headers_found_case_insensitively_in_fixed_order():
    headers = {"Server": "nginx", "retry-after": "30", "Content-Type": "application/json", "Date": "today"}
    names = [h[0] for h in c.key_headers(headers)]
    assert names == ["Content-Type", "retry-after"]
    assert all(meaning for _, _, meaning in c.key_headers(headers))
    assert c.key_headers({"Server": "nginx"}) == []


SCRIPT = """
import sys
sys.path.insert(0, r"{root}")
import json
from frontend import components as c
from backend.models import RequestResult
c.show_result(RequestResult.from_dict(json.loads({data!r})), key="k")
"""


@pytest.mark.parametrize("overrides", [
    dict(content_type="text/html", is_json=False,
         body_text="<!DOCTYPE html><html><head><title>Site</title></head>" + "<div>x</div>\n" * 500),
    dict(content_type="text/plain", is_json=False, body_text="\n".join(str(i) for i in range(500))),
    dict(response_headers={"Server": "nginx"}),
    dict(response_headers={}),
])
def test_result_view_renders(overrides):
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    data = json.dumps(make_result(**overrides).to_dict())
    at = AppTest.from_string(SCRIPT.format(root=root, data=data), default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    labels = [e.label for e in at.expander]
    if overrides.get("content_type") == "text/html":
        assert "Show raw HTML" in labels
    if overrides.get("content_type") == "text/plain":
        assert any(l.startswith("Show all") for l in labels)
    if overrides.get("response_headers"):
        assert any(l.startswith("All headers") for l in labels)
