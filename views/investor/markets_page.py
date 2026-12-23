"""Marchés : graphique interactif, comparaison, indicateurs, performances et corrélations."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from components.investor_ui import (
    data_banner,
    delta_html,
    disclaimer,
    load_market,
    money,
    page_header,
    pct,
    section,
    takeaway,
)
from components.market_charts import correlation_heatmap, price_chart
from components.theme import html
from core.investor.market_view import (
    RANGES,
    correlation,
    performance_table,
    rolling_volatility,
    start_of,
    trend_state,
    trim_incomplete,
)
from core.investor.markets import CLASSES, MARKETS, PLACES, availability

MARKET_CHOICES = {"Maroc · MAD": ("MA", "MAD"), "International · USD": ("INT", "USD"),
                  "International · EUR": ("INT", "EUR")}

page_header("Marchés", "Comparez les placements proposés, sur la période de votre choix.", "Pour aller plus loin")
choice = st.segmented_control("Marché", list(MARKET_CHOICES), default="Maroc · MAD", key="mk_mkt",
                              label_visibility="collapsed") or "Maroc · MAD"
code, ccy = MARKET_CHOICES[choice]
m = MARKETS[code]
d = load_market(code, ccy)
if d is None:
    disclaimer()
    st.stop()
prices = trim_incomplete(d["prix"], d.get("natifs"))
if len(prices) < len(d["prix"]):
    st.caption(f"Dernière séance complète : {prices.index[-1]:%d/%m/%Y} (les cours suivants ne sont pas encore tous publiés).")
names = {a.ticker: a.nom for a in m.assets}
data_banner(d)
perf = performance_table(prices)

# ------------------------------------------------------------------ Graphique
with st.container(border=True):
    c1, c2 = st.columns([2.2, 1.6])
    sel = c1.multiselect("Placements (un seul pour les moyennes mobiles)", list(prices.columns),
                         default=["SPY"] if "SPY" in prices.columns else list(prices.columns[:1]),
                         format_func=lambda t: f"{t} · {names.get(t, t)}", max_selections=6, key="mk_sel")
    rng = c2.segmented_control("Période", list(RANGES), default="1A", key="mk_rng") or "1A"
    o1, o2, o3 = st.columns([1.2, 1.4, 1])
    mode = o1.segmented_control("Affichage", ["Base 100", "Prix"], default="Base 100", key="mk_mode",
                                disabled=len(sel) == 1) or "Base 100"
    ind = o2.pills("Indicateurs", ["MM 50", "MM 200"], selection_mode="multi", default=["MM 50", "MM 200"],
                   key="mk_ind", disabled=len(sel) != 1)
    show_dd = o3.toggle("Baisse depuis le sommet", value=True, key="mk_dd")
    if not sel:
        st.info("Choisissez au moins un placement.")
    else:
        start = start_of(prices.index, RANGES[rng])
        if len(sel) == 1:
            t = sel[0]
            s = prices[t]
            html(f'<div class="qi-chart-h"><span class="qi-chart-sym">{t}</span><span class="qi-chart-px">'
                 f'{money(s.iloc[-1], ccy, 2)}</span>{delta_html(s.iloc[-1] / s.loc[start] - 1, 2)}'
                 f'<span class="qi-q-p">sur {rng} · {trend_state(s)}</span></div>')
        st.plotly_chart(price_chart(prices[sel], start, names, ccy, mode, tuple(ind or ()), show_dd),
                        width="stretch", key="mk_chart")
        st.caption("Survolez pour lire les valeurs, faites glisser pour zoomer, double-cliquez pour revenir. "
                   "Base 100 : chaque placement part de 100 au début de la période, pour comparer leurs évolutions.")

# ------------------------------------------------------------------ Fiche d'un placement
if len(sel) == 1:
    t = sel[0]
    a = m.asset(t)
    status, why = availability(a, code, "MA" if code == "MA" else "INT")
    r = perf.loc[t]
    section(f"Fiche · {a.nom}")
    with st.container(border=True):
        k = st.columns(5)
        for col, (lab, key) in zip(k, [("1 mois", "1M"), ("Depuis janvier", "YTD"), ("1 an", "1A"), ("5 ans", "5A"),
                                       ("Pire baisse 1 an", "Pire baisse 1A")]):
            col.markdown(f'<div class="qi-tile"><div class="qi-tile-l">{lab}</div>'
                         f'<div class="qi-tile-v">{delta_html(r[key])}</div></div>', unsafe_allow_html=True)
        st.markdown(f"**{a.description}**  \nClasse : {CLASSES[a.classe]} · Type : {a.type} · Devise de cotation : "
                    f"{a.devise} · Place : {PLACES.get(t, '—')}  \nAccès : **{status}** — {why}")
        vol = rolling_volatility(prices[t]).dropna()
        if len(vol):
            takeaway(f"{a.nom} varie en ce moment d'environ {pct(vol.iloc[-1], 0)} par an (volatilité sur 3 mois), "
                     f"contre {pct(float(vol.median()), 0)} en temps normal depuis {prices.index[0]:%Y}. "
                     f"{trend_state(prices[t])} d'après les moyennes 50 et 200 jours — ce n'est pas un signal d'achat.")

# ------------------------------------------------------------------ Tableau des performances
section("Performances", f"en {ccy}, change compris")
tab = perf.copy()
tab.insert(0, "Placement", [names.get(t, t) for t in tab.index])
fmt = {c: (lambda v: f"{v * 100:+.1f} %".replace(".", ",").replace("-", "−") if pd.notna(v) else "—")
       for c in ["1J", "1S", "1M", "YTD", "1A", "5A", "Pire baisse 1A"]}
fmt["Volatilité 1A"] = lambda v: f"{v * 100:.1f} %".replace(".", ",") if pd.notna(v) else "—"
fmt["Dernier"] = lambda v: money(v, ccy, 2)


def color(v):
    if not isinstance(v, (int, float)) or pd.isna(v):
        return ""
    return "color: #B57CFF" if v > 0 else "color: #E879C9" if v < 0 else ""


styled = tab.style.format(fmt).map(color, subset=["1J", "1S", "1M", "YTD", "1A", "5A"])
st.dataframe(styled, width="stretch", height=35 * (len(tab) + 1) + 3,
             column_config={"_index": st.column_config.TextColumn("Code", width="small"),
                            "Placement": st.column_config.TextColumn(width="medium")})

# ------------------------------------------------------------------ Corrélations
section("Diversification", "corrélations des variations quotidiennes sur un an")
c1, c2 = st.columns([1.6, 1])
corr = correlation(prices)
with c1:
    st.plotly_chart(correlation_heatmap(corr), width="stretch", config={"displayModeBar": False},
                    key="mk_corr")
with c2:
    upper = np.triu(np.ones(corr.shape, dtype=bool), k=1)
    pairs = corr.where(upper).stack()
    if len(pairs):
        hi, lo = pairs.idxmax(), pairs.idxmin()

        def c2f(x: float) -> str:
            return f"{x:.2f}".replace(".", ",").replace("-", "−")
        takeaway(f"{hi[0]} et {hi[1]} évoluent le plus ensemble ({c2f(pairs[hi])}) : les détenir tous les deux "
                 f"diversifie peu. {lo[0]} et {lo[1]} sont les plus indépendants ({c2f(pairs[lo])}) : "
                 "ils se compensent mieux.")
    st.caption("1 : évoluent toujours ensemble · 0 : sans lien · −1 : évoluent en sens inverse. "
               "Mélanger des placements peu corrélés réduit les variations du portefeuille.")
disclaimer()
