"""UI tests with Streamlit's AppTest: pages open without errors, and sending a request works."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tests.conftest import make_result

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["tester", "history", "dashboard"]


def _page_script(name: str) -> str:
    return f"""
import sys
sys.path.insert(0, r"{ROOT}")
import streamlit as st
from frontend.components import inject_css
from frontend.navigation import get_pages
from frontend import page_{name}
st.navigation(get_pages())
inject_css()
page_{name}.render()
"""


@pytest.fixture()
def history_file(tmp_path, monkeypatch):
    path = tmp_path / "history.json"
    monkeypatch.setenv("APIGUARD_HISTORY_FILE", str(path))
    return path


def _run(name: str) -> AppTest:
    at = AppTest.from_string(_page_script(name), default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


@pytest.mark.parametrize("name", PAGES)
def test_pages_open_with_empty_history(history_file, name):
    _run(name)


@pytest.mark.parametrize("name", PAGES)
def test_pages_open_with_history(history_file, name):
    records = [make_result(id="a"),
               make_result(id="b", status_code=404, reason="Not Found", success=False, category="client_error"),
               make_result(id="c", status_code=None, reason="", success=False, category="dns", body_text="")]
    history_file.write_text(json.dumps([r.to_dict() for r in records]), encoding="utf-8")
    _run(name)


def test_whole_app_starts():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]


def test_invalid_url_is_not_sent(history_file):
    at = _run("tester")
    at.text_input(key="t_url").set_value("api.example.com").run()
    next(b for b in at.button if b.label == "Send").click().run()
    assert any("http" in e.value for e in at.error)
    assert not history_file.exists()


@pytest.mark.live
@pytest.mark.parametrize("url,expected", [
    ("https://jsonplaceholder.typicode.com/posts/1", "It worked"),
    ("https://jsonplaceholder.typicode.com/posts/99999999", "404 Not found"),
    ("https://apiguard-any-api.invalid/health", "Address not found"),
])
def test_send_to_any_api(history_file, url, expected):
    at = _run("tester")
    at.text_input(key="t_url").set_value(url).run()
    next(b for b in at.button if b.label == "Send").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert expected in " ".join(m.value for m in at.markdown)
    assert json.loads(history_file.read_text(encoding="utf-8"))[-1]["url"] == url


@pytest.mark.live
def test_token_is_never_saved(history_file):
    at = _run("tester")
    at.text_input(key="t_url").set_value("https://api.github.com/user").run()
    at.radio(key="t_auth").set_value("bearer").run()
    at.text_input(key="t_token").set_value("wrong-token-000").run()
    next(b for b in at.button if b.label == "Send").click().run()
    assert "401" in " ".join(m.value for m in at.markdown)
    assert "wrong-token-000" not in history_file.read_text(encoding="utf-8")
