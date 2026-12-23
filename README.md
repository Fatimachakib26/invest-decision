# Invest Décision
**Smart Portfolio Optimization & Risk Analytics** — projet de Finance quantitative avancée, EMSI.

Application web interactive (Streamlit) d'optimisation de portefeuille selon le modèle de
Harry Markowitz (1952), alimentée par des données de marché réelles, avec une validation
hors échantillon rigoureuse.

---

## Sujet et problématique
**Sujet :** « Optimisation de portefeuille avec Markowitz » — estimer les rendements moyens et la
covariance d'actifs disposant d'un historique commun, trouver les portefeuilles de **variance
minimale** et de **Sharpe maximal** sous contraintes, les comparer au portefeuille **équipondéré
(1/N)** et vérifier la performance sur une période différente de celle de l'estimation.

**Problématique :**
> Les portefeuilles optimisés par Markowitz font-ils vraiment mieux qu'un portefeuille
> équipondéré, une fois testés sur une période différente de celle de l'estimation ?
> Et quelles méthodes rendent l'optimisation plus robuste ?

---

## Installation et lancement
Prérequis : **Python 3.10 ou plus récent** (3.12 recommandé) et une connexion Internet.

```bash
cd QuantInvest_Pro
python3 -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
L'application s'ouvre sur http://localhost:8501.

Tests automatiques (sans Internet, données synthétiques à graine fixe) :
```bash
python -m pytest -q tests
```

> Si Chrome traduit la page (« Fin » devient « Ailette »), désactivez la traduction automatique.
> L'application se déclare en français et demande à ne pas être traduite.

---

## Version 14 : simple à l'écran, solide derrière
**Interface.** Quatre entrées : *Accueil*, *Mon plan*, *Placements*, *Mon compte*. Huit questions, une par écran, sans
inscription, puis une seule page de résultat : ce que l'on peut gagner, perdre, et où placer l'argent. Si le plan peut
baisser plus que ce que l'investisseur accepte, l'application passe à une version plus prudente et l'explique
(`core/investor/simple_plan.py`). Tout le reste est rangé dans *Plus d'outils*.

**Backend** (`backend/`, SQLAlchemy). Chaque action est enregistrée en base, ligne par ligne, dans une transaction :

| Service | Contenu |
|---|---|
| `auth.py` | PBKDF2 (600 000 itérations), blocage après 5 échecs en 15 minutes, sessions de 14 jours révocables, changement de mot de passe, suppression du compte |
| `store.py` | Plans et versions, achats réels, favoris, questionnaire en cours, simulations, alertes, avis anonymes, journal, export des données |
| `jobs.py` | Vérification quotidienne des alertes, à la première visite du jour (si l'envoi d'e-mails est configuré) |
| `db.py`, `schema.py` | PostgreSQL si `DATABASE_URL` est défini, sinon fichier SQLite ; schéma versionné. Si PostgreSQL est injoignable, un message s'affiche : jamais de repli silencieux |

**Données** (`core/market_gateway.py`). Pour chaque série, la première source qui répond est utilisée et affichée :

| Donnée | Ordre des sources |
|---|---|
| Cours des fonds et actions | Tiingo → Twelve Data → Yahoo Finance |
| Change | Bank Al-Maghrib (dirham) ou BCE, via Frankfurter, sans clé → Yahoo Finance |

Le 22/12/2026, l'EUR/MAD valait 11,057 selon Bank Al-Maghrib et 10,749 selon Yahoo, un écart d'environ 3 % présent
depuis 2015. Les montants en dirhams utilisent maintenant le cours officiel. Actualités et PER viennent encore de Yahoo.

### Configurer le site en ligne
Dans Streamlit Cloud : *App settings → Secrets*. Tout est facultatif, mais **sans `DATABASE_URL`, les comptes sont perdus
quand le site redémarre**.

```toml
DATABASE_URL = "postgresql://…"      # base PostgreSQL (ex. Neon ou Supabase)
TIINGO_API_KEY = "…"                 # cours des fonds et actions
TWELVE_DATA_API_KEY = "…"            # secours
QI_SMTP_HOST = "gmail"               # e-mails d'alerte
QI_SMTP_USER = "…"
QI_SMTP_PASSWORD = "…"
```
Ne mettez jamais ces valeurs dans le code ni sur GitHub.

---

## Version 13 : ce qui a changé
Détail complet : [`docs/V13_JOURNAL.md`](docs/V13_JOURNAL.md). Guide pas à pas : [`docs/GUIDE_UTILISATEUR.md`](docs/GUIDE_UTILISATEUR.md).

| Domaine | Nouveauté |
|---|---|
| Calculs | Aucune renormalisation silencieuse : contraintes infaisables → message explicite ; covariance Ledoit-Wolf ; cours de change corrigés avec les seules séances passées |
| Compatibilité | `core/investor/suitability.py` : *compatible*, *à adapter*, *incompatible* ou *non vérifiable*, avec les contrôles détaillés (risque, perte, horizon, budget, précaution, liquidité, plafonds, frais, accès, données) |
| Parcours | 4 étapes : situation et objectif → possibilités → comparer et simuler → décision ; capacité financière (revenus, charges, réserve) combinée à la tolérance au risque |
| Tableau de bord | Plan en chiffres, décisions à examiner (faits, options, conséquences) |
| Simulateur | Tous les paramètres modifiables, retraits, probabilité d'atteindre l'objectif, sensibilité |
| Portefeuille réel | Journal d'opérations (achat, vente, dividende, frais, apport, retrait), coût moyen, TWR, XIRR, import CSV/Excel, rééquilibrage sans vente par défaut |
| Plan d'achat | Quantités entières ou fractionnaires, frais fixes et proportionnels, budget jamais dépassé, reliquat en liquidités |
| Placements | Recherche et filtres (type, classe, devise, secteur, risque, liquidité, frais, accès, qualité des données), fiches, liste de surveillance, import de cours vérifiés (Bourse de Casablanca) et de catalogues d'OPCVM sourcés |
| Tests historiques | Les actions sont resélectionnées à chaque date avec les seules données passées ; biais du survivant signalé |
| Aide à la décision | Synthèse de l'opportunité (score global /100, risque, compatibilité %, évaluation, points forts / vigilance / à vérifier), comparateur multi-placements, scénarios pessimiste / intermédiaire / optimiste, progression vers l'objectif et alertes |
| Stockage | Comptes en SQLite (`data/users/accounts.db`), migration automatique de l'ancien `users.json` |
| Performance | Pages affichées en 0,3 à 0,8 s (mode démo, mesuré avec Playwright) ; recalcul du simulateur ≈ 0,25 s |

### Limites restantes
- Aucune donnée de la Bourse de Casablanca ni des OPCVM marocains n'est intégrée par défaut : il faut les **importer** depuis une source vérifiée (aucune donnée n'est inventée).
- Les taux Bank Al-Maghrib (2,25 %) et l'inflation HCP (0,7 %) sont saisis à la main : date de vérification affichée « à revérifier ».
- Les règles d'accès (contrôle des changes, comptes titres) sont des **notes à vérifier** auprès d'une banque, pas un avis juridique.
- Projections fondées sur l'historique : ce ne sont ni des promesses ni des plafonds de perte.
- Aucun ordre réel n'est passé ; le plan d'achat est une simulation.
- Sans PostgreSQL, le fichier SQLite convient à un usage local ou de démonstration.
- Le cookie « Rester connecté » est écrit par la page (Streamlit ne sait pas poser de cookie `HttpOnly`) ; il est révoqué à la déconnexion.

---

## Espace investisseur (version 2)
L'application s'ouvre sur une **page de connexion** (création de compte, connexion, ou essai sans compte).
L'investisseur suit ensuite un **parcours guidé**, une étape par écran, avec une barre de progression,
un **assistant** (bulles d'explication, conseils, alertes) et un bouton « Pourquoi cette proposition ? ».

| Étape | Contenu | Méthode |
|---|---|---|
| 1. Marché | Mode **Maroc** (MAD, taux Bank Al-Maghrib 2,25 %, inflation 0,7 %) ou **international** (USD, EUR ou MAD) ; frais, risques, hypothèses modifiables. Pour chaque actif : marché de cotation, devise, source et date des données, frais d'entrée estimés, **statut d'accès** (« Simulation — accès non confirmé », « À vérifier », « Modèle ») | `core/investor/markets.py` |
| 2. Profil | 7 questions A/B/C → lettre majoritaire → **Prudent**, **Équilibré** ou **Dynamique** (égalité : le plus prudent) ; règles de prudence ; présenté comme une **estimation** : réponses qui poussent vers la prudence ou le risque, limites du questionnaire, correction possible d'une réponse | `core/investor/profile.py` |
| 3. Montants | Montant initial, versement mensuel, horizon ; **alertes de cohérence** (épargne de précaution < 3 mois de dépenses, perte acceptée inférieure aux baisses possibles du profil, part du patrimoine, horizon) avec retour au questionnaire | `profile.coherence_alerts` |
| 4. Actions | Période et données affichées ; **sous-notes** par critère (moyenne d'une note **relative** et d'une note **absolue** sur barème fixe) et leurs raisons **avant** la note totale ; donnée manquante (ex. PER) **signalée et non notée**, jamais remplacée par une note neutre ; « aide à la comparaison, pas un signal d'achat » | `core/investor/selection.py` |
| 5. Stratégies | **Sécurité**, **Rendement**, **Simplicité** ; **tests historiques décalés** (≈ 13 périodes de 2 ans, décalées de 6 mois, poids estimés sur les 4 années précédentes puis figés, frais d'achat, de change et annuels déduits) ; % de périodes en tête, rendement médian, cas défavorable (10 %), pire période ; une stratégie n'est dite « dominante » que si elle est en tête ≥ 60 % du temps avec le meilleur Sharpe médian et un cas défavorable au moins aussi bon — sinon **plusieurs options** | `core/investor/strategies.py` |
| 6. Résultats | Répartition, **nombre entier de parts**, statut d'accès des placements ; montants **versés**, **frais payés**, valeur médiane et **pouvoir d'achat actuel** séparés ; **deux projections côte à côte** (loi normale et **rééchantillonnage par blocs** de l'historique réel, avec leurs limites) ; **effet USD/MAD ou EUR/MAD** (±10 % et variations observées) ; scénarios sur 12 mois | `core/investor/projection.py` |
| 7. Risques | Mauvais mois (VaR 95 %), pire mois, pire baisse, crises, comparés à la **perte que l'investisseur a dit accepter** ; question « resteriez-vous investi ? » et propositions pour réduire le risque | `core/investor/projection.py` |
| 8. Actualités | Économie, Maroc et chaque placement retenu (Yahoo Finance) | `yfinance.Search` |
| 9. Décision | Résumé (stratégie, montants, risques, frais, hypothèses, suivi), confirmations, **fiche de décision** téléchargeable (HTML imprimable en PDF), enregistrement du plan | `core/investor/decision.py` |

**Prise en main.**
- **Exemple interactif dès l'accueil** (onglet « Voir un exemple » et page du menu) : Salma, investisseuse fictive ;
  on change son montant, sa durée et sa perte acceptable et chaque étape (profil, répartition, scénarios, risques,
  décision) s'explique.
- **Parcours court, une question par écran** : d'abord les 4 essentielles (montant, durée, besoin de récupérer
  l'argent, perte acceptable), puis quelques questions rapides. Bouton **« Je ne sais pas »** : explication simple et
  réponse prudente proposée, que l'utilisateur doit valider lui-même.
- **Sauvegarde automatique** (compte connecté) : le parcours reprend là où il s'était arrêté.
- **Glossaire intégré** : les mots difficiles de chaque écran s'ouvrent en un clic (« Mots de cet écran »).
- **Mode démo** : cours fictifs (graine fixe), sans compte ni Internet, signalé sur chaque écran et sur la fiche.

**Résultats plus clairs.** Plan **en une page** (somme investie, frais, trois scénarios en MAD avec gain ou perte,
principaux risques) ; comparaison de chaque stratégie avec deux **repères simples** (part égale dans chaque placement,
placement sans risque), en MAD ; « Pourquoi pour moi ? » pour chaque stratégie (lien avec le profil et hypothèses qui
influencent le résultat) ; **date de mise à jour** des cours et signalement des cours fictifs, anciens, en copie
locale ou indisponibles.

**Confiance.** Page **« Nos calculs »** (sources, frais, hypothèses, méthodes, limites) ; projections présentées
comme des scénarios ; **questionnaire de satisfaction** anonyme en fin de parcours (`data/feedback/`, exclu de Git)
dont la synthèse montre les écrans jugés difficiles ; **vérification automatique sur GitHub**
(`.github/workflows/tests.yml` : recherche d'erreurs de code + tests à chaque mise à jour).

**Frais et change cohérents.** Les mêmes frais d'entrée (achat + change × part en devise étrangère) et
annuels sont appliqués dans les tests des stratégies, les projections, l'allocation et la fiche de décision.

**Mon suivi** : retrouver ses plans, modifier versements et horizon, voir l'écart entre l'allocation choisie
et l'allocation actuelle (alerte au-delà de 5 points, montants à acheter ou vendre pour rééquilibrer).
**Actualités** et **Glossaire** sont accessibles depuis le menu. L'interface s'adapte au téléphone et les
graphiques sont animés (tracé des courbes, barres, anneaux).

**Données et précautions.** Tous les cours sont convertis dans la devise de l'investisseur ; USD → MAD passe par
le cours croisé EUR/MAD ÷ EUR/USD ; les cours de Yahoo, s'ils servent de secours, sont filtrés de leurs pics erronés. Les actions de la Bourse de Casablanca ne sont pas diffusées de façon fiable par Yahoo Finance ;
le mode Maroc propose donc un **placement monétaire en dirhams** (hypothèse : rendement = taux directeur, sans
risque de change). Comptes locaux de démonstration (`data/users/`, exclu de Git) ; mots de passe chiffrés par
PBKDF2-HMAC-SHA256. **Aucun ordre réel n'est passé ; ce n'est pas un conseil en investissement agréé.**

Ces pages d'origine ne sont plus affichées dans le menu de l'investisseur, pour garder une interface simple. Leur code (`views/`, `core/`) et leurs tests sont conservés.

| Groupe | Page | Contenu |
|---|---|---|
| Analyse | **Tableau de bord** | Verdict hors échantillon (Memmel), tableau des 3 portefeuilles et du SPY, valeur de 100 investis, KPI traçables, frontière, pondérations, corrélations |
| Analyse | **Portefeuilles** | Fiche de chaque portefeuille : composition, *pourquoi ces poids ?* (entrées, contraintes actives, sensibilité des poids à μ), performance (heatmap mensuelle, sélection d'une zone de dates), attribution, risque, promesse contre réalité ; **bibliothèque** (constructeur, portefeuille cible, duplication, import/export JSON) |
| Analyse | **Comparateur** | 24 indicateurs côte à côte (meilleur en vert, pire en rouge, détail traçable), radar, courbes, poids, contributions au risque, corrélations, p-valeurs de Memmel, **rapport HTML** |
| Analyse | **Indicateurs** | Définition, formule, calcul pas à pas, comparaison portefeuilles / actifs, évolution glissante, lecture et limites |
| Méthode | **Optimisation** | Données et estimation, portefeuilles optimaux et effet du plafond, **frontière cliquable** et volatilité cible, frontière estimée contre réalisée, contribution au risque, Ledoit-Wolf, diversification (TLT, GLD), **panneau de contraintes** (bornes par actif, plafonds par secteur) |
| Méthode | **Risque** | Indicateurs (Sortino, Calmar, VaR, CVaR), distribution, corrélation glissante, **scénarios** (crises, choc hypothétique, Monte-Carlo) |
| Méthode | **Test rétrospectif** | Estimation contre test, fenêtre glissante, significativité, sensibilité (durée d'estimation et fenêtre glissante), export Power BI |
| Données | **Actifs** | Fiche action : profil, prix et performance, risque, fondamentaux, rôle dans les portefeuilles, comparaison, qualité des données |
| Données | **Sources et méthodologie** | Origine de chaque série, traitements, toutes les formules, contrôle de l'optimiseur, hypothèses, références, scripts du cours, journal des calculs |
| Données | **Paramètres** | Actifs, période, date de séparation, fréquence, taux sans risque, bornes, estimateur, fenêtre, rééquilibrage, frais |

**Traçabilité** : chaque indicateur est un objet `Resultat` (valeur, formule, entrées, calcul détaillé avec les vrais
nombres, source avec date de téléchargement, période). Le bouton « ⓘ D'où vient ce chiffre ? » l'affiche, avec les
données utilisées exportables en CSV. Un test vérifie que le calcul détaillé redonne la valeur.

**Barre de sélection globale** : portefeuilles, actifs, période (estimation, test, toute la période, krach Covid,
hausse des taux 2022, personnalisée), indice, fréquence — conservée d'une page à l'autre. Les poids ne sont jamais
réestimés sur la période affichée.

## Méthodologie (résumé)
**Données.** Cours de clôture ajustés (dividendes et splits) via `yfinance`. Report de la dernière
valeur limité à 3 séances (jamais vers l'arrière), exclusion des actifs avec plus de 10 % de valeurs
manquantes, conservation des seules dates communes. En cas d'échec du téléchargement : nouvelle
tentative, puis dernières données valides conservées en cache (horodatées).
Benchmark : ETF **SPY** (rendement total), cohérent avec les cours ajustés des actions.

**Estimation.** Rendements simples r = P_t / P_{t−1} − 1 ; μ = 252 × moyenne ; Σ = 252 × covariance
(empirique ou **Ledoit-Wolf**). Taux sans risque périodique (1 + rf)^(1/252) − 1.

**Optimisation (SciPy SLSQP).** Σwᵢ = 1, 0 ≤ wᵢ ≤ plafond (40 % par défaut, pas de vente à
découvert). Variance minimale : min wᵀΣw. Sharpe maximal : max (wᵀμ − r_f) / √(wᵀΣw), avec
plusieurs points de départ déterministes. Frontière exacte : variance minimale pour 30 à 40
rendements cibles. Convergence et contraintes vérifiées après chaque résolution.
**Contrôle :** sans bornes, le résultat numérique est comparé à la formule fermée
w* = Σ⁻¹1 / (1ᵀΣ⁻¹1) (écart < 10⁻⁴).

**Indicateurs.** Rendement annualisé (TCAM), volatilité, Sharpe, Sortino (écart-type de baisse de
Sortino et Price), Calmar, drawdown maximal, VaR 95 % historique et paramétrique, CVaR 95 %,
contribution au risque RCᵢ = wᵢ(Σw)ᵢ/σₚ (somme = σₚ), nombre effectif de titres 1/Σwᵢ².

**Validation sans biais d'anticipation.**
- *Séparation simple :* poids estimés jusqu'à la date de séparation (31/12/2023 par défaut), puis figés.
- *Fenêtre glissante :* à la clôture de la séance t, estimation sur [t − W + 1, t] uniquement ; les
  poids s'appliquent au rendement de t + 1, puis dérivent avec les cours ; rééquilibrage toutes les
  21 séances ; frais = points de base × Σ|Δw| (achat initial inclus). Toutes les stratégies
  démarrent à la même date. Ces garanties sont marquées `[no look-ahead]` dans `core/backtest.py`
  et testées (`test_no_look_ahead_future_changes_do_not_affect_past_weights`).
- *Significativité :* test de Memmel (2003) sur la différence de Sharpe avec le 1/N ; intervalle de
  confiance à 95 % du Sharpe par bootstrap (1 000 tirages, graine 42).

---

## Exemple de résultats (données du 20/11/2026)
6 actions (AAPL, MSFT, NVDA, AMZN, GOOGL, META), estimation 01/2019 – 12/2023, test 01/2024 –
11/2026, plafond 40 %, taux sans risque 4 % :

| Portefeuille | Sharpe estimé | Sharpe en test |
|---|---|---|
| Variance minimale | 0,91 | 0,83 |
| Sharpe maximal | **1,24** | 0,99 |
| Équipondéré (1/N) | 0,99 | 0,94 |

Le Sharpe maximal reste devant le 1/N hors échantillon, mais l'écart **n'est pas significatif**
(test de Memmel, p ≈ 0,87), et l'optimiseur surestime sa propre performance (1,24 annoncé contre
0,99 obtenu). En fenêtre glissante, aucune stratégie ne se distingue significativement du 1/N.
Ces conclusions rejoignent DeMiguel, Garlappi et Uppal (2009). *Les chiffres évoluent à chaque
actualisation des données.*

---

## Architecture
```
QuantInvest_Pro/
├── app.py                 Point d'entrée : thème, navigation, chargement des données
├── config.py              Paramètres par défaut et contraintes (séparés du code métier)
├── core/                  Moteur de calcul, sans Streamlit, testé avec pytest
│   ├── data_loader.py     Téléchargement, nouvelle tentative, cache, devises
│   ├── preprocessing.py   Nettoyage, historique commun, fréquence
│   ├── returns.py         Rendements, μ, Σ, corrélation glissante
│   ├── robust.py          Covariance empirique / Ledoit-Wolf
│   ├── optimization.py    Markowitz (SLSQP), frontière, contrôle analytique
│   ├── portfolio.py       Performance, risque, contributions au risque
│   ├── backtest.py        Séparation simple, frontière réalisée, fenêtre glissante, sensibilité
│   ├── stats_tests.py     Test de Memmel, bootstrap
│   ├── capm.py            Bêta, alpha, statistiques descriptives
│   ├── verdict.py         Synthèse en une phrase
│   └── reporting.py       Exports CSV (format long) et Excel
├── backend/               Base de données, comptes, sessions, enregistrements, tâches
├── components/            Interface : thème, menu, KPI, graphiques, formats français, cache
├── core/investor/         Parcours investisseur : marchés, profil, stratégies, projection, comptes, fiche
├── views/                 Les pages (affichage uniquement) ; views/investor/ : connexion, parcours, suivi
├── assets/                Feuille de style, logo
└── tests/                 tests automatiques (pytest)
```

---

## Limites
- **Rendements passés ≠ rendements futurs** : μ est l'entrée la plus bruitée du modèle ; c'est la
  principale cause de l'écart entre Sharpe annoncé et réalisé.
- **Hypothèse de normalité** : les rendements observés ont des queues épaisses (kurtosis élevée) ;
  la VaR paramétrique sous-estime alors le risque.
- **Univers réduit et biais du survivant** : 6 grandes valeurs technologiques américaines qui ont
  connu une forte hausse ; les conclusions ne se généralisent pas à tout le marché.
- **Taux sans risque constant**, exécution au cours de clôture, actions fractionnables, pas
  d'impôts ni de contrainte de liquidité.
- **Puissance statistique limitée** : quelques années de données ne permettent pas de distinguer
  des écarts de Sharpe de 0,2 à 0,3.
- Devises multiples non converties (alerte affichée).

---

## Références
- Markowitz, H. (1952). *Portfolio Selection*. Journal of Finance.
- Ledoit, O., Wolf, M. (2004). *Honey, I Shrunk the Sample Covariance Matrix*.
- Memmel, C. (2003). *Performance Hypothesis Testing with the Sharpe Ratio*.
- DeMiguel, V., Garlappi, L., Uppal, R. (2009). *Optimal Versus Naive Diversification*.
- Sortino, F., Price, L. (1994). *Performance Measurement in a Downside Risk Framework*.

## Alertes par e-mail

L'application peut envoyer un e-mail **dans la minute** où une alerte apparaît sur un plan enregistré :
rééquilibrage nécessaire (écart de plus de 5 points), perte au-delà de la limite acceptée, concentration
(une action > 10 % ou un secteur > 20 %). Chaque alerte n'est envoyée qu'une fois tant qu'elle reste active.

**1. Choisir un serveur SMTP gratuit**

| Service | Limite gratuite | Hôte (`QI_SMTP_HOST`) | Identifiants |
|---|---|---|---|
| Gmail (le plus simple) | ≈ 500 e-mails / jour | `gmail` | votre adresse Gmail + un **mot de passe d'application** (Compte Google → Sécurité → Validation en deux étapes → Mots de passe des applications) |
| Brevo | 300 e-mails / jour | `brevo` | identifiant et clé SMTP fournis par Brevo |
| Mailjet | 200 e-mails / jour | `mailjet` | clé API et clé secrète Mailjet |
| Outlook | usage personnel | `outlook` | adresse Outlook + mot de passe d'application |

**2. Donner les identifiants dans le terminal** (jamais dans le code ni sur GitHub) :

```bash
export QI_SMTP_HOST=gmail
export QI_SMTP_USER=votre.adresse@gmail.com
export QI_SMTP_PASSWORD='mot de passe d application'
```

**3. Activer les alertes** : dans l'application, *Mon compte* → *Alertes par e-mail* (adresse + interrupteur),
puis « Envoyer un e-mail de test ». Lancez `streamlit run app.py` dans le même terminal que les `export`.

**4. Lancer la surveillance** dans un second terminal (avec les mêmes `export`) :

```bash
python scripts/alert_watcher.py
```

Elle vérifie tous les plans **toutes les 60 secondes** et relit les cours toutes les 5 minutes
(`--refresh 1` pour chaque minute, au risque d'épuiser le quota gratuit des sources). Autres options :
`--once` (une vérification, pour `cron`) et `--test adresse@exemple.com` (e-mail de test).
