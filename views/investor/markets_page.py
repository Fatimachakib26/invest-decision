"""La bourse aujourd'hui : ce qui monte, ce qui baisse, un placement en détail ; les outils d'expert sont repliés."""
from __future__ import annotations

import html as h

import numpy as np
import pandas as pd
import streamlit as st

from components.investor_ui import disclaimer, load_market, money, page_header, pct
from components.market_charts import correlation_heatmap, price_chart
from components.simple_ui import (
    ago,
    figures,
    money_line,
    panel_title,
    ranking,
    reading,
    stake,
    text,
    word,
)
from components.theme import html
from core.investor.market_view import (
    RANGES,
    correlation,
    drawdown,
    performance_table,
    start_of,
    trend_state,
    trim_incomplete,
)
from core.investor.markets import CLASSES, MARKETS, PLACES, availability
from core.investor.simple_plan import SIMPLE_NAMES, SIMPLE_TEXT

MARKET_CHOICES = {"En dirhams": ("MA", "MAD"), "En dollars": ("INT", "USD"), "En euros": ("INT", "EUR")}
PERIODS = {"1 semaine": "1S", "1 mois": "1M", "1 an": "1A", "5 ans": "5A"}
LENGTHS = {"6 mois": "6M", "1 an": "1A", "3 ans": "3A", "5 ans": "5A", "Depuis 2015": "Max"}

page_header("La bourse aujourd'hui", "Le rendement de chaque placement, sur la durée de votre choix.")
c1, c2 = st.columns(2)
choice = c1.segmented_control("Montants", list(MARKET_CHOICES), default="En dirhams", key="mk_mkt") or "En dirhams"
code, ccy = MARKET_CHOICES[choice]
m = MARKETS[code]
d = load_market(code, ccy)
if d is None:
    disclaimer()
    st.stop()
prices = trim_incomplete(d["prix"], d.get("natifs"))
names = {a.ticker: SIMPLE_NAMES.get(a.ticker, a.nom) for a in m.assets}
perf = performance_table(prices)

# ------------------------------------------------------------------ Ce qui monte, ce qui baisse
period = c2.segmented_control("Durée", list(PERIODS), default="1 an", key="mk_period") or "1 an"
funds = [t for t in m.etfs() if t in prices.columns]
moves = perf.loc[funds, PERIODS[period]].dropna().sort_values(ascending=False)
if len(moves):
    top, low = moves.index[0], moves.index[-1]
    last = (f"{names[low]} est la seule famille en baisse" if (moves < 0).sum() == 1 else f"{names[low]} a le rendement le plus faible")
    text(f"Sur {period}, <b>{h.escape(names[top])}</b> a le meilleur rendement ({pct(moves[top], 1, True)}). "
         f"{h.escape(last)} ({pct(moves[low], 1, True)}).")
    html(ranking({names[t]: x for t, x in moves.items()}, lambda x: pct(x, 1)))
st.caption(f"Cours du {prices.index[-1]:%d/%m/%Y} à la fermeture"
           + (", change compris." if ccy != "USD" else "."))

# ------------------------------------------------------------------ Un placement en détail
panel_title("Un placement en détail")
p1, p2 = st.columns([1.3, 1.7])
t = p1.selectbox("Placement", list(prices.columns), index=list(prices.columns).index("SPY") if "SPY" in prices.columns else 0,
                 format_func=lambda x: names.get(x, x), key="mk_one")
length = p2.segmented_control("Depuis", list(LENGTHS), default="5 ans", key="mk_len") or "5 ans"
view = prices[t].loc[start_of(prices.index, RANGES[LENGTHS[length]]):]
amount, roi = stake(ccy), float(view.iloc[-1] / view.iloc[0] - 1)
a = m.asset(t)
text(h.escape(SIMPLE_TEXT.get(t, a.description)))
figures([("Rendement (ROI)", pct(roi, 1, True), ago(view).replace("il y a", "en")),
         ("Gain", money(amount * roi, ccy), f"pour {money(amount, ccy)} investis"),
         ("Pire baisse", pct(float(drawdown(view).min()), 0), "pendant cette durée")])
money_line({names[t]: view}, ccy, "mk_curve", height=300)
reading(f"la ligne montre ce que valent {money(amount, ccy)} investis {ago(view)}. Au-dessus des pointillés, vous gagnez ; "
        "au-dessous, vous perdez.")

