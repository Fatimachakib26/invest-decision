"""Navigation : quatre entrées, à gauche sur ordinateur et en bas de l'écran sur téléphone."""
from __future__ import annotations

import html as h

import streamlit as st

from components.session import leave
from components.theme import LOGO_SVG, html
from config import APP_NAME


def render_nav(main: list, tools) -> None:
    """st.page_link : navigation interne, l'état de session est conservé."""
    with st.sidebar:
        html(f'<div class="qi-brand">{LOGO_SVG}<div class="qi-brand-name">{APP_NAME}</div></div>')
        for pg in main:
            st.page_link(pg, label=pg.title, icon=pg.icon)
        with st.container(key="nav_more"):
            st.page_link(tools, label=tools.title, icon=tools.icon)
        user = st.session_state.get("user")
        if user:
            html(f'<div class="qi-side-foot">{h.escape(st.session_state.get("user_name", ""))}</div>')
            st.button("Se déconnecter", on_click=leave, type="tertiary", key="nav_out")
        else:
            html('<div class="qi-side-foot">Vous naviguez sans compte.</div>')
        if st.session_state.get("demo"):
            html('<div class="qi-side-foot"><b class="qi-mode-demo">Données fictives</b></div>')
    with st.container(key="tabbar", horizontal=True):
        for pg in [*main, tools]:
            st.page_link(pg, label=pg.title.replace("Mon ", "").replace("Plus d'outils", "Plus").capitalize(), icon=pg.icon)
