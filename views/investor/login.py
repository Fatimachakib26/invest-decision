"""Accueil : une phrase, un bouton, un exemple de résultat."""
from __future__ import annotations

import streamlit as st

from components.account_forms import login_form, signup_form
from components.example import EXAMPLE, FEES, example_done, render_example
from components.investor_ui import disclaimer, money
from components.session import enter_guest
from components.sidebar import render_brand
from components.simple_ui import panel_title, scenarios_bar
from components.theme import html
from core.investor.projection import project


def _mode(m: str | None) -> None:
    st.session_state["home_mode"] = m


@st.cache_data(show_spinner=False)
def _example() -> dict:
    """Exemple fictif, calculé avec le même modèle que les vrais plans."""
    _, mu, sigma = EXAMPLE["modere"]
    r = project(20_000, 500, 10, mu, sigma, fee_buy=FEES[0], fee_annual=FEES[1], horizons=(10,)).resume.loc[10]
    return {"verse": r["Total versé"], "bas": r["Pessimiste (10 %)"], "med": r["Médian"], "haut": r["Optimiste (90 %)"]}


def welcome() -> None:
    left, right = st.columns([1.05, 1], gap="large", vertical_alignment="center")
    with left:
        html("""<div class="m-kick">Aide à la décision d'investissement</div><h1 class="s-h1">Un plan d'investissement clair, en 2 minutes.</h1>
<p class="s-lead">Répondez à 8 questions simples. Vous verrez combien vous pourriez gagner, combien vous pourriez perdre,
et quoi faire ensuite.</p>""")
        c1, c2 = st.columns([3, 2])
        if c1.button("Commencer →", type="primary", width="stretch", key="cta_start"):
            enter_guest()
            st.session_state["landing"] = True
            st.rerun()
        c2.button("J'ai déjà un compte", width="stretch", on_click=_mode, args=("login",), key="cta_login")
        html('<p class="s-facts">Sans inscription · Gratuit · Aucun ordre n\'est passé en bourse</p>')
        with st.container(key="links_home", horizontal=True, vertical_alignment="center"):
            st.button("Voir l'exemple pas à pas", type="tertiary", on_click=_mode, args=("example",))
            st.page_link("views/investor/presentation.py", label="Présentation du projet")
    ex = _example()
    with right.container(border=True):
        html('<div class="s-tag">Exemple fictif</div>')
        panel_title("Ce que Salma pourrait avoir dans 10 ans",
                    f'{money(20_000, "MAD")} au départ, puis {money(500, "MAD")} par mois')
        scenarios_bar(ex["verse"], ex["bas"], ex["med"], ex["haut"], "MAD")


mode = st.session_state.get("home_mode")
render_brand()
with st.container(key="narrow_home" if mode else "wide_home"):
    if mode is None:
        welcome()
    elif mode == "example":
        st.button("← Retour", type="tertiary", on_click=_mode, args=(None,))
        render_example("login")
        if example_done("login") and st.button("À moi : commencer →", type="primary"):
            enter_guest()
            st.session_state["landing"] = True
            st.rerun()
    else:
        st.button("← Retour", type="tertiary", on_click=_mode, args=(None,))
        new = mode == "signup"
        html(f'<h1 class="s-h1 sm">{"Créer un compte" if new else "Bon retour"}</h1>')
        with st.container(border=True):
            if (signup_form if new else login_form)("home"):
                st.session_state["landing"] = True
                st.rerun()
        st.button("J'ai déjà un compte" if new else "Créer un compte", type="tertiary", on_click=_mode,
                  args=("login" if new else "signup",))
    disclaimer()
