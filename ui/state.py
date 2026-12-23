"""Keeps one request history per browser tab (Streamlit session state)."""
from __future__ import annotations

import streamlit as st

from apiguard.history import HistoryStore


def get_store() -> HistoryStore:
    """Loaded from data/history.json the first time, then kept in memory."""
    if "history_store" not in st.session_state:
        store = HistoryStore()
        store.load()
        st.session_state.history_store = store
    return st.session_state.history_store
