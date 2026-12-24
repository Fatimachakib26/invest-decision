"""Navigation : une barre en haut sur ordinateur, une barre en bas de l'écran sur téléphone."""
from __future__ import annotations

from contextlib import nullcontext

import streamlit as st

from components.theme import LOGO_SVG, html
from config import APP_NAME

# Streamlit Cloud pose ses badges en bas à droite de l'écran : sur téléphone, la barre passe au-dessus.
CLOUD_CSS = """<style>@media (max-width: 991px) {
  .st-key-tabbar { padding-bottom: calc(54px + env(safe-area-inset-bottom)) !important; }
  [data-testid="stMain"] .block-container { padding-bottom: 9.5rem !important; }
}</style>"""
SHORT = {"Mon plan": "Plan", "Mon compte": "Compte", "Plus d'outils": "Plus"}


def _brand() -> None:
    html(f'<div class="qi-brand">{LOGO_SVG}<div class="qi-brand-name">{APP_NAME}</div></div>')


def render_brand(action: str = "", on_click=None) -> None:
    """Barre du haut de l'accueil public : le nom, et au plus une action."""
    with st.container(key="topnav", horizontal=True, vertical_alignment="center"):
        _brand()
        if action:
            st.button(action, type="tertiary", on_click=on_click, key="nav_action")


def _plain(name: str) -> str:
    """Prénom saisi par l'utilisateur : les signes Markdown sont affichés tels quels dans un libellé."""
    return "".join(f"\\{c}" if c in "\\`*_{}[]()#+-.!|<>~:$" else c for c in name)


def render_nav(main: list, account, tools, current) -> None:
    """st.page_link : navigation interne, l'état de session est conservé. Une page avancée allume « Plus »."""
    pages = [*main, tools]
    active = next((pg for pg in [*main, account] if pg.url_path == current.url_path), tools)
    with st.container(key="topnav", horizontal=True, vertical_alignment="center"):
        _brand()
        with st.container(key="topnav_links", horizontal=True, vertical_alignment="center"):
            for pg in pages:
                with st.container(key="topnav_on") if pg is active else nullcontext():
                    st.page_link(pg, label="Plus" if pg is tools else pg.title)
        if st.session_state.get("demo"):
            html('<span class="qi-nav-demo">Données fictives</span>')
        with st.container(key="nav_me"):
            name = _plain(st.session_state.get("user_name", "")) if st.session_state.get("user") else ""
            st.page_link(account, label=name or "Se connecter")
    if ".streamlit.app" in (st.context.url or ""):
        html(CLOUD_CSS)
    with st.container(key="tabbar", horizontal=True):
        for pg in [*main, account, tools]:
            with st.container(key="tabbar_on") if pg is active else nullcontext():
                st.page_link(pg, label=SHORT.get(pg.title, pg.title), icon=pg.icon)
