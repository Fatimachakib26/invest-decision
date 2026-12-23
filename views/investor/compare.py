"""Analyse et comparaison : plusieurs placements, 4 critères essentiels puis indicateurs avancés."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import disclaimer, money, page_header, pct, terms_caption
from components.opportunity_ui import context, next_actions
from core.investor import opportunity as O

page_header("Comparer les placements", "Les 4 questions essentielles pour chaque placement, côte à côte. Les indicateurs "
            "techniques sont dans la section avancée.", "2 · Découvrir les placements")
ctx = context("cmp")
if ctx is None:
    st.stop()
opps = {o.id: o for o in ctx["opps"]}
ranked = sorted(opps, key=lambda i: (getattr(opps[i], "acces", "") == "hypothese", -(opps[i].score or 0)))
if [t for t in st.session_state.get("cmp_pick", []) if t not in opps]:
    st.session_state.pop("cmp_pick", None)
pick = st.multiselect("Placements à comparer (2 à 6)", ranked, default=ranked[:3], max_selections=6,
                      format_func=lambda i: f"{i} · {opps[i].nom}", key="cmp_pick")
if len(pick) < 2:
    st.info("Choisissez au moins deux placements.")
    st.stop()

fmt = lambda v: money(v, ctx["ccy"])  # noqa: E731
ICON = {"ok": "✓", "attention": "△", "alerte": "✕", "info": "", "inconnu": "?"}
essential = {}
for i in pick:
    a = O.four_answers(opps[i], ctx["loss"], ctx["amount"], fmt)
    essential[i] = {
        "1. Correspond à mon profil ?": f"{ICON[a[0]['etat']]} {a[0]['reponse']}",
        "2. Gains possibles (1 an, passé)": a[1]["reponse"] + (
            f" · 8 fois sur 10 entre {pct(opps[i].mesures['1 an défavorable'], 0)} et "
            f"{pct(opps[i].mesures['1 an favorable'], 0)}" if "1 an médian" in opps[i].mesures else ""),
        "3. Pertes possibles": f"{ICON[a[2]['etat']]} {a[2]['reponse']}",
        "4. À vérifier": f"{len(opps[i].a_verifier)} point(s)" + (" · étranger" if opps[i].etranger else ""),
    }
st.markdown("#### L'essentiel")
st.dataframe(pd.DataFrame(essential), width="stretch")
over = [i for i in pick if O.loss_gap(-opps[i].mesures.get("Baisse maximale", float("nan")), ctx["loss"])["depasse"]]
if over:
    st.error(f"Perte possible supérieure à la perte que vous acceptez ({pct(ctx['loss'], 0)}) : "
             f"{', '.join(over)}.", icon=":material/block:")
best = max(pick, key=lambda i: (opps[i].compatibilite, opps[i].score or 0))
st.caption(f"Le plus compatible avec votre profil dans cette sélection : **{best}** ({opps[best].compatibilite} %). "
           "Ce n'est pas une recommandation d'achat. Gains et pertes : historique, pas une promesse.")

next_actions(best, pick, "compare")

with st.expander("Indicateurs avancés (scores, sous-notes, graphiques)"):
    rows = {}
    for i in pick:
        o, m = opps[i], opps[i].mesures
        f = lambda k, m=m: "—" if m.get(k) is None or pd.isna(m.get(k)) else pct(m[k])  # noqa: E731
        rows[i] = {"Nom": o.nom, "Score global /100": "—" if o.score is None else o.score,
                   "Niveau de risque": o.niveau_risque, "Compatibilité": f"{o.compatibilite} %", "Évaluation": o.evaluation,
                   "Rendement annualisé": f("Rendement"), "Volatilité": f("Risque"), "Pire baisse": f("Baisse maximale"),
                   "Mois positifs": f("Régularité"), "Performance 1 an": f("Perf. 1 an"),
                   **{f"Sous-note · {k}": ("non noté" if o.sous_notes[k] is None else o.sous_notes[k]) for k in O.SCALES},
                   "Historique": f"{m.get('annees', 0):.1f} ans"}
    st.dataframe(pd.DataFrame(rows), width="stretch")
    terms_caption("Volatilité", "Pire baisse", "Mois positifs")
    c1, c2 = st.columns(2)
    with c1:
        fig = go.Figure()
        fig.add_bar(x=pick, y=[opps[i].score or 0 for i in pick], name="Score /100")
        fig.add_bar(x=pick, y=[opps[i].compatibilite for i in pick], name="Compatibilité %")
        fig.update_layout(barmode="group", height=320, title="Score et compatibilité", yaxis_range=[0, 100],
                          legend=dict(orientation="h", x=0, xanchor="left", y=-0.2, yanchor="top"))
        st.plotly_chart(fig, width="stretch")
    with c2:
        px = ctx["prices"][pick].dropna(how="all").iloc[-3 * 252:]
        base = px.apply(lambda s: s / s.dropna().iloc[0] * 100)
        fig2 = go.Figure([go.Scatter(x=base.index, y=base[c], name=c) for c in pick])
        fig2.update_layout(height=320, title="Évolution sur 3 ans (base 100)", legend=dict(orientation="h", x=0, xanchor="left", y=-0.2, yanchor="top"))
        st.plotly_chart(fig2, width="stretch")
    st.caption("Cours de clôture convertis dans la devise choisie. Le passé ne garantit pas l'avenir.")
disclaimer()
