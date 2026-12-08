"""Glossaire des termes financiers."""
from __future__ import annotations

import streamlit as st

from components.investor_ui import page_header
from core.investor.glossary import GLOSSARY

page_header("Glossaire", "Les mots de l'investissement, expliqués simplement.", "Apprendre")
q = st.text_input("Rechercher un terme", placeholder="ex. volatilité")
for term, definition in GLOSSARY:
    if q and q.lower() not in (term + definition).lower():
        continue
    with st.expander(term):
        st.markdown(definition)
