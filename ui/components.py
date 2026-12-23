"""Reusable UI pieces: page header, number cards, and the result view."""
from __future__ import annotations

import html
import re

import pandas as pd
import streamlit as st

from apiguard.diagnostics import diagnose
from apiguard.models import RequestResult
from ui.ai_panel import show_ai_panel

PREVIEW_LINES = 20  # long text responses show this many lines first
MAX_SHOWN_CHARS = 20_000  # protect the browser from huge responses

# The few response headers worth knowing about, with what they mean in plain words.
KEY_HEADERS = {
    "content-type": "What kind of data came back (for example JSON or a web page).",
    "retry-after": "How long to wait before trying again.",
    "location": "The address you were sent to instead.",
    "allow": "Which methods (GET, POST...) this URL accepts.",
    "www-authenticate": "Which kind of login the API expects.",
    "x-ratelimit-remaining": "How many more requests you can send right now.",
    "x-ratelimit-reset": "When your request limit resets.",
}

CSS = """
<style>
.block-container {padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1200px;}
.ag-header h1 {font-size: 1.65rem; margin: 0 0 .15rem 0; padding: 0; color: #0F172A;}
.ag-header p {color: #475569; margin: 0 0 1.1rem 0;}
.ag-card {background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; padding: 14px 16px;}
.ag-card-label {font-size: .8rem; color: #64748B; font-weight: 600;}
.ag-card-value {font-size: 1.6rem; font-weight: 700; color: #0F172A;}
.ag-badge {display: inline-block; padding: 2px 10px; border-radius: 999px; font-weight: 600; font-size: .85rem;}
.ag-success {background: #DCFCE7; color: #166534;}
.ag-warning {background: #FEF3C7; color: #92400E;}
.ag-error {background: #FEE2E2; color: #991B1B;}
.ag-statusline {display: flex; gap: 28px; align-items: center; padding: 10px 14px; background: #FFFFFF;
                border: 1px solid #E2E8F0; border-radius: 10px; margin-bottom: .7rem;}
.ag-statusline .k {color: #64748B; font-size: .78rem;}
.ag-statusline .v {font-weight: 600; color: #0F172A;}
.ag-box {border-radius: 10px; padding: 14px 18px; margin-bottom: .8rem; border: 1px solid;}
.ag-box h3 {margin: 0 0 4px 0; font-size: 1.1rem;}
.ag-box p, .ag-box li {margin: 0; font-size: .95rem;}
.ag-box ul {margin: 6px 0 0 1.1rem; padding: 0;}
.ag-box-success {background: #F0FDF4; border-color: #BBF7D0;} .ag-box-success h3 {color: #166534;}
.ag-box-warning {background: #FFFBEB; border-color: #FDE68A;} .ag-box-warning h3 {color: #92400E;}
.ag-box-error {background: #FEF2F2; border-color: #FECACA;} .ag-box-error h3 {color: #991B1B;}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(value: object) -> str:
    return html.escape(str(value))


def page_header(title: str, subtitle: str) -> None:
    st.markdown(f'<div class="ag-header"><h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div>',
                unsafe_allow_html=True)


def number_card(label: str, value: str) -> None:
    st.markdown(f'<div class="ag-card"><div class="ag-card-label">{esc(label)}</div>'
                f'<div class="ag-card-value">{esc(value)}</div></div>', unsafe_allow_html=True)


def fmt_ms(ms: float | None) -> str:
    if ms is None:
        return "–"
    return f"{ms:,.0f} ms" if ms < 10_000 else f"{ms / 1000:,.1f} s"


def fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    return f"{n / 1024:.1f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def is_web_page(result: RequestResult) -> bool:
    if "text/html" in result.content_type.lower():
        return True
    start = result.body_text.lstrip()[:15].lower()
    return start.startswith(("<!doctype html", "<html"))


def page_title(body: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", body[:50_000], re.IGNORECASE | re.DOTALL)
    return html.unescape(" ".join(m.group(1).split()))[:120] if m else ""


def split_preview(text: str, lines: int = PREVIEW_LINES) -> tuple[str, bool]:
    """(first `lines` lines, whether anything was left out)."""
    parts = text.splitlines()
    if len(parts) <= lines and len(text) <= 3_000:
        return text, False
    return "\n".join(parts[:lines])[:3_000], True


def key_headers(headers: dict[str, str]) -> list[tuple[str, str, str]]:
    """(name, value, meaning) for the headers in KEY_HEADERS, in that order."""
    by_lower = {k.lower(): (k, v) for k, v in headers.items()}
    return [(*by_lower[h], meaning) for h, meaning in KEY_HEADERS.items() if h in by_lower]


def _show_body(result: RequestResult) -> None:
    if result.status_code is None:
        st.caption("No response was received, so there's nothing to show here.")
        with st.expander("Technical details"):
            st.code(result.error_message, wrap_lines=True)
    elif not result.body_text:
        st.caption("The response is empty.")
    elif (data := result.parsed_json()) is not None:
        st.json(data, expanded=2)
    elif is_web_page(result):
        title = page_title(result.body_text)
        st.markdown("**Web page code (hidden)**" + (f" · Page title: *{esc(title)}*" if title else ""))
        st.caption("This is code for a browser to draw a page, so it isn't useful to read here.")
        with st.expander("Show raw HTML"):
            st.code(result.body_text[:MAX_SHOWN_CHARS], language="html", wrap_lines=True)
    else:
        preview, cut = split_preview(result.body_text)
        st.code(preview, wrap_lines=True)
        if cut:
            with st.expander(f"Show all ({len(result.body_text.splitlines()):,} lines)"):
                st.code(result.body_text[:MAX_SHOWN_CHARS], wrap_lines=True)


def _show_headers(result: RequestResult, key: str) -> None:
    if not result.response_headers:
        st.caption("No headers.")
        return
    important = key_headers(result.response_headers)
    if important:
        st.markdown("**Headers worth knowing**")
        st.dataframe(pd.DataFrame(important, columns=["Name", "Value", "What it means"]),
                     hide_index=True, width="stretch", key=f"{key}_key_headers")
    else:
        st.caption("None of the commonly useful headers were sent. The full list is below.")
    with st.expander(f"All headers ({len(result.response_headers)})"):
        st.dataframe(pd.DataFrame(result.response_headers.items(), columns=["Name", "Value"]),
                     hide_index=True, width="stretch", key=f"{key}_headers")


def show_result(result: RequestResult, key: str, auto_ai: bool = False) -> None:
    """Status, time and size, then what went wrong / how to fix it, the AI box, then the response."""
    d = diagnose(result)
    st.markdown(
        f'<div class="ag-statusline">'
        f'<div><div class="k">Status</div><div class="v"><span class="ag-badge ag-{d.level}">'
        f'{esc(result.status_label)}</span></div></div>'
        f'<div><div class="k">Time</div><div class="v">{esc(fmt_ms(result.elapsed_ms))}</div></div>'
        f'<div><div class="k">Size</div><div class="v">{esc(fmt_bytes(result.size_bytes))}</div></div>'
        f'</div>', unsafe_allow_html=True)

    if d.level == "success":
        body = f"<p>{esc(d.problem)}</p>"
    else:
        body = (f"<p><b>What went wrong:</b> {esc(d.problem)}</p><p style='margin-top:8px'><b>How to fix it:</b></p>"
                "<ul>" + "".join(f"<li>{esc(f)}</li>" for f in d.fixes) + "</ul>")
    st.markdown(f'<div class="ag-box ag-box-{d.level}"><h3>{esc(d.title)}</h3>{body}</div>', unsafe_allow_html=True)
    for note in d.notes:
        st.info(note)
    show_ai_panel(result, d, key, auto=auto_ai)

    tab_body, tab_headers = st.tabs(["Response", f"Headers ({len(result.response_headers)})"])
    with tab_body:
        _show_body(result)
    with tab_headers:
        _show_headers(result, key)
