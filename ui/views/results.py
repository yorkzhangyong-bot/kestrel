"""The Results page (feature 016): the headline cards and the Runs, Report and Profile tabs."""
import streamlit as st

import screen

screen.render_results_page(st.session_state["config"])
