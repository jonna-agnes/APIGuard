"""The AI explanation box under a result: explain, follow-up questions."""
from __future__ import annotations

import streamlit as st

from apiguard import ai_helper
from apiguard.config import AI_DEFAULT_MODEL
from apiguard.diagnostics import Diagnosis
from apiguard.models import RequestResult


def _secret(name: str) -> str:
    try:
        return str(st.secrets.get(name, "") or "").strip()
    except Exception:  # noqa: BLE001 - no secrets.toml at all is fine: AI is just off
        return ""


def _run(result: RequestResult, d: Diagnosis, chat_key: str, err_key: str) -> None:
    chat = st.session_state.setdefault(chat_key, [])
    messages = ai_helper.build_messages(result, d, chat)
    try:
        with st.spinner("Asking the AI..."):
            answer = ai_helper.ask(messages, _secret("OPENROUTER_API_KEY"),
                                   _secret("OPENROUTER_MODEL") or AI_DEFAULT_MODEL)
    except ai_helper.AIError as exc:
        st.session_state[err_key] = str(exc)
        if chat and chat[-1]["role"] == "user":
            chat.pop()  # let the user ask again
        return
    st.session_state.pop(err_key, None)
    chat.append({"role": "assistant", "content": answer})


def show_ai_panel(result: RequestResult, d: Diagnosis, key: str, auto: bool) -> None:
    """auto=True: explain straight away when no rule matched (only on the page where you just sent it)."""
    chat_key, err_key, tried_key = f"ai_chat_{result.id}", f"ai_err_{result.id}", f"ai_tried_{result.id}"
    s = st.session_state
    has_key = bool(_secret("OPENROUTER_API_KEY"))

    with st.container(border=True):
        st.markdown("**🤖 AI explanation**")
        if not has_key:
            st.caption("To turn on AI explanations, add OPENROUTER_API_KEY to .streamlit/secrets.toml.")
            return

        chat = s.get(chat_key, [])
        if not chat:
            if auto and not d.matched_rule and not result.success and not s.get(tried_key):
                s[tried_key] = True  # only once, so a page refresh doesn't spend again
                st.caption("No rule matched this error, so the AI is explaining it.")
                _run(result, d, chat_key, err_key)
                chat = s.get(chat_key, [])
            elif st.button("Explain with AI", key=f"{key}_ai_explain"):
                _run(result, d, chat_key, err_key)
                chat = s.get(chat_key, [])

        for msg in chat:
            if msg["role"] == "user":
                st.markdown(f"**You:** {msg['content']}")
            else:
                st.markdown(msg["content"])
        if s.get(err_key):
            st.error(s[err_key])

        if chat:
            st.caption("Written by AI, so it can be wrong. The rule-based check above is always run first.")
            with st.form(f"{key}_ai_form", clear_on_submit=True, border=False):
                question = st.text_input("Ask a follow-up question", placeholder="e.g. What does this header mean?")
                if st.form_submit_button("Ask") and question.strip():
                    s[chat_key].append({"role": "user", "content": question.strip()})
                    _run(result, d, chat_key, err_key)
                    st.rerun()
