"""The Attack page (feature 016): the setup card and the run view. `ui/app.py` is the entry point."""
import streamlit as st

import screen

screen.render_attack_page(st.session_state["config"], screen.load_families())
