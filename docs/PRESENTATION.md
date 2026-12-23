# Invest Décision — Présentation du projet

*Projet EMSI · aide à la décision pour l'investisseur particulier à long terme (Maroc et international)*

## 1. Le problème

Un particulier qui veut investir à long terme fait face à trop de choix et trop de jargon. Les outils courants
montrent un rendement passé sans le risque, sans les frais, et sans dire si le placement est vraiment accessible
depuis sa banque. Les décisions se prennent alors à l'instinct, ou ne se prennent pas.

## 2. Le fonctionnement

| Étape | Ce que fait l'application |
|---|---|
| Questions | Une question par écran, bouton « Je ne sais pas » (réponse prudente), sauvegarde automatique |
| Profil | Prudent, équilibré ou dynamique ; chaque réponse et son effet sont expliqués |
| Stratégies | Trois stratégies testées sur des périodes passées non vues (tests décalés), frais et change déduits, comparées à deux repères : parts égales et placement sans risque |
| Scénarios | Deux méthodes de projection (loi normale, rééchantillonnage historique) : défavorable, médian, favorable |
| Décision | Résumé de décision, plan en une page, fiche téléchargeable, suivi du plan |

## 3. Résultats clés

- **Résumé de décision** en haut des résultats : montant investi, stratégie proposée, niveau de risque, frais estimés, principales limites.
- **Fiches « À retenir »** : chaque résultat traduit en une phrase claire.
- **Tableau de bord et Marchés** : actions à faire tirées des alertes réelles, graphiques interactifs (périodes, moyennes mobiles, baisse depuis le sommet), corrélations.
- **Risques et coûts concrets** : alerte de concentration, perte en dirhams si baisse de 10/20/30 %, résultat avant/après frais.
- **Honnêteté des tests** : si une simple répartition à parts égales fait mieux, l'application l'affiche.
- **Qualité des données visible** : date de mise à jour, période observée, statut.
- **Fiabilité** : plus de 280 tests automatiques relancés à chaque modification (GitHub Actions).

## 4. Limites

- Le passé ne garantit pas l'avenir ; les projections reposent sur des hypothèses.
- Certaines séries marocaines sont incomplètes ou simulées (signalé à l'écran).
- Impôts non simulés ; l'accès réel aux placements doit être confirmé auprès de la banque.
- Outil pédagogique : aucun ordre réel n'est passé, ce n'est pas un conseil en investissement.

## 5. Captures d'écran

| | |
|---|---|
| ![Accueil](captures/1_accueil.png) | ![Questions](captures/2_questions.png) |
| ![Résultat](captures/3_resultat.png) | ![Mon espace](captures/4_mon-espace.png) |
| ![Placements](captures/5_placements.png) | ![Plus d'outils](captures/6_plus-d-outils.png) |
| ![Simulateur](captures/7_simulateur.png) | |

## 6. Démonstration guidée en 2 minutes (soutenance)

Lancer l'application. Sans Internet : *Mon compte → Utiliser des données fictives*.

| Temps | Écran | Ce qu'on montre | Phrase clé |
|---|---|---|---|
| 0:00 – 0:15 | Accueil | Un bouton, un exemple chiffré | « On commence sans compte. » |
| 0:15 – 0:50 | Mon plan | 8 questions, une par écran | « Pas de jargon, et les pertes sont montrées en dirhams. » |
| 0:50 – 1:20 | Résultat | Trois issues, répartition, risque à accepter | « On montre ce qu'on peut perdre avant de proposer. » |
| 1:20 – 1:35 | Non, moins de risque | Le plan se recalcule | « Le plan s'adapte à la personne, pas l'inverse. » |
| 1:35 – 2:00 | Simulateur, 3 cas | Prudent, équilibré, dynamique côte à côte | « La décision reste à l'investisseur. » |
