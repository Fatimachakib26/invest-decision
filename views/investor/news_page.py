"""Actualités économiques et financières (Yahoo Finance)."""
from __future__ import annotations

import streamlit as st

from components.investor_ui import news, show_news, page_header
from core.investor.markets import MARKETS

page_header("Actualités", "Les dernières nouvelles des marchés, via Yahoo Finance.", "Pour aller plus loin")
st.caption("Actualisées toutes les 30 minutes.")
inv = st.session_state.get("inv", {})
m = MARKETS[inv.get("market", "MA")]
topics = {"Économie mondiale": "economy", "Marchés boursiers": "stock market",
          "Maroc": "Morocco", "Inflation": "inflation",
          "Taux d'intérêt et banques centrales": "Federal Reserve",
          "Or": "gold price"}
c1, c2 = st.columns([2, 1])
topic = c1.selectbox("Thème", list(topics))
ticker = c2.selectbox("Ou un placement", [""] + m.tickers,
                      format_func=lambda t: "—" if not t else f"{t} · {m.asset(t).nom}")
if ticker:
    show_news(news(ticker, 10), f"https://finance.yahoo.com/quote/{ticker}/news/")
else:
    show_news(news(topics[topic], 12))
