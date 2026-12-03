"""Run the private, self-contained candidate board in Streamlit."""
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="The Sixth Man Multiplier", layout="wide", initial_sidebar_state="collapsed")
st.html("""
<style>
  [data-testid="stAppViewContainer"], [data-testid="stApp"] {background:#09111f}
  [data-testid="stHeader"] {display:none}
  [data-testid="stMainBlockContainer"] {max-width:none; padding:0}
  [data-testid="stVerticalBlock"] {gap:0}
  [data-testid="stElementContainer"] iframe {border:0; display:block; width:100%}
  [data-testid="stElementContainer"]:has([data-testid="stHtml"] style:only-child) {height:0; min-height:0}
</style>
""")

frontend = Path(__file__).resolve().parent / "dashboard"
if not (frontend / "index.html").is_file():
    st.error("Run python build_dashboard.py to prepare the local board.")
    st.stop()
candidate_board = components.declare_component("reserve_candidate_board", path=str(frontend))
candidate_board(key="reserve_candidate_board")
