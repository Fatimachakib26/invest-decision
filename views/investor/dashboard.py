"""Tableau de bord : ce qu'il faut faire, l'état du marché, mon portefeuille — en un coup d'œil."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import (
    action_item,
    data_banner,
    delta_html,
    disclaimer,
    load_market,
    money,
    page_header,
    pct,
    press,
    section,
    show_news,
    tile,
    today_fr,
)
from components.market_charts import bar_ranking, price_chart, sparkline
from components.theme import html
from config import COLORS
from core.investor.accounts import Accounts
from core.investor.formats import ago, day
from core.investor.market_view import (
    RANGES,
    class_summary,
    drawdown,
    market_reading,
    performance_table,
    portfolio_value,
    start_of,
    trend_state,
    trim_incomplete,
)
from core.investor.markets import CLASSES, MARKETS
from core.investor.notify import smtp_config
from core.investor.review import decisions_to_review, progress_and_alerts, snapshot
from core.investor.simple_plan import SIMPLE_NAMES

MARKET_CHOICES = {"En dirhams": ("MA", "MAD"), "En dollars": ("INT", "USD")}
STEP_LABELS = ["Mon profil", "Mon profil", "Mon profil", "Mes placements", "Mes placements",
               "Mes placements", "Mes placements", "Ma synthèse"]

user = st.session_state.get("user")
name = st.session_state.get("user_name", "")
inv = st.session_state.get("inv", {})
accounts = Accounts()
plans = accounts.plans(user) if user else []

page_header(f"Tout sur un seul écran{', ' + name.split(' (')[0] if name and not name.startswith('Invité') else ''}",
            f"{today_fr()[:1].upper()}{today_fr()[1:]}. Votre rendement, votre risque et la bourse.")

# ------------------------------------------------------------------ choix du marché
default = next((k for k, v in MARKET_CHOICES.items() if v[0] == inv.get("market", "MA")), "En dirhams")
choice = st.segmented_control("Marché", list(MARKET_CHOICES), default=default,
                              key="dash_mkt", label_visibility="collapsed") or default
code, ccy = MARKET_CHOICES[choice]
m = MARKETS[code]
d = load_market(code, ccy)
names = {a.ticker: SIMPLE_NAMES.get(a.ticker, a.nom) for a in m.assets}

price_cache = {(code, ccy): d}
for p in plans:
    key = (p["marche_code"], p["devise"])
    if key not in price_cache:
        price_cache[key] = load_market(*key)

# ------------------------------------------------------------------ 0. Mon plan en chiffres
if plans and price_cache.get((plans[-1]["marche_code"], plans[-1]["devise"])) is not None:
    lp = plans[-1]
    lprices = price_cache[(lp["marche_code"], lp["devise"])]["prix"]
    snap = snapshot(lp, lprices)
    c = lp["devise"]
    section("Mon plan en chiffres", f"plan du {day(lp['enregistre_le'])} · simulation d'achat, pas de transactions réelles")
    r1 = st.columns(5)
    with r1[0]:
        tile("Capital investi", money(snap["capital_investi"], c), sub="sans l'argent non placé")
    with r1[1]:
        tile("Valeur actuelle", money(snap["valeur"], c) if snap["valeur"] is not None else "—",
             sub="prix manquant : " + ", ".join(snap["prix_manquants"]) if snap["prix_manquants"] else "")
    with r1[2]:
        tile("Gain ou perte", money(snap["gain_net"], c) if snap["gain_net"] is not None else "—",
             sub=f"rendement {pct(snap['gain_net'] / lp['initial'], 1, True)}" if snap["gain_net"] is not None and lp["initial"] else "")
    with r1[3]:
        tile("Argent non placé", money(snap["liquidites"], c))
    with r1[4]:
        tile("Risque", snap["risque"])
    r2 = st.columns(4)
    with r2[0]:
        tile("Objectif", pct(snap["progression"], 0) + " atteint" if snap["progression"] is not None else "non défini",
             sub=money(snap["objectif"], c) if snap["objectif"] else "")
    with r2[1]:
        tile("Écart avec le plan", pct(snap["ecart_max"], 1) if snap["ecart_max"] is not None else "—",
             sub="sur un placement")
    with r2[2]:
        nd, amt = snap["prochain_versement"]
        tile("Prochain versement", money(amt, c), sub=f"le {nd:%d/%m/%Y}")
    with r2[3]:
        tile("Derniers cours", f"{snap['derniere_donnee']:%d/%m/%Y}",
             sub=("données fictives" if st.session_state.get("demo") else
                  ago(snap["age_donnees"])))
    comp = lp.get("compatibilite")
    if comp:
        st.caption(" · ".join([f"Ce plan est-il adapté ? **{comp['libelle']}**",
                               *(x["detail"].rstrip(".") for x in comp["controles"] if x["essentielle"] and x["etat"] != "ok")]))
    pa = progress_and_alerts(lp, snap)
    g1, g2 = st.columns(2)
    with g1:
        if snap["objectif"] and snap["progression"] is not None:
            st.progress(min(1.0, max(0.0, snap["progression"])),
                        text=f"Objectif : {pct(snap['progression'], 0)} de {money(snap['objectif'], c)}")
        else:
            st.caption("Pas d'objectif chiffré : ajoutez-le dans « Mon plan, avec tous les réglages ».")
    with g2:
        st.progress(pa["temps_ecoule"], text=f"Temps écoulé : {pa['mois']} mois sur {int(lp.get('horizon', 0)) * 12} "
                                             f"· versé prévu {money(pa['verse_prevu'], c)}")
    if pa["alertes"]:
        for lvl, txt in pa["alertes"]:
            action_item(lvl, "Alerte", txt)
    else:
        st.caption("Aucune alerte : répartition, baisse et données dans les seuils.")

# ------------------------------------------------------------------ 0 bis. Portefeuille réel (transactions)
real_tx = accounts.transactions(user) if user else st.session_state.get("guest_tx", [])
real_tx = [t for t in real_tx if t.get("devise_portefeuille", ccy) == ccy]
if real_tx:
    from core.investor import transactions as T
    lg = T.build(real_tx, ccy)
    vr = T.valuation(lg, d["prix"].iloc[-1] if d is not None else pd.Series(dtype=float))
    section("Mes achats", f"d'après vos {len(real_tx)} opérations notées, en {ccy}")
    r = st.columns(4)
    with r[0]:
        tile("Valeur actuelle", money(vr["valeur"], ccy) if vr["valeur"] is not None else "incomplète",
             sub=("cours manquant : " + ", ".join(vr["manquants"])) if vr["manquants"] else "")
    with r[1]:
        tile("Placé aujourd'hui", money(float(lg.positions["cout_total"].sum()) if not lg.positions.empty else 0.0, ccy))
    with r[2]:
        tile("Gain ou perte", money(vr["valeur"] - lg.apports, ccy) if vr["valeur"] is not None else "—")
    with r[3]:
        tile("Argent non placé", money(lg.liquidites, ccy))
    st.page_link("views/investor/portfolio.py", label="Voir mes achats", icon=":material/account_balance_wallet:")

# ------------------------------------------------------------------ 1. Décisions à examiner
reviews = []
for p in plans:
    pdat = price_cache.get((p["marche_code"], p["devise"]))
    if pdat is None:
        continue
    pm = MARKETS[p["marche_code"]]
    for r in decisions_to_review(p, pdat["prix"], {t: SIMPLE_NAMES.get(t, pm.asset(t).nom) for t in p["poids"] if t in pm.tickers}):
        reviews.append((p, r))
ICON = {"élevée": ":red[●]", "moyenne": ":orange[●]", "faible": ":gray[●]"}
if plans:
    section("À surveiller", "ne rien faire est toujours une option")
if reviews:
    for p, r in sorted(reviews, key=lambda x: ["élevée", "moyenne", "faible"].index(x[1]["importance"]))[:6]:
        with st.expander(f"{ICON[r['importance']]} {r['titre']} — plan du {day(p['enregistre_le'])}"):
            st.markdown(f"**Faits observés** : {r['faits']}\n\n**Importance** : {r['importance']}\n\n"
                        "**À vérifier**\n" + "\n".join(f"- {x}" for x in r["conditions"]) + "\n\n"
                        "**Options**\n" + "\n".join(f"- {x}" for x in r["options"]) + "\n\n"
                        f"**Conséquences possibles** : {r['consequences']}")
elif plans:
    html('<div class="qi-allgood">✓ Rien à surveiller pour l\'instant.</div>')

# ------------------------------------------------------------------ 2. À faire
section("À faire")
items = []
step = inv.get("step", 0)
if 0 < step < len(STEP_LABELS) - 1:
    items.append(("conseil", f"Reprendre votre parcours à l'étape {step + 1} : {STEP_LABELS[step]}",
                  "Vos réponses sont conservées."))
if not plans:
    items.append(("conseil", "Faire votre plan",
                  "4 questions : votre rendement possible, votre risque et où investir."))
if user and plans and not accounts.alert_settings(user).get("actif"):
    items.append(("info", "Activer les alertes par e-mail",
                  "Soyez prévenu si votre plan baisse trop ou s'éloigne de la répartition prévue."
                  + ("" if smtp_config() else " (l'envoi n'est pas encore activé sur ce site)")))
if not user:
    items.append(("info", "Créer un compte pour enregistrer vos plans",
                  "En invité, rien n'est sauvegardé : le suivi et les alertes demandent un compte."))
with st.container(border=True):
    if items:
        for lv, t, x in items[:6]:
            action_item(lv, t, x)
    else:
        html('<div class="qi-allgood">✓ Rien d\'urgent.</div>')
    b1, b2, b3 = st.columns(3)
    b1.page_link("views/investor/plan.py", label="Mon plan", icon=":material/explore:")
    b2.page_link("views/investor/decision_help.py", label="Un placement pour moi ?", icon=":material/fact_check:")
    b3.page_link("views/investor/markets_page.py", label="La bourse aujourd'hui", icon=":material/candlestick_chart:")

if d is None:
    disclaimer()
    st.stop()

prices = trim_incomplete(d["prix"], d.get("natifs"))
if len(prices) < len(d["prix"]):
    st.caption(f"Dernière séance complète : {prices.index[-1]:%d/%m/%Y} (les cours suivants ne sont pas encore tous publiés).")
perf = performance_table(prices)
data_banner(d)

# ------------------------------------------------------------------ 2. Marché en un coup d'œil
section("La bourse", f"en {ccy}, sur 1 mois")
watch = [t for t in ["MONE.MA", "SPY", "VEA", "IEF", "GLD", "VNQ", "SHY", "TLT"] if t in prices.columns][:6]
cols = st.columns(3)
for i, t in enumerate(watch):
    with cols[i % 3].container(border=True):
        html(f'<div class="qi-q"><div><div class="qi-q-sym">{names[t]}</div><div class="qi-q-name">{t}</div></div>'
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
        html('<div class="qi-card-k">En clair</div>')
        for line in market_reading(perf, {a.ticker: a.classe for a in m.assets}, CLASSES, names):
            html(f'<div class="qi-read">{line}</div>')
        cs = class_summary(perf, {a.ticker: a.classe for a in m.assets}, "1A")
        st.plotly_chart(bar_ranking(cs, CLASSES, height=230), width="stretch",
                        config={"displayModeBar": False}, key="dash_classes")
        st.caption("Rendement moyen sur un an, par famille de placements.")

# ------------------------------------------------------------------ 3. Mon portefeuille
section("Mon plan dans le temps", "sa valeur depuis l'achat")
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
                    tile("Capital investi", money(p["initial"], p["devise"]), sub="plan du " + day(p["enregistre_le"]))
                with k3:
                    tile("Pire baisse", pct(float(drawdown(v).min())), sub="depuis l'achat")
                with k4:
                    tile("Profil", p["profil"], sub=p["strategie"])
                fig = go.Figure(go.Scatter(x=v.index, y=v, mode="lines", line=dict(color=COLORS["violet2"], width=2),
                                           fill="tozeroy", fillcolor="rgba(227,193,122,.10)",
                                           hovertemplate="%{y:,.0f} " + p["devise"] + "<extra></extra>"))
                fig.add_hline(y=p["initial"], line=dict(color=COLORS["muted"], dash="dot", width=1))
                lo, hi = float(v.min()), float(v.max())
                fig.update_layout(height=260, margin=dict(l=8, r=8, t=8, b=8), hovermode="x unified",
                                  yaxis=dict(side="right", range=[lo - (hi - lo) * .1 - 1, hi + (hi - lo) * .1 + 1]))
                st.plotly_chart(fig, width="stretch", key="dash_pf")
            else:
                st.info("Plan enregistré récemment : sa valeur s'affichera dès le prochain jour de bourse.")
            if len(plans) > 1:
                st.caption(f"Plan le plus récent sur {len(plans)} — tous vos plans sont dans « Mes plans ».")

# ------------------------------------------------------------------ 4. Actualités
section("Actualités")
show_news(press("Économie dans le monde" if code == "INT" else "Économie au Maroc", 5))
disclaimer()
