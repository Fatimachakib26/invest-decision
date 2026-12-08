"""Navigation latérale : sections, compte, mode des données, déconnexion."""
from __future__ import annotations

import html as h

import streamlit as st

from components.theme import LOGO_SVG, html
from config import APP_NAME, INSTITUTION, VERSION


def logout() -> None:
    for k in ("authenticated", "user", "user_name", "inv", "demo", "_saved_draft", "home_mode"):
        st.session_state.pop(k, None)


def render_sidebar(sections: dict) -> None:
    """Les liens utilisent st.page_link : navigation interne, l'état de session est conservé."""
    with st.sidebar:
        html(f"""<div class="qi-brand">{LOGO_SVG}<div><div class="qi-brand-name">{APP_NAME}</div>
             <div class="qi-brand-tag">Aide à la décision d'investissement</div></div></div>""")
        name = st.session_state.get("user_name", "") or "Invité"
        demo = st.session_state.get("demo")
        account = "Compte" if st.session_state.get("user") else "Sans compte"
        html(f'<div class="qi-user"><div class="qi-avatar">{h.escape(name[:1].upper())}</div><div>'
             f'<div class="qi-user-n">{h.escape(name.split(" (")[0])}</div>'
             f'<div class="qi-user-m">{account} · '
             f'{"<span class=qi-mode-demo>Données fictives</span>" if demo else "<span class=qi-mode-live>Cours réels</span>"}'
             '</div></div></div>')
        for title, pages in sections.items():
            html(f'<div class="qi-nav-label">{h.escape(title)}</div>')
            for pg in pages:
                st.page_link(pg, label=pg.title, icon=pg.icon)
        st.button("Se déconnecter", on_click=logout, icon=":material/logout:", width="stretch",
                  type="tertiary")
        html(f'<div class="qi-side-foot">{INSTITUTION} · v{VERSION}<br>Outil pédagogique — aucun ordre réel.</div>')
