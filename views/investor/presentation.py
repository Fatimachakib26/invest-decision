"""Présentation du projet : problème, fonctionnement, résultats clés, limites, captures et démo de 2 minutes."""
from pathlib import Path

import streamlit as st

from components.investor_ui import disclaimer, page_header

CAPTURES = Path(__file__).resolve().parents[2] / "docs" / "captures"

page_header("Présentation du projet")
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
for col, (t, d) in zip(c, [("Quatre questions", "Une par écran, sans compte ni mot compliqué. Chaque personne reçoit le profil qui correspond à ses réponses."),
                           ("Une répartition testée", "Trois stratégies testées sur des périodes passées jamais vues, "
                                                    "frais et change compris, comparées à des repères simples."),
                           ("Un rendement chiffré", "Capital investi, gain et rendement (ROI), si ça se passe mal, "
                                                    "normalement ou bien. Jamais une promesse."),
                           ("Une décision", "Une page de résultat, puis un plan enregistré et suivi.")]):
    col.markdown(f"**{t}**\n\n{d}")

st.markdown("### 3. Résultats clés")
st.markdown("""
- **Lisible sans connaissances** : les mots utiles (rendement, capital, risque, frais) sont gardés, liés à l'argent investi, et expliqués d'un clic.
- **Des dessins qui se lisent seuls** : des barres et dix points à la place des courbes statistiques, avec une phrase sous chaque graphique.
- **Le bon profil pour chaque personne** : le plus élevé dont elle remplit les conditions (baisse acceptée, durée, épargne), avec la raison affichée.
- **Risques et coûts concrets** : la pire baisse passée en dirhams, et ce que les frais enlèvent au rendement.
- **Un espace expert** séparé : Markowitz, tests sur le passé, VaR, Monte-Carlo, comptes officiels des entreprises (SEC).
- **Honnêteté des tests** : quand une simple répartition à parts égales fait mieux, l'application le dit.
- **Qualité des données visible** : date de mise à jour, période observée, statut (récentes, anciennes, démonstration).
- **Fiabilité** : plus de 340 tests automatiques, relancés à chaque modification (GitHub Actions).
""")

st.markdown("### 4. Limites")
st.markdown("""
- Le passé ne garantit pas l'avenir ; les projections reposent sur des hypothèses.
- Cours réels : Tiingo, Twelve Data ou Yahoo Finance ; change : Bank Al-Maghrib et BCE. Comptes des entreprises américaines : SEC. Les actions de Casablanca s'ajoutent par fichier officiel : aucune source gratuite automatique.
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
| 0:15 – 0:50 | Mon plan | 4 questions, une par écran | « Pas de mot compliqué, et les pertes sont montrées en dirhams. » |
| 0:50 – 1:20 | Résultat | Le profil et sa raison, le rendement, la répartition, la pire baisse | « On montre ce qu'on peut perdre avant de proposer. » |
| 1:20 – 1:35 | Non, moins de risque | Le plan se recalcule | « Le plan s'adapte à la personne, pas l'inverse. » |
| 1:35 – 2:00 | Plus → « Et si… ? » | Le même argent avec un autre montant ou une autre durée | « La décision reste à l'investisseur. » |
""")
st.caption("Sans Internet : Mon compte → Utiliser des données fictives.")
disclaimer()
