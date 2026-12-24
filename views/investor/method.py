"""Comment les calculs sont faits : sources, frais, hypothèses, méthodes, limites, retours des utilisateurs."""
import pandas as pd
import streamlit as st

from components.investor_ui import disclaimer, page_header, pct
from components.simple_ui import expert_intro
from core.investor.feedback import difficult_screens, load_feedback
from core.investor.markets import CLASSES, LONG_TERM_RETURN, MARKETS

page_header("Comment tout est calculé", "Page d'expert : sources, frais, hypothèses, méthodes et limites.")
expert_intro("En clair", "Nous prenons les vrais cours depuis 2015, nous cherchons la répartition adaptée à votre profil, puis nous calculons "
             "2 000 avenirs possibles. Votre rendement affiché est celui du milieu, frais retirés. Ce n'est jamais une promesse.",
             ("Rendement", "Risque", "Médian", "Monte-Carlo", "Taux sans risque"))

st.subheader("1. Sources des données")
st.dataframe(pd.DataFrame([
    {"Donnée": "Cours des fonds et des actions", "Source": "Tiingo, sinon Twelve Data, sinon Yahoo Finance (cours ajustés des dividendes)",
     "Mise à jour": "À chaque visite (copie locale si Internet est coupé, signalée à l'écran)"},
    {"Donnée": "Cours de change USD/MAD, EUR/MAD", "Source": "Frankfurter (banques centrales), sinon Yahoo Finance ; USD/MAD = EUR/MAD ÷ EUR/USD",
     "Mise à jour": "À chaque visite"},
    {"Donnée": "Comptes et PER des sociétés américaines", "Source": "SEC, le régulateur américain : rapports déposés par les sociétés "
     "(sinon Yahoo Finance)", "Mise à jour": "Une fois par jour ; signalé s'il manque"},
    {"Donnée": "Taux sans risque Maroc", "Source": MARKETS["MA"].source_taux, "Mise à jour": "Hypothèse fixe, modifiable"},
    {"Donnée": "Inflation Maroc", "Source": MARKETS["MA"].source_inflation, "Mise à jour": "Hypothèse fixe"},
    {"Donnée": "Placement monétaire en dirhams", "Source": "Simulé au taux directeur (pas un fonds précis)",
     "Mise à jour": "Calculé"},
    {"Donnée": "Mode démo", "Source": "Cours fictifs générés au hasard (graine fixe)", "Mise à jour": "—"},
]), hide_index=True, width="stretch")

st.subheader("2. Frais utilisés")
st.dataframe(pd.DataFrame([{"Marché": m.nom, "Achat": pct(m.frais_achat, 2), "Change (devise étrangère)": pct(m.frais_change, 2),
                            "Frais annuels": pct(m.frais_annuels, 2), "Taux sans risque": pct(m.taux_sans_risque, 2),
                            "Inflation": pct(m.inflation, 1)} for m in MARKETS.values()]),
             hide_index=True, width="stretch")
st.caption("Les mêmes frais sont déduits partout : tests des stratégies, projections, nombre de parts et fiche.")

st.subheader("3. Hypothèses")
st.markdown("- **Rendement espéré modéré** : moitié rendement des 5 dernières années, moitié moyenne de long terme "
            "par type de placement : " + ", ".join(f"{CLASSES[k].lower()} {pct(v, 1)}" for k, v in LONG_TERM_RETURN.items())
            + ".\n- **Inflation** utilisée pour exprimer les montants en pouvoir d'achat d'aujourd'hui.\n"
            "- **Impôts non simulés** ; achat d'un nombre entier de parts.")

st.subheader("4. Méthodes")
st.markdown(
    "- **Profil** : le plus élevé dont vous remplissez toutes les conditions. Baisse acceptée : 10 % pour Prudent, 20 % pour "
    "Modéré et Équilibré, 35 % pour Dynamique. Durée : 3 ans au moins pour Modéré, 5 ans pour Équilibré, 8 ans pour Dynamique. "
    "Épargne de précaution : sans elle, Modéré au maximum ; si une partie de l'argent peut devenir nécessaire, Équilibré au "
    "maximum.\n"
    "- **Stratégies** : testées sur une dizaine de périodes passées de 2 ans, décalées de 6 mois ; chaque fois, la "
    "répartition est calculée **uniquement avec les 4 années précédentes**. Comparées à deux repères simples : "
    "part égale dans chaque placement, et placement sans risque.\n"
    "- **Projections** : deux méthodes côte à côte — tirages au hasard selon une loi normale, et recollage de "
    "vrais blocs de 6 mois de l'historique (krachs compris).\n"
    "- **Notes des actions** : moyenne d'un classement entre actions et d'un barème fixe ; une donnée manquante est "
    "signalée, jamais remplacée.\n"
    "- **Change** : effet d'une variation de ±10 % et des variations réellement observées sur 12 mois.")

st.subheader("5. Limites")
st.markdown("- Le passé (depuis 2015) ne garantit pas l'avenir.\n- L'accès réel à chaque placement dépend de votre "
            "banque ou courtier.\n- Ce n'est pas un conseil en investissement agréé ; aucun ordre n'est passé.")

st.subheader("6. Vérifications automatiques")
st.markdown("Plus de 340 tests automatiques vérifient les calculs (profil, stratégies sans regard vers le futur, "
            "projections, frais, change…). Ils sont relancés automatiquement sur GitHub à chaque mise à jour.")

st.subheader("7. Ce que disent les utilisateurs")
rows = load_feedback()
if not rows:
    st.caption("Aucun avis pour l'instant. Le questionnaire apparaît à la fin du parcours.")
else:
    notes = [r["note"] for r in rows if r.get("note")]
    st.metric("Facilité moyenne (sur 5)", f"{sum(notes) / len(notes):.1f}".replace(".", ","), f"{len(rows)} avis",
              delta_color="off")
    hard = difficult_screens(rows)
    if hard:
        st.bar_chart(pd.Series(hard).sort_values(ascending=False), horizontal=True)
        st.caption("Écrans jugés difficiles : ce sont ceux à simplifier en priorité.")
disclaimer()
