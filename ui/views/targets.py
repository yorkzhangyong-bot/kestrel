"""The Targets page (feature 016): the target form, the connection test and the saved targets."""
import streamlit as st

import screen

screen.render_targets_page(st.session_state["config"], screen.load_targets())
