"""Dashboard: a quick summary of all the requests you've sent."""
from __future__ import annotations

import streamlit as st

from backend import analytics
from frontend import charts
from frontend import components as c
from frontend.state import get_store


def render() -> None:
    c.page_header("Dashboard", "A quick summary of all the requests you've sent.")
    store = get_store()
    if not store.records:
        st.info("No requests yet. Send one from the API Tester.")
        return

    df = analytics.to_dataframe(store.records)
    s = analytics.summary(df)
    k1, k2, k3 = st.columns(3)
    with k1:
        c.number_card("Total requests", f"{s['total']:,}")
    with k2:
        c.number_card("Success rate", f"{s['success_rate']:.0f}%")
    with k3:
        c.number_card("Average time", c.fmt_ms(s["avg_ms"]))

    st.write("")
    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True):
        st.markdown("**Status codes**")
        st.plotly_chart(charts.status_chart(analytics.status_counts(df)), width="stretch")
    with right, st.container(border=True):
        st.markdown("**Response time**")
        times = analytics.response_times(df)
        if times.empty:
            st.caption("No request has got an answer yet.")
        else:
            st.plotly_chart(charts.time_chart(times), width="stretch")
