"""Navigation : une barre en haut sur ordinateur, une barre en bas de l'écran sur téléphone."""
from __future__ import annotations

import html as h
from contextlib import nullcontext

import streamlit as st

from components.session import leave
from components.theme import LOGO_SVG, html
from config import APP_NAME


def _brand() -> None:
    html(f'<div class="qi-brand">{LOGO_SVG}<div class="qi-brand-name">{APP_NAME}</div></div>')


def render_brand() -> None:
    """Barre du haut sans menu : accueil public."""
    with st.container(key="topnav", horizontal=True, vertical_alignment="center"):
        _brand()


def render_nav(main: list, tools, current) -> None:
    """st.page_link : navigation interne, l'état de session est conservé. Une page avancée allume « Plus d'outils »."""
    active = next((pg for pg in main if pg.url_path == current.url_path), tools)
    user = st.session_state.get("user")
    with st.container(key="topnav", horizontal=True, vertical_alignment="center"):
        _brand()
        with st.container(key="topnav_links", horizontal=True, vertical_alignment="center"):
            for pg in [*main, tools]:
                with st.container(key="topnav_on") if pg is active else nullcontext():
                    st.page_link(pg, label=pg.title)
        if st.session_state.get("demo"):
            html('<span class="qi-nav-demo">Données fictives</span>')
        if user:
            html(f'<span class="qi-nav-user">{h.escape(st.session_state.get("user_name", ""))}</span>')
            st.button("Se déconnecter", on_click=leave, type="tertiary", key="nav_out")
        else:
            html('<span class="qi-nav-user">Sans compte</span>')
    with st.container(key="tabbar", horizontal=True):
        for pg in [*main, tools]:
            with st.container(key="tabbar_on") if pg is active else nullcontext():
                st.page_link(pg, label=pg.title.replace("Mon ", "").replace("Plus d'outils", "Plus").capitalize(), icon=pg.icon)
