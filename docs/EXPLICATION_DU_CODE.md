# Invest Décision — Explication du code

Ce document explique les parties du code qui portent la **logique métier** de l'application. Il suit le chemin de l'utilisateur : des données de marché jusqu'à la décision, puis le suivi et les alertes. Les éléments purement visuels ne sont résumés qu'à la fin.

---

## Sommaire

1. [Architecture générale](#1-architecture-générale)
2. [Navigation et état de session](#2-navigation-et-état-de-session)
3. [Données de marché et devises](#3-données-de-marché-et-devises)
4. [Profil de l'investisseur](#4-profil-de-linvestisseur)
5. [Stratégies et tests historiques décalés](#5-stratégies-et-tests-historiques-décalés-le-cœur)
6. [Aide au choix des actions](#6-aide-au-choix-des-actions)
7. [Projections de l'épargne et mesure des risques](#7-projections-de-lépargne-et-mesure-des-risques)
8. [Le parcours : orchestration des calculs](#8-le-parcours--orchestration-des-calculs)
9. [Garde-fous : concentration, baisses, frais](#9-garde-fous--concentration-scénarios-de-baisse-frais)
10. [Comptes, plans enregistrés et suivi](#10-comptes-plans-enregistrés-et-suivi)
11. [Alertes par e-mail](#11-alertes-par-e-mail)
12. [Tableau de bord et page Marchés](#12-tableau-de-bord-et-page-marchés)
13. [Fiche de décision](#13-fiche-de-décision)
14. [Interface (résumé)](#14-interface-résumé)
15. [Tests et intégration continue](#15-tests-et-intégration-continue)

---

## 1. Architecture générale

L'application sépare le **calcul** de l'**affichage** :

```
invest-decision/
├── app.py                    Point d'entrée Streamlit : connexion, navigation
├── config.py                 Couleurs, crises historiques (CRISES), version
├── core/                     CALCULS (aucun appel à Streamlit, testables seuls)
│   ├── market_gateway.py     Sources de cours : Tiingo, Twelve Data, Frankfurter, Yahoo
│   ├── sec.py                Comptes officiels des sociétés américaines (SEC), chiffre par chiffre
│   ├── fundamentals.py       Profil d'une société : SEC, sinon Yahoo ; copie locale d'un jour
│   ├── data_loader.py        Chargement, copies de secours, devises
│   ├── portfolio.py          Rendement achat-conservation, baisse maximale
│   └── investor/
│       ├── markets.py        Marchés Maroc / International, actifs, frais
│       ├── data.py           Nettoyage du change, conversion de devise
│       ├── demo.py           Cours fictifs (mode démo)
│       ├── profile.py        Questionnaire → profil de risque
│       ├── strategies.py     3 stratégies + tests décalés + recommandation
│       ├── selection.py      Note des actions, nombre de titres, dérive
│       ├── projection.py     Monte-Carlo, scénarios, risques
│       ├── insights.py       Phrases « À retenir », concentration, frais
│       ├── market_view.py    Indicateurs de marché (tableau de bord)
│       ├── planner.py        Résultats, compatibilité et plan (parcours simple et détaillé)
│       ├── simple_plan.py    Parcours simple : questions, noms simples, adaptation au risque accepté
│       ├── glossary.py       Les mots expliqués : une phrase et un exemple par mot
│       ├── news.py           Actualités en français (flux RSS des journaux)
│       ├── accounts.py       Accès des pages au backend
│       ├── notify.py         Alertes et envoi d'e-mails (SMTP)
│       └── decision.py       Fiche de décision HTML
├── backend/                  BASE DE DONNÉES : comptes, sessions, plans, achats, alertes
├── components/               BRIQUES D'INTERFACE (cartes, graphiques, barre de navigation)
├── views/investor/           PAGES (parcours, suivi, tableau de bord, marchés…)
├── scripts/alert_watcher.py  Surveillance des plans, chaque minute
└── tests/                    tests automatiques (pytest)
```

**Flux principal :**

```
market_gateway ──► load_prices ──► market_prices (conversion en MAD/USD/EUR)
                                        │
Questionnaire ──► compute_profile ──────┤
                                        ▼
                         propose (3 stratégies, tests décalés)
                                        │
                                        ▼
               project / bootstrap_project (fourchette d'épargne)
                                        │
                                        ▼
                  build_plan ──► fiche de décision + plan enregistré
                                        │
                                        ▼
            Mon suivi (dérive) · alert_watcher (e-mails chaque minute)
```

Le choix de garder `core/` sans Streamlit permet de tester chaque calcul avec `pytest` et de réutiliser les mêmes fonctions dans le script de surveillance.

---

## 2. Navigation et état de session

**Fichier :** `app.py`

**Rôle :** afficher la page de connexion ou l'application selon que l'utilisateur est connecté.

**Fonctionnement :**
- **Utilisateur non connecté :** seule `login.py` est accessible, avec `presentation.py`. Les adresses des pages privées (dashboard, journey…) renvoient aussi vers `login.py`. Ainsi, un rechargement de page n'affiche jamais « Page not found ».
- **Après « Commencer » ou la connexion :** la barre du haut (`components/sidebar.py`) montre Accueil, Mon plan, Placements, Plus et le compte ; sur téléphone, elle devient une barre en bas de l'écran. Pendant les 4 questions, le menu est masqué. Les autres pages sont déclarées dans `app.py` et ouvertes depuis `tools.py`.

**État du parcours :** tout le parcours vit dans un seul dictionnaire, `st.session_state["inv"]` :

```python
inv = st.session_state.setdefault("inv", {"step": 0, "reached": 0})
# step, answers, profile, market, currency, initial, monthly, horizon, stocks, strategy…
```

Pour un compte connecté, ce dictionnaire est sauvegardé automatiquement comme brouillon à chaque changement (`Accounts.save_draft`). Le parcours reprend donc là où il s'était arrêté.

---

## 3. Données de marché et devises

### 3.1 Téléchargement robuste — `core/data_loader.py`

**`load_prices(tickers, start, end)`** applique pour chaque code une chaîne de repli :

1. téléchargement groupé (une requête par source) ;
2. nouvelle tentative pour les codes en échec. Si tout le lot a échoué, il s'agit probablement d'une coupure réseau : une seule tentative groupée est faite, sans attendre un délai par code ;
3. **cache disque** (Parquet) : dernières données valides connues, avec leur date ;
4. sinon, l'échec est **déclaré** (`MISSING`). Aucune donnée n'est inventée.

Le résultat (`MarketData`) indique pour chaque code sa source : `live`, `cache` ou `missing`. Cette information est affichée à l'utilisateur (« Données récentes », « Copie locale »…).

### 3.2 Marchés et actifs — `core/investor/markets.py`

Deux objets `Market` décrivent les deux modes de l'application :

| | `MAROC` | `INTERNATIONAL` |
|---|---|---|
| Devise | MAD | USD, EUR ou MAD |
| Taux sans risque | 2,25 % (Bank Al-Maghrib) | 4 % (bons du Trésor américain) |
| Frais d'achat / de change / annuels | 0,6 % / 0,5 % / 0,4 % | 0,1 % / 0,2 % / 0,2 % |
| Actifs | monétaire MAD + 7 ETF + 10 actions | 7 ETF + 10 actions |

Chaque `Asset` porte sa classe (actions, obligations, or, immobilier, monétaire), sa devise et un **plafond** de poids. Par exemple : SPY 50 % au plus, une action 15 % au plus.

`LONG_TERM_RETURN` fixe un rendement de long terme par classe (actions 7 %, obligations 3,5 %…). Il sert à modérer les rendements historiques (voir §5).

`availability(asset, market, residence)` ne présente **jamais** un actif comme « achetable » : il est soit simulé, soit à vérifier auprès de l'intermédiaire. Pour un résident marocain, les actifs étrangers sont marqués « Simulation » (règles de l'Office des changes).

### 3.3 Conversion de devise — `core/investor/data.py`

- **`clean_fx(s)`** supprime les pics isolés d'un cours de change. Un point qui s'écarte de plus de 1,5 % de la médiane sur 5 séances est remplacé par la dernière valeur valide.
- **`fx_rate(legs, quotes)`** calcule un cours croisé : `Π cours^puissance`. USD → MAD passe par `EURMAD / EURUSD`, car la série directe `USDMAD=X` contient des pics erronés.
- **`to_currency(prices, asset_ccy, rates, target)`** multiplie chaque prix par le cours de change. Le cours est reporté vers l'avant uniquement, pour gérer les jours fériés différents.
- **`money_market(index, rate)`** construit le placement monétaire en dirhams : `100 × (1 + taux)^(jours/365)`. C'est une série calculée, sans risque ni change.

### 3.4 Assemblage — `components/investor_ui.py::market_prices`

Mise en cache une heure (`st.cache_data`), cette fonction :
1. télécharge les actifs et les cours de change nécessaires ;
2. **exclut** les actifs qui ont moins de 8 ans d'historique ou une variation quotidienne de plus de 40 % (donnée aberrante) ;
3. convertit tous les prix dans la devise choisie et ajoute le monétaire MAD ;
4. renvoie `{"prix", "natifs", "taux", "sources", "exclus", "messages"}`.

**Mode démo** (`core/investor/demo.py`) : `demo_prices` renvoie **exactement la même structure**, avec des cours fictifs. Ce sont des marches aléatoires corrélées à un facteur de marché, générées avec la graine fixe 2024. Le reste de l'application ne fait aucune différence entre les deux modes.

---

## 4. Profil de l'investisseur

**Fichier :** `core/investor/profile.py`

**Rôle :** transformer les réponses en un profil de risque (Prudent, Modéré, Équilibré ou Dynamique) et en limites concrètes.
Le questionnaire a 4 écrans : le montant, la durée (`horizon`), la baisse acceptée (`compromis`) et l'épargne de
précaution (`capacite`).

### 4.1 La règle — `compute_profile(answers)`

Le bon profil est **le plus élevé dont la personne remplit toutes les conditions**. Chaque réponse permet un profil
maximal ; `compute_profile` retient le plus prudent de ces maximums.

| Réponse | Profil maximal |
|---|---|
| Baisse acceptée de 10 % / 20 % / 35 % (`ACCEPTED_LOSS`) | Prudent / Équilibré / Dynamique |
| Argent nécessaire dans moins de 3 ans / 3 ou 4 ans / 5 à 7 ans / 8 ans ou plus | Prudent / Modéré / Équilibré / Dynamique |
| Pas encore d'épargne de précaution | Modéré |
| Besoin possible d'une partie de l'argent placé | Équilibré |

Les durées viennent de `horizon_conseille`, la durée conseillée de chaque profil (`horizon_answer`).

### 4.2 L'explication affichée — `RULES`, `why_profile`

Chaque règle appliquée est expliquée en clair (`ProfileResult.plafonds`). `simple_plan.why_profile` en fait la phrase du
résultat, par exemple « Vous acceptez une baisse de 35 %, mais vous n'avez pas encore d'épargne de précaution. »

### 4.3 Ce que le profil impose — `PROFILES`

Chaque `ProfileDef` fixe les contraintes utilisées par toutes les étapes suivantes :
- `vol_max` : volatilité maximale ;
- `perte_max` : baisse acceptable indicative ;
- `bornes` : minimum et maximum par classe d'actifs. Exemple pour le profil Modéré : actions de 35 à 65 %, obligations de 25 à 55 % ;
- `horizon_conseille`.

### 4.4 Aides à la compréhension

- `DONT_KNOW` : pour la réponse « Je ne sais pas », une explication et une réponse **prudente** suggérée, que l'utilisateur doit valider.
- `influence(result)` : le profil que chaque réponse permet.
- `coherence_alerts(...)` : détecte les contradictions. Exemple : la perte déclarée acceptable est de 10 %, mais le profil peut perdre 20 %. L'écart est traduit en montant.

---

## 5. Stratégies et tests historiques décalés (le cœur)

**Fichier :** `core/investor/strategies.py`

**Rôle :** construire trois répartitions possibles, les tester honnêtement sur le passé et ne recommander une stratégie que si elle **domine clairement**.

### 5.1 Les trois stratégies

| Clé | Nom | Méthode |
|---|---|---|
| `securite` | Sécurité | Variance minimale (Markowitz) |
| `rendement` | Rendement | Sharpe maximal, avec des rendements espérés modérés |
| `simplicite` | Simplicité | Part fixe par classe, poids égaux dans chaque classe (1/N) |

**Rendements espérés modérés** — `expected_returns` : le passé récent n'est pas une promesse. On mélange donc l'historique et une hypothèse de long terme :

```python
μ = 0.5 × μ_historique + 0.5 × LONG_TERM_RETURN[classe]
```

**Optimisation** — `optimize(mu, cov, rf, objective, class_of, bounds, caps, vol_max)` utilise `scipy.optimize.minimize` (méthode SLSQP) avec les contraintes suivantes :
- somme des poids = 1 ;
- `0 ≤ wᵢ ≤ plafondᵢ` ;
- pour chaque classe : `minimum ≤ Σ poids de la classe ≤ maximum` (bornes du profil) ;
- `σ ≤ vol_max`, si c'est possible. Sinon, on relance sans cette contrainte et on le signale (`vol_respectee = False`).

```python
fun = lambda w: w @ S @ w                              # Sécurité : variance
fun = lambda w: -(w @ m - rf) / np.sqrt(w @ S @ w)     # Rendement : −Sharpe
```

Le point de départ est la solution « Simplicité », ce qui rend la convergence plus stable.

**Simplicité** — `class_targets` place chaque classe au **milieu de ses bornes**, puis ajuste pour totaliser 100 % sans sortir des bornes. `simple_weights` répartit ensuite à parts égales dans chaque classe, en respectant le plafond de chaque actif.

### 5.2 Tests historiques décalés — `walk_forward(...)`

C'est la garantie **sans biais d'anticipation** : aucune donnée future n'est utilisée pour fixer les poids.

```
|── 4 ans d'estimation ──|── 2 ans de test ──|
      |── 4 ans d'estimation ──|── 2 ans de test ──|      (décalage de 6 mois)
            |── 4 ans d'estimation ──|── 2 ans de test ──|
```

Pour chaque fenêtre :
1. les poids sont calculés sur les **4 années précédentes** seulement ;
2. ils sont figés, puis appliqués en **achat-conservation** (`buy_and_hold_returns`) sur les 2 années suivantes ;
3. les frais sont déduits (`net_of_costs`) : frais d'achat et de change le premier jour, frais annuels prélevés chaque jour ;
4. on mesure le rendement, la volatilité, le Sharpe et la baisse maximale, et on vérifie si le résultat reste dans le risque du profil ;
5. on marque la stratégie **en tête** (meilleur Sharpe de la fenêtre).

Deux **repères** sont calculés dans chaque fenêtre, mais ne sont jamais recommandés : la part égale dans chaque placement (`equipondere`) et le placement sans risque (`sans_risque`).

### 5.3 Décision prudente — `summarize` puis `choose`

`summarize` donne, pour chaque stratégie : la fréquence en tête, le Sharpe médian, le rendement médian, le **rendement défavorable** (10ᵉ centile), la pire baisse et la part des fenêtres dans le profil.

`choose` applique les règles suivantes :
1. sont éligibles les stratégies qui restent dans le risque du profil dans au moins 50 % des fenêtres ;
2. une stratégie est **recommandée** seulement si elle remplit trois conditions :
   - elle est en tête dans au moins 60 % des fenêtres ;
   - elle a le meilleur Sharpe médian ;
   - son cas défavorable est au moins aussi bon que celui des autres, à 1 point près ;
3. sinon, `recommandee = None` : plusieurs options sont présentées, avec les raisons ;
4. si aucune stratégie n'est éligible, la moins volatile est présélectionnée par prudence.

### 5.4 Point d'entrée — `propose(...)`

`propose` enchaîne `walk_forward`, `summarize` et `choose`. Il calcule ensuite les **poids à investir aujourd'hui** sur les 5 dernières années et renvoie un objet `Proposal` : stratégies, recommandation, options, raisons, résultats par fenêtre et synthèse.

---

## 6. Aide au choix des actions

**Fichier :** `core/investor/selection.py`

### 6.1 Note sur 100 — `score_stocks(stock_returns, core_returns, pe, profile)`

Cinq critères sont calculés sur 3 ans :

| Critère | Donnée | 0/100 | 100/100 |
|---|---|---|---|
| Rendement | rendement annualisé | ≤ 0 % | ≥ 20 % |
| Risque | volatilité | ≥ 50 % | ≤ 15 % |
| Baisse maximale | plus forte baisse | −60 % | −15 % |
| Valorisation | PER | ≥ 40 | ≤ 10 |
| Diversification | corrélation avec les fonds du portefeuille | ≥ 0,9 | ≤ 0,3 |

Chaque critère reçoit deux notes :
- une **note relative** (`_rank`), qui classe l'action parmi les candidates ;
- une **note absolue** (`_absolute`), calculée par interpolation sur le barème fixe ci-dessus.

La sous-note est la moyenne de ces deux notes. La note finale est une **moyenne pondérée selon le profil** (`CRITERIA_WEIGHTS`). Par exemple, le profil Conservateur met 30 % sur le Risque et 30 % sur la Baisse maximale.

Une donnée manquante (PER absent ou négatif) n'est **jamais** remplacée par une note neutre. Elle est exclue du calcul et signalée :

```python
out["Note /100"] = (subs.fillna(0) * w).sum(axis=1) / (avail * w).sum(axis=1)
```

`reasons(row)` traduit les sous-notes en points forts (≥ 67) et en points faibles (≤ 33).

### 6.2 Nombre de titres — `allocate(amount, weights, prices, fee_buy)`

1. On achète d'abord `floor(budget × (1 − frais) / prix)` titres par actif.
2. Le reliquat est ensuite redistribué **une part à la fois** à l'actif le plus en retard sur sa cible. Il faut qu'il manque au moins une demi-part à cet actif et que le reliquat suffise.
3. Le reste est conservé en liquidités, et le poids réel est recalculé.

### 6.3 Dérive — `drift(weights, prices_since)`

Sans rééquilibrage, les poids évoluent avec les cours :

```
poids actuel ∝ wᵢ × Pᵢ(t) / Pᵢ(0)
```

`drift` est utilisée dans « Mon suivi ». Le même principe est repris dans les alertes (voir §11).

---

## 7. Projections de l'épargne et mesure des risques

**Fichiers :** `core/investor/projection.py`, `core/portfolio.py`

### 7.1 Moteur commun — `_simulate(...)`

Pour 2 000 trajectoires, chaque mois :

```
V ← V × exp(r)                       rendement du mois
V ← V − V × frais_annuels / 12       frais de gestion
V ← V + versement × (1 − frais_achat)
```

Le résultat est une fourchette par horizon : **pessimiste** (10ᵉ centile), **médian**, **optimiste** (90ᵉ centile). S'y ajoutent les frais payés, le montant en pouvoir d'achat actuel (corrigé de l'inflation) et la **probabilité de finir sous le total versé**.

### 7.2 Deux méthodes, comparées entre elles

| Fonction | Méthode | Limite affichée |
|---|---|---|
| `project` | Loi normale : `r ~ N((μ − σ²/2)/12, σ/√12)` | Sous-estime les chutes extrêmes |
| `bootstrap_project` | Tirage de **blocs de 6 mois consécutifs** de l'historique réel du portefeuille | Ne contient que le passé observé |

Le rééchantillonnage par blocs conserve les vraies chutes et l'enchaînement des mauvais mois. Avec `recenter=True`, la moyenne est ramenée au même μ modéré que la loi normale : les deux méthodes ont le même centre et ne diffèrent que par la forme du risque.

### 7.3 Risques observés

- **`risk_report(r, amount)`** :
  - le **mois défavorable** : 1 mois sur 20 fait pire (5ᵉ centile des rendements sur 21 séances) ;
  - le pire mois observé ;
  - la **baisse maximale** ;
  - le résultat du portefeuille pendant les crises historiques (`config.CRISES`).
  Tout est converti en montant.
- **`one_year_scenarios`** : pire, mauvaise, médiane, bonne et meilleure année, sur des fenêtres glissantes de 12 mois.
- **`fx_effect`** : effet d'une variation du change, soit `variation × part en devise étrangère`, pour ±10 % et pour les variations observées.

### 7.4 Briques de base — `core/portfolio.py`

- **`buy_and_hold_returns(returns, weights)`** calcule la valeur `V_t = Σ wᵢ Π(1 + rᵢ)` : on achète une fois, sans rééquilibrage. C'est la convention utilisée dans les tests décalés, les projections par rééchantillonnage et le suivi.
- **`max_drawdown(r)`** : `min(V / max_passé(V) − 1)`.

---

## 8. Le parcours : orchestration des calculs

**Fichier :** `views/investor/journey.py`

**Rôle :** enchaîner les 8 étapes et appeler les fonctions du cœur avec les bons paramètres :

```python
LABELS = ["Marché et objectif", "Vos réponses", "Votre profil", "Placements",
          "Stratégies", "Résultats", "Risques", "Synthèse"]
[step_market, step_questions, ..., step_decision][step]()
```

### 8.1 Accès aux données

- **`data()`** fournit les cours. Elle prend la version démo ou la version réelle (`market_prices`). En cas d'erreur, elle affiche un message clair et un bouton « Réessayer », qui vide le cache.
- **`fees()`** reprend les frais du marché. L'utilisateur peut les modifier dans « Paramètres avancés ».
- **`proposal()`** réunit les ETF et les actions choisies, puis appelle `propose` à travers `_propose`. Ce dernier est mis en cache (`st.cache_data`) pour ne pas relancer l'optimisation à chaque clic.

### 8.2 Calcul partagé — `results_numbers()`

Les étapes Résultats, Risques et Décision utilisent **les mêmes chiffres**, calculés une seule fois :

1. poids de la stratégie choisie (les poids négligeables sont retirés) ;
2. frais d'entrée effectifs : `achat + change × part en devise étrangère`. C'est la même règle que dans les tests décalés ;
3. `allocate` : nombre de titres ;
4. `project` (avec frais), `project` **sans frais** (`gross`, pour la comparaison) et `bootstrap_project` ;
5. `fx_effect` pour chaque devise étrangère.

### 8.3 Construction du plan — `build_plan(res)`

`build_plan` assemble un dictionnaire unique qui sert à trois choses :
- générer la fiche de décision (`decision.build_sheet`) ;
- être enregistré dans le compte (`Accounts.save_plan`) ;
- être surveillé par les alertes (`poids`, `initial`, `perte_acceptee`, `date_prix`, `marche_code`, `devise`).

Il contient la décision. Si l'utilisateur dit que le risque ne lui convient pas, la décision devient « Reporter l'investissement ». Il contient aussi la répartition, les frais, la projection, les risques en clair (pire baisse en montant, change, frais, concentration) et les hypothèses.

---

## 9. Garde-fous : concentration, scénarios de baisse, frais

**Fichier :** `core/investor/insights.py`

Ces fonctions traduisent les chiffres en **phrases et en alertes compréhensibles**.

| Fonction | Rôle |
|---|---|
| `concentration_alerts(weights, names)` | Signale une action qui dépasse 10 % du portefeuille (`SINGLE_LIMIT`) ou un secteur qui dépasse 20 % (`SECTOR_LIMIT`). Seules les actions individuelles sont comptées : les ETF sont déjà diversifiés. |
| `drop_scenarios(value, (0.10, 0.20, 0.30), accepted)` | Perte en montant (en dirhams, par exemple), valeur restante et **hausse nécessaire pour revenir** au départ : `d / (1 − d)`, soit +43 % après −30 %. Marque les baisses au-delà de la limite déclarée. |
| `fee_impact(gross, net, paid)` | Écart entre le résultat médian sans frais et avec frais, en montant et en part du gain. |
| `risk_level(vol)` | Faible (< 6 %), Moyen (< 12 %) ou Élevé. |
| `data_status(...)` | Indique si les données sont de démonstration, récentes, anciennes ou une copie locale. |
| `strategy_takeaway`, `results_takeaway`, `risk_takeaway`, `fee_takeaway` | La phrase « À retenir » de chaque écran. |

---

## 10. Comptes, plans enregistrés et suivi

### 10.1 Comptes — `core/investor/accounts.py`

- Mots de passe hachés avec **PBKDF2-HMAC-SHA256**, 600 000 itérations (les anciens mots de passe sont renforcés à la connexion) et un sel aléatoire de 16 octets. Aucun mot de passe n'est stocké en clair ; `hmac.compare_digest` est utilisé à la vérification.
- Stockage par `backend/` : PostgreSQL si `DATABASE_URL` est défini, sinon SQLite (`data/users/accounts.db`, exclu de Git). Chaque écriture est une **transaction** qui ne touche que les lignes concernées.
- Sessions de 14 jours : seule l'empreinte du jeton est en base. Cinq échecs en 15 minutes bloquent la connexion.
- Plans : `save_plan`, `update_plan`, `delete_plan`.
- Mot de passe oublié : `new_recovery_code` donne un code de secours de 16 caractères, affiché une seule fois ; seule son empreinte est en base (`recovery_codes`). `reset_password` l'accepte une seule fois, avec le même verrouillage que la connexion.
- Brouillon du parcours : `save_draft`, `draft`, `clear_draft`.
- Alertes : `set_alerts(username, email, enabled)` (e-mail validé par `EMAIL_RE`) et `alert_subscribers()`.

### 10.2 Suivi — `views/investor/follow.py`

Pour chaque plan enregistré, la page :
- recalcule la valeur actuelle avec `portfolio_value` (achat à la date du plan, sans rééquilibrage) ;
- affiche l'écart aux poids choisis (`drift`) et ce qu'il faut acheter ou vendre ;
- montre la contribution de chaque placement au gain ou à la perte ;
- montre les alertes en cours (l'e-mail se règle dans « Mon compte »).

---

## 11. Alertes par e-mail

### 11.1 Détection — `core/investor/notify.py::plan_alerts(plan, prices, names)`

À partir des cours depuis la date d'achat, trois alertes sont possibles :

| Alerte | Condition |
|---|---|
| Rééquilibrage nécessaire | Un placement s'écarte de plus de 5 points de sa part (`DRIFT_LIMIT`). Le message indique le montant à acheter ou à vendre. |
| Perte au-delà de votre limite | La perte depuis l'achat dépasse `perte_acceptee`, déclarée au questionnaire. |
| Concentration | `concentration_alerts` appliquée aux poids **actuels**. |

Chaque alerte a un **identifiant stable** (par exemple `reequilibrage:SPY,TLT`), qui ne change pas tant que la situation reste la même.

### 11.2 Anti-doublon — `AlertLog`

`data/alerts/sent.json` mémorise les alertes actives de chaque plan :
- `new_alerts` ne garde que celles qui n'ont pas encore été envoyées ;
- `record` remplace la liste par les alertes actives. Une alerte qui disparaît est oubliée et pourra être renvoyée si la situation se reproduit.

### 11.3 Envoi — `smtp_config`, `send_email`

La configuration est lue **uniquement dans les variables d'environnement** : `QI_SMTP_HOST`, `QI_SMTP_USER`, `QI_SMTP_PASSWORD`, `QI_SMTP_PORT` et `QI_SMTP_FROM`. Aucun secret n'est écrit dans le code. Des préréglages existent pour les serveurs gratuits (`gmail`, `outlook`, `brevo`, `mailjet`). L'envoi utilise STARTTLS, ou SSL si le port est 465.

### 11.4 Surveillance — `scripts/alert_watcher.py`

`check_once()` est appelée toutes les **60 secondes** (`--interval`). Elle :
1. parcourt les comptes abonnés et leurs plans réels (les plans de démo sont ignorés) ;
2. relit les cours toutes les 5 minutes (`--refresh`). Le cache d'une heure de `market_prices` est contourné par un `nonce = time // (60 × refresh)` ;
3. calcule `plan_alerts`, filtre avec `AlertLog`, puis envoie **un seul e-mail** qui regroupe les nouvelles alertes (`compose`) ;
4. en cas d'échec d'envoi, n'enregistre pas l'alerte : elle sera retentée à la minute suivante.

---

## 12. Tableau de bord et page Marchés

**Fichiers :** `core/investor/market_view.py` (calculs), `views/investor/dashboard.py` et `markets_page.py` (pages), `components/market_charts.py` (graphiques)

### 12.1 Indicateurs — `market_view.py`

| Fonction | Rôle |
|---|---|
| `performance_table(prices)` | Variations 1J, 1S, 1M, 3M, 6M, depuis le 1ᵉʳ janvier, 1A, 3A, 5A (avec `start_of` et `change`) |
| `rebase(prices)` | Base 100, pour comparer plusieurs actifs |
| `sma`, `drawdown`, `rolling_volatility`, `correlation` | Moyennes mobiles, baisse depuis le plus haut, volatilité glissante, corrélations sur un an |
| `trend_state(series)` | Tendance haussière si `prix > MM50 > MM200`, baissière si `prix < MM50 < MM200`, sinon « sans tendance nette » |
| `class_summary`, `market_reading` | Performance moyenne par classe et phrase de lecture du marché |
| `portfolio_value(weights, prices, start, amount)` | Valeur du portefeuille de l'utilisateur depuis l'achat |
| `trim_incomplete(prices, natives)` | Voir ci-dessous |

**`trim_incomplete`** corrige un problème réel. En fin de journée, le cours de change est souvent publié avant les cours des actions. La dernière ligne ne contient alors que la variation du change, et tous les actifs en dollars affichaient la même variation « 1 jour ». La fonction retire les dernières séances où plus de 60 % des cours d'origine sont identiques à la veille.

### 12.2 Pages

- **Tableau de bord** : choix Maroc/International, liste « À faire » (alertes des plans, reprise du parcours, création d'un plan…), tuiles de marché avec mini-courbes, graphique principal, lecture du marché, « Mon portefeuille » et actualités.
- **Marchés** : comparaison de 6 actifs au plus (base 100 ou prix), MM50 et MM200, panneau de baisse, fiche d'un placement, tableau des performances et carte des corrélations.

---

## 13. Fiche de décision

**Fichier :** `core/investor/decision.py`

**`build_sheet(plan)`** transforme le dictionnaire de `build_plan` en **page HTML autonome**, que l'on peut imprimer en PDF :
1. « Mon plan en une page » ;
2. la décision ;
3. le profil ;
4. les montants ;
5. la répartition (avec le nombre de titres) ;
6. les frais ;
7. les scénarios ;
8. les risques ;
9. les hypothèses ;
10. le plan de suivi.

Tous les textes sont échappés (`html.escape`). Une mention « MODE DÉMO » apparaît si les données sont fictives.

---

## 14. Interface (résumé)

- **`components/investor_ui.py`** regroupe :
  - les fonctions de format (`money`, `pct`, `delta_html`) ;
  - les briques d'affichage (`page_header`, `section`, `tile`, `takeaway`, `action_item`) ;
  - le chargement des marchés (`load_market`, avec gestion d'erreur et bouton « Réessayer ») et `market_prices`.
- **`components/market_charts.py`** contient les graphiques Plotly :
  - `price_chart` : réticule, base 100, MM50/MM200, panneau de baisse, week-ends masqués ;
  - `sparkline`, `correlation_heatmap`, `bar_ranking`.
- **`components/example.py`** contient l'exemple pas à pas (Salma, 6 étapes).
- **`components/simple_ui.py`** contient les éléments des écrans principaux : le grand chiffre, les barres « mal / normalement / bien », l'échelle des profils, la répartition, les mots à définition (`word`), les réponses et l'attente.
- **`assets/style.css`** définit le design system (émeraude et or champagne ; menthe = hausse, corail = baisse ; étoile à huit branches du zellige) : variables de couleur, chiffres tabulaires, focus visible au clavier, `prefers-reduced-motion`, version mobile.

---

## 15. Tests et intégration continue

- **`tests/`** contient plus de 340 tests. **`tests/test_investor.py`** est consacré au parcours investisseur, **`tests/test_app.py`** à l'application réelle (toutes les pages du laboratoire, actualisation, dates, lancement). Ils couvrent :
  - le profil et ses plafonds ;
  - les contraintes de l'optimiseur (somme des poids, bornes par classe, plafonds) ;
  - l'absence de biais d'anticipation dans les tests décalés ;
  - la règle de recommandation ;
  - les projections (fourchette ordonnée, frais) ;
  - `allocate` (aucun dépassement du budget) ;
  - la conversion de devise et le nettoyage des pics ;
  - les alertes (seuils, identifiants stables, anti-doublon) ;
  - la configuration SMTP ;
  - `trim_incomplete` ;
  - les comptes (création, authentification, plans, brouillon).
- **`.github/workflows/tests.yml`** lance `pyflakes` et `pytest` à chaque envoi sur GitHub.

---

*Outil pédagogique d'aide à la décision (projet EMSI) : ce n'est pas un conseil en investissement agréé.*
