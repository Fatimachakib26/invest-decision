"""Comparer : rendement, risque et adéquation au profil, puis ce que serait devenue la même somme."""
from __future__ import annotations

import html as h

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import disclaimer, money, page_header, pct, terms_caption
from components.opportunity_ui import context, next_actions
from components.simple_ui import ago, money_line, panel_title, stake, word
from components.theme import html
from config import SERIES_COLORS
from core.investor import opportunity as O
from core.investor.simple_plan import SIMPLE_NAMES

page_header("Comparer", "Le rendement et le risque de vos placements, côte à côte.")
ctx = context("cmp", note=False)
if ctx is None:
    st.stop()
opps = {o.id: o for o in ctx["opps"]}
ranked = sorted(opps, key=lambda i: (getattr(opps[i], "acces", "") == "hypothese", -(opps[i].score or 0)))
if [t for t in st.session_state.get("cmp_pick", []) if t not in opps]:
    st.session_state.pop("cmp_pick", None)
name = lambda i: SIMPLE_NAMES.get(i, opps[i].nom)
pick = st.multiselect("Placements (2 à 4)", ranked, default=ranked[:2], max_selections=4, format_func=name, key="cmp_pick", placeholder="Choisir")
if len(pick) < 2:
    st.info("Choisissez au moins deux placements.")
    st.stop()

fmt = lambda v: money(v, ctx["ccy"])
FIT = {"ok": "good", "attention": "", "alerte": "bad"}
px = ctx["prices"][pick].dropna().iloc[-5 * 252:]
when, amount = ago(px), stake(ctx["ccy"])
for col, i in zip(st.columns(len(pick)), pick):
    fit, _, drop, _ = O.four_answers(opps[i], ctx["loss"], ctx["amount"], fmt)
    m = opps[i].mesures
    roi = px[i].iloc[-1] / px[i].iloc[0] - 1
    worst = f"−{pct(-m['Baisse maximale'], 0)}" if "Baisse maximale" in m else "—"
    with col.container(key=f"asset_row_cmp_{i}", border=True, height="stretch"):
        html(f'<div class="s-vs"><b>{h.escape(name(i))}</b>'
             f'<div class="m-side {"good" if roi >= 0 else "bad"}"><span>{word("Rendement (ROI)")} {when.replace("il y a", "en")}</span><b>{pct(roi, 0, True)}</b></div>'
             f'<div class="m-side {FIT.get(drop["etat"], "")}"><span>{word("Pire baisse")} passée</span><b>{worst}</b></div>'
             f'<div class="m-side {FIT.get(fit["etat"], "")}"><span>Convient à votre profil ?</span><b>{h.escape(fit["reponse"])}</b></div></div>')
panel_title(f"{money(amount, ctx['ccy'])} investis {when}")
html('<div class="m-legend big">' + "".join(
    f'<span><i style="background:{color}"></i>{h.escape(name(c))} : <b>{money(px[c].iloc[-1] / px[c].iloc[0] * amount, ctx["ccy"])}</b></span>'
    for c, color in zip(pick, SERIES_COLORS)) + "</div>")
money_line({name(c): px[c] for c in pick}, ctx["ccy"], "cmp_curve", SERIES_COLORS, 340)
best = max(pick, key=lambda i: (opps[i].compatibilite, opps[i].score or 0))

with st.expander("Pour les experts : toutes les mesures", icon=":material/calculate:"):
    rows = {}
    for i in pick:
        o, m = opps[i], opps[i].mesures
        f = lambda k, m=m: "—" if m.get(k) is None or pd.isna(m.get(k)) else pct(m[k])
        rows[i] = {"Nom": o.nom, "Score global /100": "—" if o.score is None else o.score,
                   "Niveau de risque": o.niveau_risque, "Compatibilité": f"{o.compatibilite} %", "Évaluation": o.evaluation,
                   "Rendement annualisé": f("Rendement"), "Volatilité": f("Risque"), "Pire baisse": f("Baisse maximale"),
                   "Mois positifs": f("Régularité"), "Performance 1 an": f("Perf. 1 an"),
                   **{f"Sous-note · {k}": ("non noté" if o.sous_notes[k] is None else f"{o.sous_notes[k]:.0f}") for k in O.SCALES},
                   "Historique": f"{m.get('annees', 0):.1f} ans"}
    st.dataframe(pd.DataFrame(rows), width="stretch")
    terms_caption("Volatilité", "Pire baisse", "Mois positifs")
    fig = go.Figure()
    fig.add_bar(x=pick, y=[opps[i].score or 0 for i in pick], name="Score /100")
    fig.add_bar(x=pick, y=[opps[i].compatibilite for i in pick], name="Compatibilité %")
    fig.update_layout(barmode="group", height=320, title="Score et compatibilité", yaxis_range=[0, 100],
                      legend=dict(orientation="h", x=0, xanchor="left", y=-0.2, yanchor="top"))
    st.plotly_chart(fig, width="stretch")
    st.caption(O.market_note(ctx["code"], ctx["ccy"], st.session_state.get("inv", {}).get("residence", "MA")))
next_actions(best, pick, "compare")
disclaimer()
