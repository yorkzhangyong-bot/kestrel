"""The Experiments page (feature 016): the setup card and the result card."""
import streamlit as st

import screen

screen.render_experiments_page(st.session_state["config"], screen.load_targets(), screen.load_families())
