"""
Thème visuel : injection du CSS global et template Plotly « quantinvest ».

Tous les graphiques de l'application héritent de ce template afin de garantir
une cohérence visuelle (fond transparent, grille discrète, palette mauve et gris).
"""
from __future__ import annotations

import re

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from config import COLORS, SERIES_COLORS, STYLE_PATH

TEMPLATE_NAME = "quantinvest"

# Logo vectoriel réutilisé dans la barre du haut ; assets/logo.png en est la version matricielle.
LOGO_SVG = """
<svg class="qi-brand-logo" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <rect x="5" y="5" width="54" height="54" rx="15" fill="#19161F" stroke="#B57CFF" stroke-width="4"/>
  <circle cx="32" cy="32" r="9" fill="#ECD9FF"/>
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
        tickfont=dict(family="JetBrains Mono, monospace", color=COLORS["muted"], size=11),
        title=dict(font=dict(color=COLORS["muted"], size=12)),
        showspikes=True,
        spikecolor=COLORS["muted"],
        spikethickness=1,
        spikedash="dot",
    )
    pio.templates[TEMPLATE_NAME] = go.layout.Template(
        layout=go.Layout(
            font=dict(family="Inter, sans-serif", color=COLORS["text"], size=12),
            separators=", ",  # virgule décimale, espace pour les milliers (format français)
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            colorway=SERIES_COLORS,
            xaxis=axis,
            yaxis=axis,
            margin=dict(l=10, r=10, t=40, b=10),
            hoverlabel=dict(
                bgcolor="#19161F",
                bordercolor="#383344",
                font=dict(family="Inter, sans-serif", color="#fff", size=12),
            ),
            legend=dict(
                bgcolor="rgba(0,0,0,0)",
                font=dict(color=COLORS["muted"]),
                orientation="h",
                yanchor="bottom", y=1.02, xanchor="right", x=1,
            ),
            title=dict(font=dict(family="Sora, Inter, sans-serif", size=14, color=COLORS["text"])),
            colorscale=dict(
                sequential=[[0, "#19161F"], [0.5, "#8552CC"], [1, "#ECD9FF"]],
                diverging=[[0, "#E879C9"], [0.5, "#19161F"], [1, "#B57CFF"]],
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
