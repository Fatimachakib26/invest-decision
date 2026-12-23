"""Aide à la décision : synthèse d'une opportunité (score, risque, compatibilité, évaluation)."""
from __future__ import annotations

import html as h

import pandas as pd
import streamlit as st

from components.investor_ui import (
    disclaimer,
    html,
    money,
    page_header,
    pct,
    term_columns,
    terms_caption,
)
from components.opportunity_ui import context, next_actions
from core.investor import opportunity as O
from core.investor.profile import PROFILES

page_header("Synthèse de l'opportunité", "Score global, niveau de risque et compatibilité avec votre profil, "
            "avec une méthode transparente. Aide à la réflexion, jamais un ordre d'achat.")
ctx = context("dh")
if ctx is None:
    st.stop()
opps = {o.id: o for o in ctx["opps"]}
if not opps:
    st.info("Aucun placement avec des cours disponibles pour ce marché.")
    st.stop()

# Classement : compatibilité puis score
order = sorted(opps, key=lambda i: (getattr(opps[i], "acces", "") == "hypothese", -(opps[i].compatibilite or 0),
                                    -(opps[i].score or 0)))   # hypothèses de calcul en dernier
if st.session_state.get("dh_pick") not in order:
    st.session_state.pop("dh_pick", None)
pick = st.selectbox("Placement à analyser", order, format_func=lambda i: f"{i} · {opps[i].nom}", key="dh_pick")
o = opps[pick]
if o.etranger:
    st.caption(f"**Placement étranger** ({o.nom}) : accès depuis votre pays à confirmer avec votre banque ; "
               "résultats présentés en **simulation**.")

EVAL_COLOR = {"Intéressante à étudier": "#B57CFF", "À approfondir": "#ECD9FF", "Peu adaptée à votre profil": "#E879C9",
              "Non évaluable": "#A9A3C2"}
RISK_COLOR = {"Faible": "#B57CFF", "Modéré": "#ECD9FF", "Élevé": "#F6B9E4", "Très élevé": "#E879C9", "Inconnu": "#A9A3C2"}


def card(label: str, value: str, color: str = "#EFEDF5", sub: str = "") -> str:
    return (f'<div style="flex:1;min-width:170px;border:1px solid #221F2B;border-radius:14px;'
            f'padding:16px 18px;background:linear-gradient(180deg,#19161F,#121019)"><div style="font-size:12px;color:#9B98AA;'
            f'">{label}</div><div style="font-family:Sora,sans-serif;font-size:27px;font-weight:300;'
            f'color:{color};line-height:1.2;margin-top:6px">{h.escape(value)}</div>'
            f'<div style="font-size:13px;opacity:.7">{sub}</div></div>')


# ------------------------------------------------------------------ Les 4 réponses
ICON = {"ok": "✓", "attention": "△", "alerte": "✕", "info": "", "inconnu": "?"}
BORDER = {"ok": "#B57CFF", "attention": "#ECD9FF", "alerte": "#E879C9", "info": "#A9A3C2", "inconnu": "#A9A3C2"}
answers = O.four_answers(o, ctx["loss"], ctx["amount"], lambda v: money(v, ctx["ccy"]))
loss_ans = answers[2]
if loss_ans["etat"] == "alerte":
    st.error(f"**{loss_ans['detail']}** Ce placement seul pourrait vous faire perdre plus que ce que vous acceptez.",
             icon=":material/block:")
html('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin:6px 0 16px">'
     + "".join(f'<div style="border:1px solid #221F2B;border-top:2px solid {BORDER[a["etat"]]};'
               f'border-radius:12px;padding:14px 16px;background:linear-gradient(180deg,#19161F,#121019)">'
               f'<div style="font-size:13px;opacity:.75">{h.escape(a["question"])}</div>'
               f'<div style="font-family:Sora,sans-serif;font-size:19px;font-weight:600;margin:4px 0">{ICON[a["etat"]]} {h.escape(a["reponse"])}</div>'
               f'<div style="font-size:13px;opacity:.85;line-height:1.4">{h.escape(a["detail"])}</div></div>'
               for a in answers) + "</div>")

