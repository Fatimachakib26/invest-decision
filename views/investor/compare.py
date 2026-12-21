"""Analyse et comparaison : plusieurs placements dans un seul tableau."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import disclaimer, page_header, pct
from components.opportunity_ui import context
from core.investor import opportunity as O

page_header("Comparateur", "Comparez plusieurs placements côte à côte : score, risque, compatibilité, "
            "performances passées.", "Analyse et comparaison")
ctx = context("cmp")
if ctx is None:
    st.stop()
opps = {o.id: o for o in ctx["opps"]}
ranked = sorted(opps, key=lambda i: (getattr(opps[i], "acces", "") == "hypothese", -(opps[i].score or 0)))
pick = st.multiselect("Placements à comparer (2 à 6)", ranked, default=ranked[:3], max_selections=6,
                      format_func=lambda i: f"{i} · {opps[i].nom}", key="cmp_pick")
if len(pick) < 2:
    st.info("Choisissez au moins deux placements.")
    st.stop()

rows = {}
for i in pick:
    o = opps[i]
    m = o.mesures
    f = lambda k: "—" if m.get(k) is None or pd.isna(m.get(k)) else pct(m[k])
    rows[i] = {"Nom": o.nom, "Score global /100": "—" if o.score is None else o.score, "Niveau de risque": o.niveau_risque,
               "Compatibilité avec le profil": f"{o.compatibilite} %", "Évaluation": o.evaluation,
               "Rendement annualisé": f("Rendement"), "Volatilité": f("Risque"), "Pire baisse": f("Baisse maximale"),
               "Mois positifs": f("Régularité"), "Performance 1 an": f("Perf. 1 an"),
               **{f"Sous-note · {k}": ("non noté" if o.sous_notes[k] is None else o.sous_notes[k]) for k in O.SCALES},
               "Historique": f"{m.get('annees', 0):.1f} ans"}
table = pd.DataFrame(rows)
st.dataframe(table, width="stretch", height=min(40 + 35 * len(table), 720))

best = max(pick, key=lambda i: (opps[i].compatibilite, opps[i].score or 0))
st.caption(f"Le plus compatible avec votre profil dans cette sélection : **{best}** "
           f"({opps[best].compatibilite} %, score {opps[best].score}/100). Ce n'est pas une recommandation d'achat.")

c1, c2 = st.columns(2)
with c1:
    fig = go.Figure()
    fig.add_bar(x=pick, y=[opps[i].score or 0 for i in pick], name="Score /100")
    fig.add_bar(x=pick, y=[opps[i].compatibilite for i in pick], name="Compatibilité %")
    fig.update_layout(barmode="group", height=320, title="Score et compatibilité", yaxis_range=[0, 100],
                      legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(fig, width="stretch")
with c2:
    px = ctx["prices"][pick].dropna(how="all").iloc[-3 * 252:]
    base = px.apply(lambda s: s / s.dropna().iloc[0] * 100)
    fig2 = go.Figure([go.Scatter(x=base.index, y=base[c], name=c) for c in pick])
    fig2.update_layout(height=320, title="Évolution sur 3 ans (base 100)", legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(fig2, width="stretch")
st.caption("Performances passées sur cours de clôture convertis dans la devise choisie. Le passé ne garantit pas l'avenir.")
disclaimer()
