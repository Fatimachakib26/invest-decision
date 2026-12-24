# Invest Décision — Présentation du projet

*Projet EMSI · aide à la décision pour l'investisseur particulier à long terme (Maroc et international)*

## 1. Le problème

Un particulier qui veut investir à long terme fait face à trop de choix et trop de mots compliqués. Les outils courants
montrent un rendement passé sans le risque, sans les frais, et sans dire si le placement est vraiment accessible
depuis sa banque. Les décisions se prennent alors à l'instinct, ou ne se prennent pas.

## 2. Le fonctionnement

| Étape | Ce que fait l'application |
|---|---|
| Questions | Quatre questions, une par écran ; en cas de doute, une réponse prudente est indiquée ; sauvegarde automatique |
| Profil | Prudent, Modéré, Équilibré ou Dynamique : le plus élevé dont la personne remplit toutes les conditions (baisse acceptée, durée, épargne) ; la raison est affichée |
| Stratégies | Trois stratégies testées sur des périodes passées non vues (tests décalés), frais et change déduits, comparées à deux repères : parts égales et placement sans risque |
| Rendement | Capital investi, gain et rendement (ROI), si ça se passe mal, normalement ou bien ; deux méthodes de calcul (loi normale, rééchantillonnage historique) |
| Décision | Résumé de décision, plan en une page, fiche téléchargeable, suivi du plan |

## 3. Résultats clés

- **Lisible sans connaissances** : les mots utiles (rendement, capital, risque, frais) sont gardés, reliés à l'argent investi et expliqués d'un clic.
- **Des dessins qui se lisent seuls** : des barres et dix points à la place des courbes statistiques, avec une phrase sous chaque graphique.
- **Le bon profil pour chaque personne**, avec sa raison ; « Mon plan » et « Et si… ? » utilisent le même calcul.
- **Risques et coûts concrets** : la pire baisse passée en dirhams, ce que les frais enlèvent au rendement.
- **Espace expert** : Markowitz, tests sur le passé, VaR, Monte-Carlo, comptes officiels des entreprises (SEC).
- **Honnêteté des tests** : si une simple répartition à parts égales fait mieux, l'application l'affiche.
- **Qualité des données visible** : date de mise à jour, période observée, statut.
- **Fiabilité** : plus de 340 tests automatiques relancés à chaque modification (GitHub Actions).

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
| ![Et si… ?](captures/7_simulateur.png) | |

## 6. Démonstration guidée en 2 minutes (soutenance)

Lancer l'application. Sans Internet : *Mon compte → Utiliser des données fictives*.

| Temps | Écran | Ce qu'on montre | Phrase clé |
|---|---|---|---|
| 0:00 – 0:15 | Accueil | Un bouton, un exemple chiffré | « On commence sans compte. » |
| 0:15 – 0:50 | Mon plan | 4 questions, une par écran | « Pas de mot compliqué, et les pertes sont montrées en dirhams. » |
| 0:50 – 1:20 | Résultat | Le profil et sa raison, le rendement, la répartition, la pire baisse | « On montre ce qu'on peut perdre avant de proposer. » |
| 1:20 – 1:35 | Non, moins de risque | Le plan se recalcule | « Le plan s'adapte à la personne, pas l'inverse. » |
| 1:35 – 2:00 | Plus → Et si… ? | Quatre niveaux de risque : un clic change le résultat | « La décision reste à l'investisseur. » |
