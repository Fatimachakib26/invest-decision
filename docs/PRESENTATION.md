# QuantInvest Pro — Présentation du projet

*Projet EMSI · aide à la décision pour l'investisseur particulier à long terme (Maroc et international)*

## 1. Le problème

Un particulier qui veut investir à long terme fait face à trop de choix et trop de jargon. Les outils courants
montrent un rendement passé sans le risque, sans les frais, et sans dire si le placement est vraiment accessible
depuis sa banque. Les décisions se prennent alors à l'instinct, ou ne se prennent pas.

## 2. Le fonctionnement

| Étape | Ce que fait l'application |
|---|---|
| Questions | Une question par écran, bouton « Je ne sais pas » (réponse prudente), sauvegarde automatique |
| Profil | Conservateur, modéré ou dynamique ; chaque réponse et son effet sont expliqués |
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
- **Fiabilité** : 157 tests automatiques relancés à chaque modification (GitHub Actions).

## 4. Limites

- Le passé ne garantit pas l'avenir ; les projections reposent sur des hypothèses.
- Certaines séries marocaines sont incomplètes ou simulées (signalé à l'écran).
- Impôts non simulés ; l'accès réel aux placements doit être confirmé auprès de la banque.
- Outil pédagogique : aucun ordre réel n'est passé, ce n'est pas un conseil en investissement.

## 5. Captures d'écran

| | |
|---|---|
| ![Tableau de bord](captures/0_tableau-de-bord.png) | ![Marchés](captures/8_marches.png) |
| ![Accueil](captures/1_accueil.png) | ![Démonstration guidée](captures/2_demonstration-guidee.png) |
| ![Profil](captures/3_profil.png) | ![Stratégies](captures/4_strategies.png) |
| ![Résumé de décision](captures/5_resume-de-decision.png) | ![Risques](captures/6_risques.png) |
| ![Décision](captures/7_decision.png) | |

## 6. Démonstration guidée en 2 minutes (soutenance)

Lancer l'application, puis utiliser le **mode démo** (données fictives, aucune connexion requise).

| Temps | Écran | Ce qu'on montre | Phrase clé |
|---|---|---|---|
| 0:00 – 0:15 | Accueil | Les deux parcours : Découvrir et Construire mon plan | « On peut découvrir sans compte. » |
| 0:15 – 0:35 | Questions (mode démo) | Une question par écran, « Je ne sais pas » | « Pas de jargon, une réponse prudente si on hésite. » |
| 0:35 – 0:50 | Votre profil | Profil et fiche « À retenir » | « Le profil est expliqué, pas imposé. » |
| 0:50 – 1:15 | Stratégies | Tests décalés, repères parts égales et sans risque | « On compare honnêtement à des repères simples. » |
| 1:15 – 1:40 | Résultats | Résumé de décision, statut des données, détails repliés | « L'essentiel en 5 chiffres ; le reste s'ouvre au besoin. » |
| 1:40 – 2:00 | Décision | Plan en une page, fiche téléchargée | « La décision reste à l'investisseur. » |
