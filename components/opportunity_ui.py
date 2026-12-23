"""Contexte commun aux pages « Aide à la décision » et « Analyse et comparaison »."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components.investor_ui import load_market
from core.investor import opportunity as O
from core.investor import providers as P
from core.investor.markets import MARKETS
from core.investor.profile import ACCEPTED_LOSS, ORDER, PROFILES

MKT = {"Maroc · MAD": ("MA", "MAD"), "International · USD": ("INT", "USD")}


def context(key: str) -> dict | None:
    """Marché, profil et synthèse de toutes les opportunités du marché."""
    inv = st.session_state.get("inv", {})
    default = next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "Maroc · MAD")
    c1, c2 = st.columns([1, 2])
    with c1:
        code, ccy = MKT[st.segmented_control("Marché", list(MKT), default=default, key=f"{key}_mkt") or default]
    known = inv.get("profile")
    with c2:
        if known:
            profile = known
            st.markdown(f"**Votre profil : {PROFILES[profile].nom}** (issu du questionnaire)")
        else:
            profile = st.selectbox("Profil (faites le questionnaire pour le personnaliser)", ORDER, index=1,
                                   format_func=lambda k: PROFILES[k].nom, key=f"{key}_prof")
    horizon = inv.get("horizon")
    loss = ACCEPTED_LOSS[inv["answers"]["perte"]] if "perte" in inv.get("answers", {}) else None
    demo = bool(st.session_state.get("demo"))
    st.caption("" + O.market_note(code, ccy, inv.get("residence", "MA")))
    if demo:
        st.warning("**Mode démo : cours FICTIFS.** Scores, gains et pertes ci-dessous sont illustratifs ; "
                   "la qualité des données n'est pas notée.", icon=":material/science:")
    d = load_market(code, ccy)
    if d is None:
        return None
    prices = d["prix"]
    records = P.market_records(MARKETS[code], prices, d.get("sources"), inv.get("residence", "MA"))
    opps = _assess(code, ccy, profile, horizon, loss, demo,
                   st.session_state.get("inv_nonce", 0), records, prices)
    return {"code": code, "ccy": ccy, "profile": profile, "horizon": horizon, "loss": loss, "prices": prices,
            "opps": opps, "known_profile": bool(known), "demo": demo,
            "amount": float(inv.get("initial") or 0) or None}


@st.cache_data(show_spinner=False, ttl=3600, hash_funcs={pd.DataFrame: lambda df: (df.shape, str(df.index[-1]))})
def _assess(code, ccy, profile, horizon, loss, demo, nonce, _records, prices):
    return O.assess_records(_records, prices, profile, horizon, loss, ccy, P.data_quality, demo)


def next_actions(ticker: str, others: list[str], here: str) -> None:
    """Action suivante clairement identifiable : comparer, simuler ou approfondir."""
    st.markdown("#### Et maintenant ?")
    c1, c2, c3 = st.columns(3)

    def _compare():
        st.session_state["cmp_pick"] = [ticker] + [t for t in others if t != ticker][:2]

    def _deepen():
        st.session_state["ex_pick"] = ticker
        st.session_state["ex_tab_hint"] = True

    def _synth():
        st.session_state["dh_pick"] = ticker

    if here != "compare":
        if c1.button("Comparer avec d'autres", width="stretch", type="primary", on_click=_compare, key=f"na_c_{here}"):
            st.switch_page("views/investor/compare.py")
    else:
        if c1.button("Voir la synthèse", width="stretch", type="primary", on_click=_synth, key=f"na_s_{here}"):
            st.switch_page("views/investor/decision_help.py")
    if c2.button("Simuler un portefeuille", width="stretch", key=f"na_sim_{here}"):
        st.switch_page("views/investor/simulator.py")
    if c3.button("Approfondir (fiche, cours)", width="stretch", on_click=_deepen, key=f"na_d_{here}"):
        st.switch_page("views/investor/explorer.py")
    st.caption("Comparer : voir les alternatives · Simuler : tester montants et durée · Approfondir : fiche détaillée "
               "et historique. Aucun bouton ne passe d'ordre.")
