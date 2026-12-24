"""Page « Un exemple pas à pas »."""
import streamlit as st

from components.example import example_done, render_example
from components.investor_ui import disclaimer, page_header

page_header("Un exemple pas à pas", "Suivez Salma, de ses réponses à sa décision.")
render_example("page")
if example_done("page"):
    if st.button("Faire mon plan →", type="primary"):
        st.switch_page("views/investor/plan.py")
disclaimer()
