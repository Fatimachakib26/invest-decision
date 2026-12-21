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
    d = load_market(code, ccy)
    if d is None:
        return None
    prices = d["prix"]
    records = P.market_records(MARKETS[code], prices, d.get("sources"), inv.get("residence", "MA"))
    opps = _assess(code, ccy, profile, horizon, loss, bool(st.session_state.get("demo")),
                   st.session_state.get("inv_nonce", 0), records, prices)
    return {"code": code, "ccy": ccy, "profile": profile, "horizon": horizon, "loss": loss, "prices": prices,
            "opps": opps, "known_profile": bool(known)}


@st.cache_data(show_spinner=False, ttl=3600, hash_funcs={pd.DataFrame: lambda df: (df.shape, str(df.index[-1]))})
def _assess(code, ccy, profile, horizon, loss, demo, nonce, _records, prices):
    return O.assess_records(_records, prices, profile, horizon, loss, ccy, P.data_quality)
