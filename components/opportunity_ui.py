"""Contexte commun aux pages « Aide à la décision » et « Analyse et comparaison »."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components.investor_ui import load_market
from components.theme import html
from core.investor import opportunity as O
from core.investor import providers as P
from core.investor.markets import MARKETS
from core.investor.profile import ORDER, accepted_loss
from core.investor.simple_plan import SHORT_PROFILE

MKT = {"En dirhams": ("MA", "MAD"), "En dollars": ("INT", "USD")}


def context(key: str, note: bool = True) -> dict | None:
    """Marché, profil et synthèse de toutes les opportunités du marché."""
    inv = st.session_state.get("inv", {})
    default = next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "En dirhams")
    c1, c2 = st.columns([1, 2])
    with c1:
        code, ccy = MKT[st.segmented_control("Montants", list(MKT), default=default, key=f"{key}_mkt") or default]
    known = inv.get("profile")
    with c2:
        if known:
            profile = known
            html(f'<p class="s-text prof">Votre profil : <b>{SHORT_PROFILE[profile]}</b></p>')
        else:
            profile = st.selectbox("Votre profil", ORDER, index=1, format_func=SHORT_PROFILE.get, key=f"{key}_prof",
                                   help="Vous ne le connaissez pas ? Faites « Mon plan » : 4 questions.")
    horizon = inv.get("horizon")
    loss = accepted_loss(inv.get("answers"))
    demo = bool(st.session_state.get("demo"))
    if note:
        st.caption(O.market_note(code, ccy, inv.get("residence", "MA")))
    if demo:
        st.warning("Données fictives : les rendements ci-dessous sont inventés.", icon=":material/science:")
    d = load_market(code, ccy)
    if d is None:
        return None
    prices = d["prix"]
    records = P.market_records(MARKETS[code], prices, d.get("sources"), inv.get("residence", "MA"), d.get("fournisseurs"))
    opps = _assess(code, ccy, profile, horizon, loss, demo,
                   st.session_state.get("inv_nonce", 0), records, prices)
    return {"code": code, "ccy": ccy, "profile": profile, "horizon": horizon, "loss": loss, "prices": prices,
            "opps": opps, "known_profile": bool(known), "demo": demo,
            "amount": float(inv.get("initial") or 0) or None}


@st.cache_data(show_spinner=False, ttl=3600, hash_funcs={pd.DataFrame: lambda df: (df.shape, str(df.index[-1]))})
def _assess(code, ccy, profile, horizon, loss, demo, nonce, _records, prices):
    return O.assess_records(_records, prices, profile, horizon, loss, ccy, P.data_quality, demo)


def next_actions(ticker: str, others: list[str], here: str) -> None:
    """Et ensuite : comparer, simuler ou voir la fiche."""
    c1, c2, c3 = st.columns(3)

    def _compare():
        st.session_state["cmp_pick"] = [ticker] + [t for t in others if t != ticker][:2]

    def _deepen():
        st.session_state["ex_pick"] = ticker
        st.session_state["ex_tab_hint"] = True

    def _synth():
        st.session_state["dh_pick"] = ticker

    if here != "compare":
        if c1.button("Comparer avec un autre", width="stretch", type="primary", on_click=_compare, key=f"na_c_{here}"):
            st.switch_page("views/investor/compare.py")
    else:
        if c1.button("Est-il pour moi ?", width="stretch", type="primary", on_click=_synth, key=f"na_s_{here}"):
            st.switch_page("views/investor/decision_help.py")
    if c2.button("Tester un montant", width="stretch", key=f"na_sim_{here}"):
        st.switch_page("views/investor/simulator.py")
    if c3.button("Voir sa fiche", width="stretch", on_click=_deepen, key=f"na_d_{here}"):
        st.switch_page("views/investor/explorer.py")
