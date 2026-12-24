"""Accès sûr à l'état de session : chaque page peut s'exécuter seule
(lien direct, rechargement) sans dépendre de l'ordre d'exécution d'app.py."""
from __future__ import annotations

from datetime import date

import streamlit as st

from config import AppParams


def get_params() -> AppParams:
    st.session_state.setdefault("data_status", {"state": "idle", "fetched_at": None})
    return st.session_state.setdefault("params", AppParams())


def get_market():
    """Données de marché de la session, rechargées si les paramètres changent ou si « Actualiser » est cliqué."""
    params = get_params()
    key = repr((params, st.session_state.get("refresh_nonce", 0), date.today()))
    if st.session_state.get("market_key") != key or "market" not in st.session_state:
        from components.data_service import load_market_data

        st.session_state["market"] = load_market_data(params)
        st.session_state["market_key"] = key
    return st.session_state["market"]
