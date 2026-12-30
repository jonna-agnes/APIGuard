"""The app's three pages."""
from __future__ import annotations

import streamlit as st


def get_pages() -> list[st.Page]:
    from frontend import page_dashboard, page_history, page_tester

    return [
        st.Page(page_tester.render, title="API Tester", icon=":material/send:", default=True),
        st.Page(page_history.render, title="History", icon=":material/history:", url_path="history"),
        st.Page(page_dashboard.render, title="Dashboard", icon=":material/space_dashboard:", url_path="dashboard"),
    ]
