"""Ce placement est-il pour moi ? Quatre réponses en clair ; la note et ses calculs sont repliés."""
from __future__ import annotations

import html as h

import pandas as pd
import streamlit as st

from components.investor_ui import (
    disclaimer,
    money,
    page_header,
    pct,
    term_columns,
    terms_caption,
)
from components.opportunity_ui import context, next_actions
from components.simple_ui import text
from components.theme import html
from core.investor import opportunity as O
from core.investor.simple_plan import SIMPLE_NAMES, SIMPLE_TEXT

page_header("Ce placement est-il pour moi ?", "Son rendement, son risque, et s'il convient à votre profil.")
ctx = context("dh", note=False)
if ctx is None:
    st.stop()
opps = {o.id: o for o in ctx["opps"]}
if not opps:
    st.info("Aucun placement avec des cours disponibles pour le moment.")
    st.stop()

# Classement : compatibilité puis score
order = sorted(opps, key=lambda i: (getattr(opps[i], "acces", "") == "hypothese", -(opps[i].compatibilite or 0),
                                    -(opps[i].score or 0)))   # hypothèses de calcul en dernier
if st.session_state.get("dh_pick") not in order:
    st.session_state.pop("dh_pick", None)
name = lambda i: SIMPLE_NAMES.get(i, opps[i].nom)
pick = st.selectbox("Placement", order, format_func=name, key="dh_pick")
o = opps[pick]
if pick in SIMPLE_TEXT:
    text(h.escape(SIMPLE_TEXT[pick]))
answers = O.four_answers(o, ctx["loss"], ctx["amount"], lambda v: money(v, ctx["ccy"]))
html('<div class="a-grid">' + "".join(
    f'<div class="a-card {a["etat"]}"><span>{h.escape(a["question"])}</span><b>{h.escape(a["reponse"])}</b>'
    f'<p>{h.escape(a["detail"])}</p></div>' for a in answers) + "</div>")
if o.etranger:
    st.caption("Ce placement est coté à l'étranger. Depuis le Maroc, demandez à votre banque si vous pouvez l'acheter.")
st.caption("Un placement trop risqué tout seul peut convenir en petite part, au milieu des autres : c'est ce que fait « Mon plan ».")
if not ctx["known_profile"]:
    st.page_link("views/investor/plan.py", label="Faire mon plan pour une réponse adaptée à mon profil", icon=":material/flag:")
next_actions(pick, order, "synthese")

with st.expander("Points forts et points faibles", icon=":material/balance:"):
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Points forts**\n" + ("\n".join(f"- {t}" for t in o.points_forts) or "- Aucun point ne se détache."))
    with c2:
        st.markdown("**Points faibles**\n" + "\n".join(f"- {t}" for t in o.vigilance))
with st.expander("Pour les experts : la note et son calcul", icon=":material/calculate:"):
    score = "—" if o.score is None else f"{o.score}/100"
    k = st.columns(4)
    k[0].metric("Note du placement", score, help="Qualité de son historique : rendement, risque, régularité, prix.")
    k[1].metric("Risque", o.niveau_risque, help="D'après sa volatilité" + (f" : {pct(o.mesures['Risque'])} par an." if "Risque" in o.mesures else "."))
    k[2].metric("Accord avec votre profil", f"{o.compatibilite} %")
    k[3].metric("Évaluation", o.evaluation)
    w = O.WEIGHTS[ctx["profile"]]

    def shown(key: str) -> str:
        v = o.mesures.get(key)
        return "—" if v is None or pd.isna(v) else pct(v)
    st.markdown("**La note** : moyenne des sous-notes disponibles, avec des barèmes identiques pour tous les placements. "
                "Un critère sans donnée est exclu, jamais remplacé.")
    st.dataframe(pd.DataFrame([{"Critère": key, "Valeur mesurée": shown(key),
                                "Sous-note /100": "non noté" if o.sous_notes[key] is None else f"{o.sous_notes[key]:.0f}",
                                "Poids (votre profil)": pct(w[key], 0), "Barème": O.SCALES[key][2]} for key in O.SCALES]),
                 hide_index=True, width="stretch")
    st.markdown("**L'accord avec votre profil** : points obtenus sur 100.")
    st.dataframe(pd.DataFrame([{"Contrôle": n, "Points": f"{pts:.0f} / {mx}", "Détail": why} for n, pts, mx, why in o.controles]),
                 hide_index=True, width="stretch")
    st.markdown("**L'évaluation** : " + O.EVAL_RULES)
    st.caption(f"{o.mesures.get('annees', 0):.1f} ans de cours utilisés.")
with st.expander("Tous les placements, classés pour votre profil", icon=":material/format_list_numbered:"):
    tab = O.overview([opps[i] for i in order]).drop(columns=["Évaluation"])
    tab["Placement"] = [name(i) for i in order]
    cols = {"Rendement annualisé": "Rendement par an", "Perf. 1 an": "Rendement sur 1 an", "Compatibilité %": "Accord avec votre profil",
            "Score /100": "Note /100"}
    for c in ["Rendement annualisé", "Volatilité", "Pire baisse", "Mois positifs", "Perf. 1 an"]:
        tab[c] = tab[c].map(lambda v: "—" if v is None or pd.isna(v) else pct(v))
    st.dataframe(tab.rename(columns=cols), hide_index=True, width="stretch",
                 column_config={"Note /100": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d"),
                                "Accord avec votre profil": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d %%"),
                                **term_columns("Volatilité", "Pire baisse", "Mois positifs")})
    terms_caption("Volatilité", "Pire baisse", "Mois positifs")
disclaimer()