# ------------------------------------------------------------------ Outils d'expert
with st.expander("Pour les experts : cours, moyennes, tableau et corrélations", icon=":material/calculate:"):
    g, tb, co = st.tabs(["Graphique de cours", "Tableau des rendements", "Corrélations"])
    with g:
        sel = st.multiselect("Placements (un seul pour les moyennes mobiles)", list(prices.columns), default=[t],
                             format_func=lambda x: f"{x} · {names.get(x, x)}", max_selections=6, key=f"mk_sel_{code}_{t}", placeholder="Choisir")
        e1, e2, e3 = st.columns([1.6, 1.2, 1])
        rng = e1.segmented_control("Période", list(RANGES), default="1A", key="mk_rng") or "1A"
        ind = e2.pills("Moyennes mobiles", ["MM 50", "MM 200"], selection_mode="multi", default=["MM 50", "MM 200"],
                       key="mk_ind", disabled=len(sel) != 1)
        show_dd = e3.toggle("Baisse depuis le sommet", value=True, key="mk_dd")
        if not sel:
            st.info("Choisissez au moins un placement.")
        else:
            st.plotly_chart(price_chart(prices[sel], start_of(prices.index, RANGES[rng]), names, ccy, "Base 100", tuple(ind or ()), show_dd),
                            width="stretch", key="mk_chart")
            if len(sel) == 1:
                reading(f"en vert ou rouge, le cours ; les deux autres lignes sont sa moyenne sur 50 et 200 jours. Aujourd'hui : "
                        f"{trend_state(prices[sel[0]]).lower()}. En bas, la baisse depuis le dernier point haut.")
            else:
                reading("chaque placement part de 100. Celui qui finit le plus haut a eu le meilleur rendement sur la période.")
        status, why = availability(a, code, "MA" if code == "MA" else "INT")
        st.caption(f"{a.nom} ({t}) · {CLASSES[a.classe]} · {a.type} · cote en {a.devise}, {PLACES.get(t, '—')} · accès : {status} — {why}")
    with tb:
        tab = perf.copy()
        tab.insert(0, "Placement", [names.get(x, x) for x in tab.index])
        tab = tab.rename(columns={"Dernier": "Cours", "1J": "1 jour", "1S": "1 semaine", "1M": "1 mois", "YTD": "Depuis janvier",
                                  "1A": "1 an", "5A": "5 ans", "Pire baisse 1A": "Pire baisse (1 an)", "Volatilité 1A": "Volatilité (1 an)"})
        moved = ["1 jour", "1 semaine", "1 mois", "Depuis janvier", "1 an", "5 ans"]
        fmt = {c: (lambda v: pct(v, 1, True) if pd.notna(v) else "—") for c in [*moved, "Pire baisse (1 an)"]}
        fmt |= {"Volatilité (1 an)": lambda v: pct(v, 1) if pd.notna(v) else "—", "Cours": lambda v: money(v, ccy, 2)}
        styled = tab.style.format(fmt).map(lambda v: "" if not isinstance(v, (int, float)) or pd.isna(v) or v == 0 else
                                           "color: #63D9A4" if v > 0 else "color: #FF9277", subset=moved)
        st.dataframe(styled, width="stretch", height=35 * (len(tab) + 1) + 3,
                     column_config={"_index": st.column_config.TextColumn("Code", width="small"),
                                    "Placement": st.column_config.TextColumn(width="medium")})
    with co:
        text(f"La {word('Corrélation', 'corrélation')} dit si deux placements bougent ensemble. Pour réduire votre risque, "
             "mélangez ceux qui bougent différemment.")
        corr = correlation(prices)
        st.plotly_chart(correlation_heatmap(corr.rename(index=names, columns=names)), width="stretch", config={"displayModeBar": False}, key="mk_corr")
        pairs = corr.where(np.triu(np.ones(corr.shape, dtype=bool), k=1)).stack()
        if len(pairs):
            hi, lo = pairs.idxmax(), pairs.idxmin()
            reading(f"{names[hi[0]]} et {names[hi[1]]} bougent presque toujours ensemble : avoir les deux protège peu. "
                    f"{names[lo[0]]} et {names[lo[1]]} se compensent le mieux.")
disclaimer()
