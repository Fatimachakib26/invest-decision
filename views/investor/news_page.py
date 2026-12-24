"""Actualités : l'essentiel de la presse économique, en français."""
from __future__ import annotations

import streamlit as st

from components.investor_ui import news, page_header, press, show_news
from components.simple_ui import text
from core.investor.markets import MARKETS
from core.investor.news import FEEDS
from core.investor.simple_plan import SIMPLE_NAMES

page_header("Actualités", "À lire pour comprendre, pas pour acheter ou vendre dans l'urgence.")
m = MARKETS[st.session_state.get("inv", {}).get("market", "MA")]
c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
topic = c1.segmented_control("Thème", list(FEEDS), default=next(iter(FEEDS)), key="news_topic") or next(iter(FEEDS))
ticker = c2.selectbox("Ou une entreprise", [""] + m.stocks(), format_func=lambda t: "Toutes" if not t else SIMPLE_NAMES.get(t, m.asset(t).nom),
                      key="news_ticker")
if ticker:
    text("Ces articles viennent de Yahoo Finance et sont en anglais.")
    show_news(news(ticker, 10), f"https://finance.yahoo.com/quote/{ticker}/news/")
else:
    with st.spinner("Lecture des journaux…"):
        show_news(press(topic), "https://medias24.com/categorie/economie/")
st.caption("Titres et liens fournis par les journaux, actualisés toutes les 30 minutes.")
