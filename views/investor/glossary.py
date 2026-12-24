"""Les mots expliqués : une phrase et un exemple en dirhams, rangés du plus utile au plus technique."""
from __future__ import annotations

import html as h
import unicodedata

import streamlit as st

from components.simple_ui import title
from components.theme import html
from core.investor.glossary import WORDS


def plain(s: str) -> str:
    """Sans accents ni majuscules : « benefice » trouve « bénéfice »."""
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


with st.container(key="wide_words"):
    title("Les mots expliqués", "Une phrase et un exemple pour chaque mot de l'investissement.")
    q = plain(st.text_input("Chercher un mot", placeholder="rendement, action, risque…").strip())
    found = [w for w in WORDS if not q or q in plain(" ".join(w[:3]))]
    if q:
        found.sort(key=lambda w: q not in plain(w[0]))                   # le mot lui-même avant ses mentions
    groups = {"Résultats": found} if q else {g: [w for w in found if w[3] == g] for g in dict.fromkeys(w[3] for w in WORDS)}
    if not found:
        st.info("Ce mot n'est pas dans la liste. Essayez un mot plus court.")
    for i, (group, items) in enumerate(groups.items()):
        if items:
            with st.expander(f"{group} ({len(items)})", expanded=bool(q) or i < 2):
                html("".join(f'<div class="w-item"><b>{h.escape(name)}</b><p>{h.escape(text)}</p>'
                             f'<p class="ex">Exemple : {h.escape(example)}</p></div>' for name, text, example, _ in items))
