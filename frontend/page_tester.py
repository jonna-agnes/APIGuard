"""API Tester: pick a method, paste a URL, press Send."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from backend.config import BODY_METHODS, HTTP_METHODS
from backend.http_client import send_request, validate_spec
from backend.models import AuthConfig, RequestSpec
from frontend import components as c
from frontend.state import get_store

AUTH_OPTIONS = {"none": "None", "bearer": "Bearer token", "basic": "Username & password", "api_key": "API key"}


def _headers_from_table(df: pd.DataFrame) -> dict[str, str]:
    headers = {}
    for _, row in df.iterrows():
        name, value = row.get("Name"), row.get("Value")
        if isinstance(name, str) and name.strip():
            headers[name.strip()] = value if isinstance(value, str) else ""
    return headers


def _auth() -> AuthConfig:
    s = st.session_state
    return AuthConfig(kind=s.t_auth, bearer_token=s.get("t_token", ""), basic_user=s.get("t_user", ""),
                      basic_password=s.get("t_pass", ""), api_key_name=s.get("t_key_name", "X-API-Key"),
                      api_key_value=s.get("t_key_value", ""))


def render() -> None:
    c.page_header("API Tester", "Pick a method, paste any API URL and press Send.")
    s = st.session_state
    s.setdefault("t_auth", "none")
    s.setdefault("t_key_name", "X-API-Key")

    with st.container(border=True):
        col_m, col_u, col_b = st.columns([1, 5, 1], vertical_alignment="bottom")
        method = col_m.selectbox("Method", HTTP_METHODS, key="t_method")
        col_u.text_input("URL", key="t_url", placeholder="https://api.example.com/users")
        send = col_b.button("Send", type="primary", width="stretch")

        tab_headers, tab_auth, tab_body = st.tabs(["Headers", "Auth", "Body"])
        with tab_headers:
            headers_df = st.data_editor(pd.DataFrame({"Name": [""], "Value": [""]}, dtype="string"),
                                        num_rows="dynamic", hide_index=True, width="stretch", key="t_headers")
        with tab_auth:
            st.radio("Type", list(AUTH_OPTIONS), format_func=AUTH_OPTIONS.get, key="t_auth", horizontal=True)
            if s.t_auth == "bearer":
                st.text_input("Token", key="t_token", type="password")
            elif s.t_auth == "basic":
                a, b = st.columns(2)
                a.text_input("Username", key="t_user")
                b.text_input("Password", key="t_pass", type="password")
            elif s.t_auth == "api_key":
                a, b = st.columns(2)
                a.text_input("Header name", key="t_key_name")
                b.text_input("Key", key="t_key_value", type="password")
        with tab_body:
            if method in BODY_METHODS:
                st.text_area("JSON body", key="t_body", height=180, placeholder='{\n  "name": "value"\n}')
            else:
                st.caption(f"{method} requests don't have a body.")

    if send:
        spec = RequestSpec(method=method, url=s.get("t_url", "").strip(),
                           headers=_headers_from_table(headers_df), auth=_auth(),
                           body=s.get("t_body", "") if method in BODY_METHODS else "")
        errors = validate_spec(spec)
        if errors:
            for e in errors:
                st.error(e)
        else:
            with st.spinner("Sending..."):
                result = send_request(spec)
            get_store().add(result)
            s.t_result_id = result.id

    result = get_store().get(s.get("t_result_id", ""))
    if result:
        c.show_result(result, key=f"t_{result.id}", auto_ai=True)
