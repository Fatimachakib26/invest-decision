"""Présentation du projet : problème, fonctionnement, résultats clés, limites, captures et démo de 2 minutes."""
from pathlib import Path

import streamlit as st

from components.investor_ui import disclaimer, page_header

CAPTURES = Path(__file__).resolve().parents[2] / "docs" / "captures"

page_header("Présentation du projet", "", "QuantInvest Pro")
st.caption("QuantInvest Pro · projet EMSI · aide à la décision pour l'investisseur particulier à long terme")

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
for col, (t, d) in zip(c, [("🙋 Questions", "Une question par écran, « Je ne sais pas » possible, profil expliqué."),
                           ("🧪 Stratégies testées", "Trois stratégies testées sur des périodes passées jamais vues, "
                                                    "frais et change compris, comparées à des repères simples."),
                           ("📈 Scénarios", "Deux méthodes de projection : défavorable, médian, favorable — "
                                           "jamais une promesse."),
                           ("🧾 Décision", "Résumé en une page, fiche téléchargeable, suivi du plan.")]):
    col.markdown(f"**{t}**\n\n{d}")

st.markdown("### 3. Résultats clés")
st.markdown("""
- **Résumé de décision** en haut des résultats : montant investi, stratégie, niveau de risque, frais, limites.
- **Fiches « À retenir »** : chaque résultat est traduit en une phrase claire.
- **Tableau de bord et Marchés** : actions à faire tirées des alertes réelles, graphiques interactifs (périodes, moyennes mobiles, baisse depuis le sommet), corrélations.
- **Risques et coûts concrets** : alerte de concentration, perte en dirhams si baisse de 10/20/30 %, résultat avant/après frais.
- **Honnêteté des tests** : quand une simple répartition à parts égales fait mieux, l'application le dit.
- **Qualité des données visible** : date de mise à jour, période observée, statut (récentes, anciennes, démonstration).
- **Fiabilité** : 157 tests automatiques, relancés à chaque modification (GitHub Actions).
""")

st.markdown("### 4. Limites")
st.markdown("""
- Le passé ne garantit pas l'avenir ; les projections reposent sur des hypothèses.
- Données Yahoo Finance : certaines séries marocaines sont incomplètes ou simulées (signalé à l'écran).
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
| 0:00 – 0:15 | Accueil | Les deux parcours : **Découvrir** et **Construire mon plan** | « On peut découvrir sans compte. » |
| 0:15 – 0:35 | Construire mon plan → mode démo | Une question par écran, « Je ne sais pas » | « Pas de jargon, une réponse prudente si on hésite. » |
| 0:35 – 0:50 | Votre profil | Profil + fiche « À retenir » | « Le profil est expliqué, pas imposé. » |
| 0:50 – 1:15 | Stratégies | Tests sur périodes non vues, repères parts égales et sans risque | « On compare honnêtement à des repères simples. » |
| 1:15 – 1:40 | Résultats | **Résumé de décision**, statut des données, détails repliés | « L'essentiel en 5 chiffres ; le reste s'ouvre au besoin. » |
| 1:40 – 2:00 | Décision | Plan en une page, fiche téléchargée | « La décision reste à l'investisseur. » |
""")
st.caption("Conseil : lancer le mode démo (données fictives, aucune connexion requise) pour une démonstration sans aléa.")
disclaimer()
