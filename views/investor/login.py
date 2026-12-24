"""Accueil public : une promesse, un bouton, un exemple de résultat."""
from __future__ import annotations

import streamlit as st

from components.account_forms import login_form, signup_form
from components.example import EXAMPLE, FEES, example_done, render_example
from components.investor_ui import disclaimer, money
from components.session import enter_guest
from components.sidebar import render_brand
from components.simple_ui import title, yearly
from components.theme import html
from core.investor.projection import project

FIRST, MONTHLY, YEARS = 20_000, 500, 10


def _mode(m: str | None) -> None:
    st.session_state["home_mode"] = m


def start() -> None:
    enter_guest()
    st.session_state["landing"] = True
    st.rerun()


@st.cache_data(show_spinner=False)
def _example() -> str:
    """Exemple fictif, calculé avec le même modèle que les vrais plans."""
    _, mu, sigma = EXAMPLE["modere"]
    pj = project(FIRST, MONTHLY, YEARS, mu, sigma, fee_buy=FEES[0], fee_annual=FEES[1], horizons=(YEARS,))
    r = pj.resume.loc[YEARS]
    return (f'<div class="m-big-l">Dans {YEARS} ans, Salma pourrait avoir</div>'
            f'<div class="m-big-v">{money(r["Médian"], "MAD")}</div>{yearly(pj, YEARS, "MAD")}'
            f'<p class="s-facts">Si ça se passe mal : {money(r["Pessimiste (10 %)"], "MAD")}. Exemple inventé, ce n\'est pas une promesse.</p>')


def welcome() -> None:
    left, right = st.columns([1.1, 1], gap="large", vertical_alignment="center")
    with left:
        title("Voyez ce que votre argent peut devenir.",
              "4 questions simples. Vous verrez votre rendement possible, votre risque, et où investir votre argent. "
              "Chaque mot est expliqué.", small=False)
        html('<div style="height:10px"></div>')
        if st.button("Commencer", type="primary", key="cta_start"):
            start()
        html('<p class="s-facts">Gratuit et sans inscription. L\'application n\'achète rien à votre place.</p>')
    with right.container(key="card_sample"):
        html(_example())
    with st.container(key="links_home", horizontal=True, vertical_alignment="center"):
        st.button("Voir l'exemple pas à pas", type="tertiary", on_click=_mode, args=("example",))
        st.page_link("views/investor/presentation.py", label="Présentation du projet")


mode = st.session_state.get("home_mode")
if mode is None:
    render_brand("J'ai déjà un compte", lambda: _mode("login"))
else:
    render_brand("Retour", lambda: _mode(None))
with st.container(key="narrow_home" if mode else "wide_home"):
    if mode is None:
        welcome()
    elif mode == "example":
        render_example("login")
        if example_done("login") and st.button("À moi : commencer", type="primary"):
            start()
    else:
        new = mode == "signup"
        title("Créer un compte" if new else "Bon retour")
        with st.container(border=True):
            if (signup_form if new else login_form)("home"):
                st.session_state["landing"] = True
                st.rerun()
        st.button("J'ai déjà un compte" if new else "Créer un compte", type="tertiary", on_click=_mode,
                  args=("login" if new else "signup",))
    disclaimer()
