"""
Thème visuel : injection du CSS global et template Plotly « invest ».

Tous les graphiques de l'application héritent de ce template afin de garantir
une cohérence visuelle (fond transparent, grille discrète, palette émeraude et or).
"""
from __future__ import annotations

import re

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from config import COLORS, SERIES_COLORS, STYLE_PATH

TEMPLATE_NAME = "invest"

# Étoile à huit branches du zellige, dans la barre du haut ; assets/logo.png en est la version matricielle.
LOGO_SVG = """
<svg class="qi-brand-logo" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <polygon points="32,2 40.8,10.8 53.2,10.8 53.2,23.2 62,32 53.2,40.8 53.2,53.2 40.8,53.2 32,62 23.2,53.2 10.8,53.2 10.8,40.8 2,32 10.8,23.2 10.8,10.8 23.2,10.8" fill="#E3C17A"/>
  <polygon points="32,15.2 36.9,20.1 43.9,20.1 43.9,27.1 48.8,32 43.9,36.9 43.9,43.9 36.9,43.9 32,48.8 27.1,43.9 20.1,43.9 20.1,36.9 15.2,32 20.1,27.1 20.1,20.1 27.1,20.1" fill="#0A2A1F"/>
  <circle cx="32" cy="32" r="6" fill="#63D9A4"/>
</svg>
"""


def html(markup: str) -> None:
    """Affiche du HTML brut. Les retours à la ligne indentés sont aplatis :
    sinon le moteur Markdown de Streamlit interprète une ligne indentée de
    4 espaces comme un bloc de code."""
    st.markdown(re.sub(r"\n\s*", " ", markup.strip()), unsafe_allow_html=True)


def inject_css() -> None:
    """Charge assets/style.css dans la page (appelé une fois par exécution)."""
    try:
        css = STYLE_PATH.read_text(encoding="utf-8")
    except OSError as exc:  # l'application reste utilisable sans le thème
        st.warning(f"Feuille de style introuvable ({exc}).")
        return
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def register_plotly_template() -> None:
    """Déclare le template Plotly et en fait le template par défaut."""
    if TEMPLATE_NAME in pio.templates and pio.templates.default == TEMPLATE_NAME:
        return
    axis = dict(
        gridcolor=COLORS["grid"],
        zerolinecolor=COLORS["grid"],
        linecolor=COLORS["grid"],
        tickfont=dict(family="Hanken Grotesk, sans-serif", color=COLORS["muted"], size=11),
        title=dict(font=dict(color=COLORS["muted"], size=12)),
        showspikes=True,
        spikecolor=COLORS["muted"],
        spikethickness=1,
        spikedash="dot",
    )
    pio.templates[TEMPLATE_NAME] = go.layout.Template(
        layout=go.Layout(
            font=dict(family="Hanken Grotesk, sans-serif", color=COLORS["text"], size=12),
            separators=", ",  # virgule décimale, espace pour les milliers (format français)
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            colorway=SERIES_COLORS,
            xaxis=axis,
            yaxis=axis,
            margin=dict(l=10, r=10, t=40, b=10),
            hoverlabel=dict(
                bgcolor="#133D2E",
                bordercolor="#326752",
                font=dict(family="Hanken Grotesk, sans-serif", color="#fff", size=12),
            ),
            legend=dict(
                bgcolor="rgba(0,0,0,0)",
                font=dict(color=COLORS["muted"]),
                orientation="h",
                yanchor="bottom", y=1.02, xanchor="right", x=1,
            ),
            title=dict(font=dict(family="Bricolage Grotesque, sans-serif", size=14, color=COLORS["text"])),
            colorscale=dict(
                sequential=[[0, "#133D2E"], [0.5, "#A8873F"], [1, "#F6E7C1"]],
                diverging=[[0, "#FF9277"], [0.5, "#133D2E"], [1, "#63D9A4"]],
            ),
        )
    )
    pio.templates.default = TEMPLATE_NAME


def force_french_page() -> None:
    """Déclare la page en français et désactive la traduction automatique.

    Streamlit déclare ses pages en anglais : Chrome « traduit » alors des mots
    français qu'il croit anglais (ex. « Fin » → « Ailette »).
    """
    st.html(
        "<script>(function(){var d=window.parent&&window.parent.document?window.parent.document:document;"
        "d.documentElement.lang='fr';d.documentElement.setAttribute('translate','no');"
        "if(!d.querySelector('meta[name=google]')){var m=d.createElement('meta');m.name='google';"
        "m.content='notranslate';d.head.appendChild(m);}})();</script>",
        unsafe_allow_javascript=True,
    )


def apply_theme() -> None:
    inject_css()
    register_plotly_template()
    force_french_page()