score = "—" if o.score is None else f"{o.score}/100"
html('<div style="display:flex;gap:12px;flex-wrap:wrap;margin:8px 0 14px">'
     + card("Score global", score, "#EFEDF5", "cours fictifs (démo)" if o.demo else "qualité historique du placement")
     + card("Niveau de risque", o.niveau_risque, RISK_COLOR[o.niveau_risque],
            f"volatilité {pct(o.mesures['Risque'])}" if "Risque" in o.mesures else "")
     + card("Compatibilité avec le profil", f"{o.compatibilite} %",
            "#B57CFF" if o.compatibilite >= 80 else "#ECD9FF" if o.compatibilite >= 50 else "#E879C9",
            PROFILES[ctx["profile"]].nom)
     + card("Évaluation", o.evaluation, EVAL_COLOR[o.evaluation], "règle expliquée ci-dessous")
     + "</div>")

c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("#### ✓ Points forts")
    st.markdown("\n".join(f"- {t}" for t in o.points_forts) or "_Aucun critère au-dessus de 70/100._")
with c2:
    st.markdown("#### △ Points de vigilance")
    st.markdown("\n".join(f"- {t}" for t in o.vigilance))
with c3:
    st.markdown("#### Points à vérifier")
    st.markdown("\n".join(f"- {t}" for t in o.a_verifier))
st.caption("La compatibilité porte sur ce placement **seul**. Dans un portefeuille diversifié, une petite part d'un "
           "placement plus risqué peut rester cohérente avec votre profil : voir « Mon plan ».")
next_actions(pick, order, "synthese")

with st.expander("Détail du score global (sous-notes et barèmes)"):
    w = O.WEIGHTS[ctx["profile"]]
    def shown(k):
        v = o.mesures.get(k)
        return "—" if v is None or pd.isna(v) else pct(v)
    rows = [{"Critère": k, "Valeur mesurée": shown(k),
             "Sous-note /100": "non noté" if o.sous_notes[k] is None else o.sous_notes[k],
             "Poids (votre profil)": pct(w[k], 0), "Barème": O.SCALES[k][2]} for k in O.SCALES]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("Score = moyenne pondérée des sous-notes **disponibles** (barèmes fixes, identiques pour tous les "
               "placements). Un critère non noté est exclu, jamais remplacé.")
with st.expander("Détail de la compatibilité"):
    st.dataframe(pd.DataFrame([{"Contrôle": n, "Points": f"{pts:.0f} / {mx}", "Détail": why}
                               for n, pts, mx, why in o.controles]), hide_index=True, width="stretch")
    st.caption("Compatibilité = points obtenus / 100. Volatilité et pire baisse comparées aux limites de votre "
               "profil (et à la perte que vous avez dit accepter) ; horizon comparé à la durée conseillée pour la classe.")
with st.expander("Méthodologie de l'évaluation"):
    st.markdown(O.EVAL_RULES)
    st.markdown("Données : cours de clôture (source en ligne ou import vérifié), "
                f"{o.mesures.get('annees', 0):.1f} ans d'historique. Le passé ne garantit pas l'avenir.")

st.markdown("#### Toutes les opportunités du marché")
tab = O.overview([opps[i] for i in order])
for c in ["Rendement annualisé", "Volatilité", "Pire baisse", "Mois positifs", "Perf. 1 an"]:
    tab[c] = tab[c].map(lambda v: "—" if v is None or pd.isna(v) else pct(v))
st.dataframe(tab, hide_index=True, width="stretch",
             column_config={"Score /100": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d"),
                            "Compatibilité %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d %%"),
                            **term_columns("Volatilité", "Pire baisse", "Mois positifs")})
terms_caption("Volatilité", "Pire baisse", "Mois positifs")
if not ctx["known_profile"]:
    st.info("Profil choisi à la main : faites le questionnaire (« Mon plan ») pour une compatibilité "
            "personnalisée (horizon et perte acceptée).", icon=":material/explore:")
disclaimer()
