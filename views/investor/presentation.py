"""Présentation du projet : problème, fonctionnement, résultats clés, limites, captures et démo de 2 minutes."""
from pathlib import Path

import streamlit as st

from components.investor_ui import disclaimer, page_header

CAPTURES = Path(__file__).resolve().parents[2] / "docs" / "captures"

page_header("Présentation du projet", "", "Invest Décision")
st.caption("Invest Décision · projet EMSI · aide à la décision pour l'investisseur particulier à long terme")

st.markdown("### 1. Le problème")
st.markdown("""
- Un particulier qui veut investir à long terme (au Maroc ou à l'international) fait face à **trop de choix** et à
  **trop de jargon** : actions, fonds, frais, change, volatilité…
- Les outils existants montrent souvent un rendement passé **sans le risque**, **sans les frais** et sans dire
  si le placement est vraiment **accessible** depuis sa banque.
- Résultat : des décisions prises à l'instinct, ou pas de décision du tout.
""")

st.markdown("### 2. Le fonctionnement")
c = st.columns(4)
for col, (t, d) in zip(c, [("🙋 Questions", "Huit questions, une par écran, sans compte ni jargon."),
                           ("🧪 Stratégies testées", "Trois stratégies testées sur des périodes passées jamais vues, "
                                                    "frais et change compris, comparées à des repères simples."),
                           ("📈 Scénarios", "Deux méthodes de projection : défavorable, médian, favorable — "
                                           "jamais une promesse."),
                           ("🧾 Décision", "Une page de résultat, puis un plan enregistré et suivi.")]):
    col.markdown(f"**{t}**\n\n{d}")

st.markdown("### 3. Résultats clés")
st.markdown("""
- **Résumé de décision** en haut des résultats : montant investi, stratégie, niveau de risque, frais, limites.
- **Fiches « À retenir »** : chaque résultat est traduit en une phrase claire.
- **Tableau de bord et Marchés** : actions à faire tirées des alertes réelles, graphiques interactifs (périodes, moyennes mobiles, baisse depuis le sommet), corrélations.
- **Risques et coûts concrets** : alerte de concentration, perte en dirhams si baisse de 10/20/30 %, résultat avant/après frais.
- **Honnêteté des tests** : quand une simple répartition à parts égales fait mieux, l'application le dit.
- **Qualité des données visible** : date de mise à jour, période observée, statut (récentes, anciennes, démonstration).
- **Fiabilité** : plus de 280 tests automatiques, relancés à chaque modification (GitHub Actions).
""")

st.markdown("### 4. Limites")
st.markdown("""
- Le passé ne garantit pas l'avenir ; les projections reposent sur des hypothèses.
- Cours : Tiingo, Twelve Data ou Yahoo Finance ; change : Bank Al-Maghrib et BCE. Certaines séries marocaines sont incomplètes ou simulées (signalé à l'écran).
- Impôts non simulés ; accès réel aux placements à confirmer auprès de la banque.
- Outil pédagogique : **aucun ordre réel n'est passé**, ce n'est pas un conseil en investissement.
""")

shots = sorted(CAPTURES.glob("*.png"))
if shots:
    st.markdown("### 5. Captures d'écran")
    cols = st.columns(2)
    for i, p in enumerate(shots):
        cols[i % 2].image(str(p), caption=p.stem.split("_", 1)[-1].replace("-", " ").capitalize(),
                          width="stretch")

st.markdown("### 6. Démonstration guidée en 2 minutes (soutenance)")
st.markdown("""
| Temps | Écran | Ce qu'on montre | Phrase clé |
|---|---|---|---|
| 0:00 – 0:15 | Accueil | Un bouton, un exemple chiffré | « On commence sans compte. » |
| 0:15 – 0:50 | Mon plan | 8 questions, une par écran | « Pas de jargon, et les pertes sont montrées en dirhams. » |
| 0:50 – 1:20 | Résultat | Trois issues, répartition, risque à accepter | « On montre ce qu'on peut perdre avant de proposer. » |
| 1:20 – 1:35 | Non, moins de risque | Le plan se recalcule | « Le plan s'adapte à la personne, pas l'inverse. » |
| 1:35 – 2:00 | Simulateur, 3 cas | Prudent, modéré, dynamique côte à côte | « La décision reste à l'investisseur. » |
""")
st.caption("Sans Internet : Mon compte → Utiliser des données fictives.")
disclaimer()
