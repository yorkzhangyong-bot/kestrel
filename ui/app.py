"""Kestrel's screen: the entry point (feature 016). It sets the page config, injects the reference's CSS, runs the
bootstrap every page shares, draws the sidebar and hands over to the navigation; the four pages live under
`ui/views/` and everything they share in `ui/screen.py`. The screen only renders and calls the API; it never
imports kestrel. No pending action runs here: each page runs the runners its own controls claimed.
"""
from __future__ import annotations

import streamlit as st

import screen

page_icon = str(screen.LOGO) if screen.LOGO.exists() else ":material/radar:"
st.set_page_config(page_title="Kestrel", page_icon=page_icon, layout="wide")
screen.inject_css()
screen.run_gate()   # feature 017: the login/no-access/configuration-error pages, or through to the app below
bootstrapped = screen.bootstrap()
if bootstrapped is None:
    st.stop()   # the configuration error is already shown; nothing else renders
config, targets, families = bootstrapped
screen.render_sidebar(config, targets)
st.navigation([
    st.Page("views/attack.py", title="Attack", icon=":material/bolt:", default=True),
    st.Page("views/results.py", title="Results", icon=":material/insights:"),
    st.Page("views/experiments.py", title="Experiments", icon=":material/science:"),
    st.Page("views/targets.py", title="Targets", icon=":material/my_location:"),
]).run()
