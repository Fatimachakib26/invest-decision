"""Tableau de bord : ce qu'il faut faire, l'état du marché, mon portefeuille — en un coup d'œil."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import (action_item, data_banner, delta_html, disclaimer, load_market, money, news, pct,
                                    page_header, section, show_news, tile, today_fr)
from components.market_charts import bar_ranking, price_chart, sparkline
from components.theme import html
from config import COLORS
from core.investor.accounts import Accounts
from core.investor.market_view import (trim_incomplete, RANGES, class_summary, drawdown, market_reading, performance_table,
                                       portfolio_value, start_of, trend_state)
from core.investor.markets import CLASSES, MARKETS
from core.investor.notify import plan_alerts, smtp_config

MARKET_CHOICES = {"Maroc · MAD": ("MA", "MAD"), "International · USD": ("INT", "USD")}
STEP_LABELS = ["Marché", "Vos réponses", "Votre profil", "Actions", "Stratégies", "Résultats", "Risques",
               "Actualités", "Décision"]

user = st.session_state.get("user")
name = st.session_state.get("user_name", "")
inv = st.session_state.get("inv", {})
accounts = Accounts()
plans = accounts.plans(user) if user else []

page_header(f"Bonjour{', ' + name.split(' (')[0] if name and not name.startswith('Invité') else ''}",
            "Vos actions à faire, le marché et votre portefeuille, en un coup d'œil.", today_fr())

# ------------------------------------------------------------------ choix du marché
default = next((k for k, v in MARKET_CHOICES.items() if v[0] == inv.get("market", "MA")), "Maroc · MAD")
choice = st.segmented_control("Marché", list(MARKET_CHOICES), default=default,
                              key="dash_mkt", label_visibility="collapsed") or default
code, ccy = MARKET_CHOICES[choice]
m = MARKETS[code]
d = load_market(code, ccy)
names = {a.ticker: a.nom for a in m.assets}

# ------------------------------------------------------------------ 1. À faire
section("À faire", "tiré de vos plans, de votre parcours et de vos alertes")
items = []
price_cache = {(code, ccy): d}
for i, p in enumerate(plans):
    key = (p["marche_code"], p["devise"])
    if key not in price_cache:
        price_cache[key] = load_market(*key)
    if price_cache[key] is None:
        continue
    pm = MARKETS[p["marche_code"]]
    for a in plan_alerts(p, price_cache[key]["prix"], {t: pm.asset(t).nom for t in p["poids"] if t in pm.tickers}):
        items.append(("urgent", f"{a['titre']} — plan « {p['strategie']} » du {p['enregistre_le'][:10]}",
                      a["texte"].split("\n")[0]))
step = inv.get("step", 0)
if 0 < step < len(STEP_LABELS) - 1:
    items.append(("conseil", f"Reprendre votre parcours à l'étape {step + 1} : {STEP_LABELS[step]}",
                  "Vos réponses sont conservées."))
if not plans:
    items.append(("conseil", "Construire votre plan d'investissement",
                  "Environ 10 minutes : profil, stratégie testée, scénarios et fiche de décision."))
if user and plans and not accounts.alert_settings(user).get("actif"):
    items.append(("info", "Activer les alertes par e-mail",
                  "Soyez prévenu dans la minute en cas de rééquilibrage, de perte ou de concentration."
                  + ("" if smtp_config() else " (serveur d'envoi à configurer, voir README)")))
if not user:
    items.append(("info", "Créer un compte pour enregistrer vos plans",
                  "En invité, rien n'est sauvegardé : le suivi et les alertes demandent un compte."))
with st.container(border=True):
    if items:
        for lv, t, x in items[:6]:
            action_item(lv, t, x)
    else:
        html('<div class="qi-allgood">✓ Rien d\'urgent. Vos plans sont dans les clous.</div>')
    b1, b2, b3 = st.columns(3)
    b1.page_link("views/investor/journey.py", label="Mon parcours", icon=":material/explore:")
    b2.page_link("views/investor/follow.py", label="Mon suivi et mes alertes", icon=":material/monitoring:")
    b3.page_link("views/investor/markets_page.py", label="Explorer les marchés", icon=":material/candlestick_chart:")

if d is None:
    disclaimer()
    st.stop()

prices = trim_incomplete(d["prix"], d.get("natifs"))
if len(prices) < len(d["prix"]):
    st.caption(f"Dernière séance complète : {prices.index[-1]:%d/%m/%Y} (les cours suivants ne sont pas encore tous publiés).")
perf = performance_table(prices)
data_banner(d)

# ------------------------------------------------------------------ 2. Marché en un coup d'œil
section("Marché", f"cours convertis en {ccy} · clôtures quotidiennes")
watch = [t for t in ["MONE.MA", "SPY", "VEA", "IEF", "GLD", "VNQ", "SHY", "TLT"] if t in prices.columns][:6]
cols = st.columns(3)
for i, t in enumerate(watch):
    with cols[i % 3].container(border=True):
        a = m.asset(t)
        html(f'<div class="qi-q"><div><div class="qi-q-sym">{t}</div><div class="qi-q-name">{a.nom}</div></div>'
             f'<div class="qi-q-r"><div class="qi-q-px">{money(perf.loc[t, "Dernier"], ccy, 2)}</div>'
             f'<div class="qi-q-ch">{delta_html(perf.loc[t, "1M"])} <span class="qi-q-p">1 mois</span></div></div></div>')
        st.plotly_chart(sparkline(prices[t].loc[start_of(prices.index, RANGES["6M"]):]), width="stretch",
                        config={"staticPlot": True}, key=f"spark_{t}")

left, right = st.columns([2.2, 1])
with left:
    with st.container(border=True):
        c1, c2 = st.columns([1.4, 2])
        sel = c1.selectbox("Placement", list(prices.columns), index=list(prices.columns).index("SPY")
                           if "SPY" in prices.columns else 0, format_func=lambda t: f"{t} · {names.get(t, t)}",
                           key="dash_asset", label_visibility="collapsed")
        rng = c2.segmented_control("Période", list(RANGES), default="1A", key="dash_rng",
                                   label_visibility="collapsed") or "1A"
        s = prices[[sel]]
        start = start_of(prices.index, RANGES[rng])
        ch = s[sel].iloc[-1] / s[sel].loc[start] - 1
        html(f'<div class="qi-chart-h"><span class="qi-chart-px">{money(s[sel].iloc[-1], ccy, 2)}</span>'
             f'{delta_html(ch, 2)} <span class="qi-q-p">sur la période · {trend_state(s[sel])}</span></div>')
        st.plotly_chart(price_chart(s, start, names, ccy, indicators=("MM 50", "MM 200"), height=430),
                        width="stretch", key="dash_chart")
with right:
    with st.container(border=True):
        html('<div class="qi-card-k">Lecture du marché</div>')
        for line in market_reading(perf, {a.ticker: a.classe for a in m.assets}, CLASSES, names):
            html(f'<div class="qi-read">{line}</div>')
        cs = class_summary(perf, {a.ticker: a.classe for a in m.assets}, "1A")
        st.plotly_chart(bar_ranking(cs, CLASSES, height=230), width="stretch",
                        config={"displayModeBar": False}, key="dash_classes")
        st.caption("Variation moyenne sur un an par classe de placements. Le passé ne présage pas de l'avenir.")

# ------------------------------------------------------------------ 3. Mon portefeuille
section("Mon portefeuille", "plans enregistrés, valeur depuis l'achat")
if not plans:
    html('<div class="qi-empty"><div class="qi-empty-icon">◎</div><b>Aucun plan enregistré pour l\'instant.</b><br>'
         'Construisez votre plan : la valeur, la répartition et les alertes s\'afficheront ici.</div>')
else:
    p = plans[-1]
    pd_ = price_cache.get((p["marche_code"], p["devise"]))
    if pd_ is not None:
        start_p = pd.Timestamp(p.get("date_prix", p["enregistre_le"][:10]))
        v = portfolio_value(p["poids"], pd_["prix"], start_p, p["initial"])
        with st.container(border=True):
            if len(v) >= 2:
                k1, k2, k3, k4 = st.columns(4)
                with k1:
                    tile("Valeur estimée", money(v.iloc[-1], p["devise"]), v.iloc[-1] / v.iloc[0] - 1, "depuis l'achat")
                with k2:
                    tile("Investi au départ", money(p["initial"], p["devise"]), sub=p["enregistre_le"][:10])
                with k3:
                    tile("Pire baisse", pct(float(drawdown(v).min())), sub="depuis l'achat")
                with k4:
                    tile("Stratégie", p["strategie"], sub=p["profil"])
                fig = go.Figure(go.Scatter(x=v.index, y=v, mode="lines", line=dict(color=COLORS["violet2"], width=2),
                                           fill="tozeroy", fillcolor="rgba(124,131,255,.10)",
                                           hovertemplate="%{y:,.0f} " + p["devise"] + "<extra></extra>"))
                fig.add_hline(y=p["initial"], line=dict(color=COLORS["muted"], dash="dot", width=1))
                lo, hi = float(v.min()), float(v.max())
                fig.update_layout(height=260, margin=dict(l=8, r=8, t=8, b=8), hovermode="x unified",
                                  yaxis=dict(side="right", range=[lo - (hi - lo) * .1 - 1, hi + (hi - lo) * .1 + 1]))
                st.plotly_chart(fig, width="stretch", key="dash_pf")
            else:
                st.info("Plan enregistré récemment : la valeur s'affichera dès les prochaines cotations.")
            if len(plans) > 1:
                st.caption(f"Plan le plus récent sur {len(plans)} — tous vos plans sont dans « Mon suivi ».")

# ------------------------------------------------------------------ 4. Actualités
section("Actualités", "Yahoo Finance")
show_news(news("stock market" if code == "INT" else "Morocco economy", 5))
disclaimer()
