"""Streamlit entry point for FinPilot."""

import streamlit as st

from database import initialize_database


initialize_database()

st.set_page_config(page_title="FinPilot")
st.title("FinPilot")
st.write("Your personal finance workspace.")
