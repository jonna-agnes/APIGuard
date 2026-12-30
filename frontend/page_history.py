"""History: every request you've sent. Click a row to see it again."""
from __future__ import annotations

import streamlit as st

from backend import analytics
from frontend import components as c
from frontend.state import get_store


def render() -> None:
    c.page_header("History", "Every request you've sent. Click a row to see it again.")
    store = get_store()
    if store.load_error:
        st.warning(store.load_error)
    if not store.records:
        st.info("No requests yet. Send one from the API Tester.")
        return

    df = analytics.to_dataframe(store.records).sort_values("timestamp", ascending=False)
    event = st.dataframe(
        df[["timestamp", "method", "url", "status", "elapsed_ms"]], hide_index=True, width="stretch",
        height=320, on_select="rerun", selection_mode="single-row", key="h_table",
        column_config={
            "timestamp": st.column_config.DatetimeColumn("Time", format="DD MMM, HH:mm:ss"),
            "method": "Method", "url": "URL", "status": "Status",
            "elapsed_ms": st.column_config.NumberColumn("Time taken", format="%.0f ms"),
        })
    if st.button("Clear history"):
        store.clear()
        st.session_state.pop("t_result_id", None)
        st.rerun()

    rows = event.selection.rows if event and event.selection else []
    if rows:
        result = store.get(df.iloc[rows[0]]["id"])
        st.markdown(f"#### {result.method} {c.esc(result.url)}")
        c.show_result(result, key=f"h_{result.id}")
