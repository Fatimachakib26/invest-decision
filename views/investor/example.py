"""Page « Démonstration guidée »."""
import streamlit as st

from components.example import example_done, render_example
from components.investor_ui import disclaimer, page_header

page_header("Démonstration guidée", "Un investisseur fictif, en six étapes et deux minutes.", "Apprendre")
render_example("page")
if example_done("page"):
    st.success("C'est tout ! À vous maintenant.", icon="🎉")
    if st.button("Trouver ma stratégie d'investissement →", type="primary"):
        st.switch_page("views/investor/journey.py")
disclaimer()
