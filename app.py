"""APIGuard - test any API and find out why a request failed.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -m streamlit run app.py
"""
import streamlit as st

from frontend.components import inject_css
from frontend.navigation import get_pages

st.set_page_config(page_title="APIGuard", page_icon="assets/icon.svg", layout="wide")
st.logo("assets/logo.svg", size="large", icon_image="assets/icon.svg")
inject_css()

# Keep what you typed in the API Tester when you switch to another page and back.
for key in ("t_method", "t_url", "t_auth", "t_token", "t_user", "t_pass", "t_key_name", "t_key_value", "t_body"):
    if key in st.session_state:
        st.session_state[key] = st.session_state[key]

st.navigation(get_pages()).run()
