# QuantInvest Pro V13 : journal des modifications

La V13 est livrée en 5 phases. Ce fichier est complété à la fin de chaque phase.

| Phase | Contenu | État |
|---|---|---|
| 1 | Audit, correction des calculs, moteur de compatibilité | ✅ fait |
| 2 | Parcours en 4 étapes, tableau de bord, simulateur | ✅ fait |
| 3 | Transactions réelles, plan d'achat réalisable | ✅ fait |
| 4 | Fournisseurs de données (Maroc, OPCVM, BAM, HCP, import CSV/Excel), analyse avancée | fait |
| 5 | SQLite, sécurité, performance mesurée, tests de parcours, documentation | fait |

---

## Phase 1 : audit et corrections

### Anomalies trouvées pendant l'audit

| # | Fichier | Anomalie | Correction |
|---|---|---|---|
| 1 | `core/investor/strategies.py` | `simple_weights` renormalisait les poids (`w / w.sum()`). Quand les plafonds empêchaient de remplir une classe, la renormalisation dépassait les plafonds par actif et les bornes par classe. | Plus aucune renormalisation. Chaque classe reçoit au plus ce que ses plafonds permettent, et l'excédent va aux autres classes dans leurs bornes. Si c'est impossible, `InfeasibleConstraints` est levée. |
| 2 | même fichier | La faisabilité n'était pas vérifiée avant l'optimisation. | Nouvelle fonction `check_feasibility`, appelée avant SLSQP, avec des messages explicites. |
| 3 | même fichier | La stratégie « Simplicité » renvoyait toujours « volatilité respectée » (`True`), sans calcul. | La volatilité est réellement calculée, avec la même covariance pour les 3 stratégies. |
| 4 | même fichier | Le résultat de SLSQP était renormalisé après `clip`, ce qui pouvait masquer une violation. | Vérification stricte (somme, plafonds, bornes) sans renormalisation. En cas d'échec, une erreur explicite est levée. |
| 5 | même fichier | Quand aucune stratégie n'était dans le profil, la moins volatile était « présélectionnée par prudence ». | Plus aucune stratégie n'est recommandée et `Proposal.aucune_compatible = True`. La moins volatile reste affichée « pour information ». Une stratégie qui dominait les tests mais dont les poids actuels dépassent la volatilité maximale n'est pas recommandée. |
| 6 | même fichier | Covariance empirique seule. | Covariance Ledoit-Wolf par défaut (réutilise `core/robust.py`). `Proposal.robustesse` compare les poids obtenus avec l'empirique et avec Ledoit-Wolf, ainsi que le coefficient de rétrécissement. |
| 7 | même fichier | Les fenêtres de test se chevauchent (2 ans, décalage de 6 mois) mais étaient comptées comme des observations indépendantes. | `Proposal.n_independantes` compte les fenêtres sans chevauchement. Une raison explicite est affichée : une petite différence n'est pas concluante. |
| 8 | `core/investor/data.py` | `clean_fx` utilisait une médiane **centrée**, qui regardait les 2 séances futures (information future). | La médiane porte sur les 5 séances **précédentes** uniquement. Les corrections sont tracées (`clean_fx_report` renvoie le journal). |
| 9 | même fichier | Le report des cours de change n'était pas limité dans `to_currency`. | Report limité à 5 séances (`MAX_FILL`), sans interpolation. Une date sans cours récent est écartée. |
| 10 | `core/investor/selection.py` | `allocate` pouvait utiliser l'argent d'un actif sans prix. Il n'y avait ni frais fixes, ni parts fractionnaires, ni statut par ligne. | Frais variables + frais fixes par ligne. Quantités entières ou fractionnaires. Coût total jamais supérieur au budget (testé). Un actif sans prix reçoit 0 part et son budget reste en liquidités (pas de renormalisation). Ajout du poids réel après arrondi, de l'écart à la cible, du statut et du contrôle de concentration après arrondi. Le résultat est marqué comme simulation. |
| 11 | `core/investor/insights.py` | Le quantile P10 était présenté comme « 1 fois sur 10 vous auriez moins de… ». | Nouvelle formulation : « Selon le modèle, dans 10 % des simulations… Ce n'est pas une perte maximale ». La pire baisse est présentée comme **historique**, pas comme un plafond. |
| 12 | `views/investor/follow.py` | La mise à jour des projections ignorait les frais de change (seul `achat` était utilisé). | Les frais d'entrée sont les mêmes que dans le parcours (`frais_num["entree"]`) : nouveau module `core/investor/plan_update.py`. |
| 13 | même fichier | Modifier le versement ou l'horizon ne recalculait ni la synthèse ni la fiche. | `recompute()` recalcule les projections, la synthèse et le texte de décision. L'ancienne version est conservée dans `plan["versions"]` (numéro de version affiché). |

### Nouveau : moteur de compatibilité (`core/investor/suitability.py`)

`assess(...)` renvoie un statut parmi **compatible**, **à adapter**, **incompatible** et **non vérifiable**, accompagné de :

- la liste des contrôles (respectés, non respectés, inconnus), chacun marqué essentiel ou secondaire, avec la preuve utilisée ;
- les risques principaux ;
- les alternatives à comparer ;
- les vérifications à faire ;
- les hypothèses.

Règles :

1. une contrainte essentielle non respectée donne **incompatible** ;
2. sinon, une information essentielle inconnue donne **non vérifiable** ;
3. sinon, un écart secondaire donne **à adapter**.

Le moteur ne lit **aucune** case cochée ni confirmation de l'utilisateur, qui ne peuvent donc pas lever une incompatibilité.

Contrôles effectués :

- risque, comparé à la volatilité maximale du profil ;
- perte acceptée (0 % avec des placements risqués donne incompatible) ;
- horizon ;
- budget ;
- épargne de précaution ;
- besoin de liquidité ;
- bornes par classe ;
- plafonds par actif ;
- somme des poids ;
- concentration après arrondi ;
- frais ;
- accès aux placements (un accès « simulation » donne non vérifiable) ;
- achetabilité (part de l'allocation à 0 part) ;
- fraîcheur des données.

Intégration :

- L'étape « Décision » pose la question de l'épargne de précaution et affiche le statut, les écarts, les alternatives et le détail des contrôles.
- La décision proposée dépend du statut.
- Le plan est toujours enregistrable, **avec son statut exact**.
- La fiche HTML contient une section « Compatibilité » et la mention « SIMULATION ».

### Tests

- Le nouveau fichier `tests/test_v13.py` contient 21 tests, dont :
  - plafonds et bornes jamais violés ;
  - contraintes impossibles ;
  - volatilité réellement contrôlée ;
  - aucune stratégie compatible ;
  - **absence d'information future dans les tests décalés** et dans le nettoyage du change ;
  - report limité ;
  - budget jamais dépassé avec frais fixes ;
  - prix manquant ;
  - parts fractionnaires ;
  - budget insuffisant ;
  - investisseur sans perte acceptée ;
  - horizon très court ;
  - budget insuffisant ;
  - épargne inconnue ;
  - profil et stratégie incompatibles ;
  - accès non confirmé ;
  - changement de profil après simulation ;
  - plans versionnés.
- Résultat : **188 tests réussis** (167 existants + 21 nouveaux).
- Le parcours complet en mode démo a été testé de bout en bout (Playwright) sans erreur.

### Limites connues, traitées dans les phases suivantes

- **Biais de sélection des actions** : les actions sont notées sur les 3 dernières années, puis incluses dans tout l'historique des tests décalés. Cette information future touche uniquement les actions ajoutées (phase 4 : sélection refaite à chaque date simulée).
- **Biais du survivant** : la liste d'actifs est celle d'aujourd'hui (à documenter dans l'interface en phase 4).
- Le placement monétaire reste une **hypothèse** (taux directeur), désormais documentée comme telle dans le code. Son remplacement par des OPCVM vérifiés est prévu en phase 4.
- Les prix utilisés pour le plan d'achat sont encore les derniers cours ajustés. La séparation avec les prix non ajustés nécessite le fournisseur de données de la phase 4 (l'API `allocate` est déjà prête).
- Le stockage des comptes est encore en JSON (migration SQLite en phase 5).

---

## Phase 2 : parcours, tableau de bord, simulateur

### Navigation en 6 sections (`app.py`)

1. Accueil (tableau de bord)
2. Construire mon plan
3. Explorer (placements, actualités)
4. Mon portefeuille
5. Analyse avancée (simulateur)
6. Connaissances (démo, glossaire, calculs, présentation)

### Parcours en 4 étapes (`views/investor/journey.py`)

| Étape | Écrans |
|---|---|
| 1. Ma situation et mon objectif | marché et **situation financière** (revenus, dépenses, engagements, épargne de précaution, besoin avant l'horizon, objectif), puis les questions |
| 2. Mes possibilités | profil (**tolérance** et **capacité financière** séparées), placements accessibles |
| 3. Comparer et simuler | stratégies, résultats, risques |
| 4. Ma décision | compatibilité, synthèse, vérifications, fiche exportable |

Fonctionnement :

- Les 4 étapes sont des boutons : on revient directement à toute étape déjà atteinte pour modifier une réponse.
- **Invalidation** : si un paramètre change (réponses, montants, profil, placements, frais, situation…), la stratégie choisie, la confirmation de confort et les 3 cases de la décision sont réinitialisées, et un message le signale.
- L'écran « Actualités » sort du parcours. Il reste dans « Explorer » et un lien y mène depuis la décision.

### Capacité financière (`core/investor/capacity.py`)

La capacité financière se mesure à partir de quatre éléments :

- le surplus mensuel, comparé au versement prévu ;
- l'épargne de précaution (au moins 3 mois de dépenses) ;
- le besoin d'argent avant l'horizon (au-delà de 30 % du montant, le profil est limité à Modéré) ;
- les engagements mensuels.

Règles :

- Le profil retenu est **le plus prudent** entre la tolérance (questionnaire) et la capacité.
- Une donnée absente reste **inconnue**. Elle n'est jamais supposée favorable, et le plan est alors « non vérifiable ».

### Tableau de bord (`views/investor/dashboard.py`, `core/investor/review.py`)

« Mon plan en chiffres » présente :

- le capital investi ;
- la valeur actuelle ;
- le gain ou la perte net des apports ;
- les liquidités ;
- le risque estimé ;
- la progression vers l'objectif ;
- l'écart à l'allocation cible ;
- le prochain versement prévu ;
- la date des dernières données, avec la mention « clôtures quotidiennes, pas du temps réel » ;
- le statut de compatibilité.

Ce sont des chiffres de **simulation d'achat**, tant que les transactions réelles ne sont pas enregistrées (phase 3). Si un prix manque, la valeur n'est pas calculée : aucune renormalisation silencieuse.

« Décisions à examiner » : chaque point donne les **faits**, l'**importance**, les **conditions à vérifier**, les **options** (dont « ne rien faire ») et les **conséquences**. Aucun point n'est créé à partir d'une seule hausse, d'une seule baisse ou d'une actualité.

### Simulateur (`views/investor/simulator.py`, `core/investor/simulator.py`)

Paramètres modifiables :

- investissement initial, versement, horizon, objectif ;
- allocation par classe ;
- perte acceptable ;
- rendement (déduit des classes ou saisi) ;
- inflation, frais d'entrée, frais annuels ;
- part en devise étrangère et évolution du change ;
- retraits mensuels à partir d'une année donnée.

Résultats :

- les 2 méthodes côte à côte (loi normale et rééchantillonnage historique par blocs) ;
- les scénarios défavorable, médian et favorable, présentés comme conditionnels au modèle ;
- une explication de la divergence entre les méthodes ;
- la probabilité d'atteindre l'objectif ;
- le capital en pouvoir d'achat ;
- le total versé, les retraits, les frais et le gain distingués ;
- une analyse de sensibilité (rendement ±1 point, frais +0,5 point, versement −20 %, horizon −3 ans) ;
- un avertissement si la pire baisse historique dépasse la perte acceptable.

Les projections du parcours gèrent aussi les retraits et l'objectif (`core/investor/projection.py`).

### Tests et mesures

- 5 nouveaux tests :
  - capacité financière ;
  - retraits et probabilité d'objectif ;
  - simulateur ;
  - synthèse du plan et décisions à examiner ;
  - prix manquant sans renormalisation.
- **193 tests réussis.**
- **Mesure** : un recalcul complet du simulateur (2 méthodes de 2 000 trajectoires + 6 scénarios de sensibilité, horizon de 15 ans) prend **environ 0,25 s** sur le conteneur de test. Le test vérifie un temps inférieur à 2 s.
- Parcours complet testé de bout en bout (Playwright, mode démo) :
  - les 4 étapes jusqu'à la décision ;
  - le simulateur ;
  - le tableau de bord ;
  - l'affichage sur téléphone (390 px).
- Tableau de bord et portefeuille testés avec un compte de test et des cours réels. Le compte a ensuite été supprimé.

---

## Phase 3 : portefeuille réel et plan d'achat

### Journal de transactions (`core/investor/transactions.py`)

- **Opérations** :
  - versement, retrait, achat, vente, dividende, frais, division d'actions ;
  - chaque opération a une date, une quantité, un prix d'exécution, des frais, un montant, une devise, un taux de conversion et une note.
- **Validation de chaque opération** : quantités et prix positifs, code obligatoire, taux obligatoire si la devise diffère.
- **Positions** : coût moyen pondéré, frais d'achat inclus.
- **Montants calculés** :
  - liquidités ;
  - apports nets ;
  - plus-values réalisées et latentes ;
  - dividendes ;
  - frais.
- **Dividendes et divisions** :
  - un dividende est crédité une seule fois, sans modifier la quantité ni le coût ;
  - une division d'actions multiplie la quantité sans changer le coût ;
  - la valorisation utilise le dernier cours, donc rien n'est compté deux fois.
- **Performances** :
  - **TWR** : neutralise les versements et retraits ;
  - **XIRR** : taux interne annualisé ;
  - elles sont calculées seulement si les cours couvrent toute la période. Sinon, elles sont « non calculables ».
- **Contrôles** :
  - une vente supérieure à la quantité détenue est signalée ;
  - des liquidités négatives sont signalées (un versement manque-t-il ?).
- **Titre sans cours** : il n'est pas valorisé et la valeur totale est « incomplète », sans aucune estimation inventée. Un prix manuel peut être saisi.
- **Import CSV (`,` ou `;`) ou Excel** :
  - les en-têtes en français sont reconnus ;
  - les lignes invalides sont rejetées avec leur numéro ;
  - un modèle est téléchargeable.
- **Export** du journal en CSV.
- **Stockage** : par compte (isolation testée), ou dans la session pour un invité.
- **Rééquilibrage** :
  - par défaut, seulement avec les liquidités et le prochain versement (sans vente) ; les ventes peuvent être autorisées ;
  - parts entières, frais variables et fixes ;
  - l'analyse est bloquée si un prix manque.

### Pages

- « Mon portefeuille » contient deux pages :
  - **Portefeuille réel**, nouvelle page : synthèse, ajout, import, journal, rééquilibrage ;
  - **Mes plans**, l'ancienne page de suivi des plans simulés.
- Le tableau de bord affiche une ligne « Portefeuille réel » dès qu'il y a des opérations : valeur, capital effectivement investi, gain net d'apports, liquidités.

### Plan d'achat réalisable (parcours, étape 3)

Le tableau de chaque placement indique :

- nom, code, marché, devise ;
- poids cible ;
- **prix indicatif daté et sourcé** ;
- quantité, coût ;
- frais d'achat, de change et fixes, et montant total ;
- poids réel et écart à la cible ;
- accès, statut.

Le tableau affiche aussi les liquidités restantes.

Fonctionnement :

- Les frais sont calculés **ligne par ligne** : le change ne s'applique qu'aux placements en devise étrangère.
- Deux réglages sont ajoutés aux paramètres avancés : **frais fixes par ordre** et **parts fractionnaires** (si l'intermédiaire le permet).
- Des alternatives sont proposées en cas de 0 part, de concentration après arrondi ou d'accès non confirmé.
- La fiche de décision contient la quantité, le prix indicatif, les frais et le total de chaque ligne, avec la mention « simulation à confirmer ».

### Limite

Les prix indicatifs sont la **dernière clôture** (Yahoo Finance, séries ajustées). L'ajustement ne modifie que le passé, donc la dernière clôture est le vrai dernier cours. Elle reste indicative : ce n'est pas un prix d'exécution.

### Tests

- 10 nouveaux tests :
  - positions, coût moyen, réalisé, dividendes ;
  - division d'actions ;
  - devise étrangère ;
  - prix manquant ;
  - rééquilibrage avec et sans vente ;
  - TWR et XIRR ;
  - valeurs quotidiennes avec versements et retraits ;
  - import CSV avec erreurs ;
  - isolation entre utilisateurs ;
  - frais par ligne.
- **203 tests réussis.**
- Le parcours complet et le portefeuille réel (saisie de 3 opérations, titre sans cours) ont été testés de bout en bout.


## Phase 4 : sources de données et analyse avancée

### Fournisseurs (`core/investor/providers.py`)
- `AssetRecord` : fiche normalisée (source, date, devise, classe, type, accès, caractéristiques documentées seulement).
- `REFERENCES` : taux directeur BAM (2,25 %) et inflation HCP (0,7 %), avec source et lien ; sans date de vérification, statut « à revérifier ».
- `import_prices` : cours vérifiés (CSV/Excel), source obligatoire, contrôles (dates, prix > 0, doublons), **aucune interpolation**.
- `import_opcvm` : catalogue vide par défaut ; code, nom, gestionnaire, catégorie, devise, source et date de vérification obligatoires ; frais inconnus laissés inconnus.
- `exchange_control_note` : rappel à vérifier (pas un avis juridique) pour un résident marocain achetant hors MAD.
- `data_quality` : historique, trous, fraîcheur (information, jamais utilisée comme note).
- MONE.MA renommé « Hypothèse monétaire en dirhams (au taux directeur, pas un produit) ».

### Page Placements (`views/investor/explorer.py`)
Recherche, 9 filtres, fiche détaillée (risque, pire baisse, performance, qualité, accès, source, graphique), liste de surveillance (enregistrée dans le compte), import de cours et d'OPCVM, tableau des données de référence.

### Tests historiques sans information future
`walk_forward(..., stock_rule=(pool, n, profil))` resélectionne les actions à chaque date avec `score_stocks` sur la seule fenêtre d'entraînement (sans PER, non historisé). `propose` ajoute une raison sur la sélection et le biais du survivant.

## Phase 5 : stockage, performance, documentation

### SQLite (`core/investor/accounts.py`)
- Base `data/users/accounts.db`, table `comptes(identifiant, donnees, modifie_le)` ; même API qu'avant.
- Écritures en une transaction (tout ou rien) ; délai d'attente de 10 s en cas d'accès concurrent.
- Migration automatique : `users.json` est importé une fois puis renommé `users.json.migre` (sauvegarde).
- Mots de passe toujours hachés (PBKDF2-SHA256, 200 000 itérations, sel aléatoire).

### Performance mesurée (Playwright, mode démo, serveur local)
| Page | Temps d'affichage |
|---|---|
| Accueil | 0,71 s |
| Parcours | 0,34 s |
| Tableau de bord | 0,57 s |
| Placements (1er / 2e affichage) | 0,68 s / 0,35 s |
| Simulateur | 0,40 s |
| Portefeuille réel | 0,48 s |

Avec les cours réels, le premier chargement dépend de Yahoo Finance (mise en cache 1 h ensuite).

### Vérifications finales
- `pytest` : tous les tests réussis (voir le nombre exact dans le README).
- `pyflakes` propre sur `core/investor`, `views/investor` et `app.py`.
- Parcours de bout en bout (Playwright) sans exception : parcours en 4 étapes, simulateur, tableau de bord, mobile, portefeuille réel, page Placements.

### Documentation
README (section « Version 13 » et limites restantes), `docs/GUIDE_UTILISATEUR.md` (installation, pages, lecture des résultats).

## Amélioration de la présentation (aide à la décision)
Le moteur quantitatif est inchangé ; seules la présentation et l'exploitation des résultats évoluent.

| Partie | Modification | Fichiers |
|---|---|---|
| Accueil | Bouton principal « Trouver ma stratégie d'investissement » | `views/investor/login.py` |
| Questionnaire | 7 écrans au lieu de 8 (montant de départ et versement mensuel sur un seul écran), barre de progression conservée | `views/investor/journey.py` |
| Profil | « Votre synthèse personnalisée » en phrases simples | `core/investor/opportunity.py` (`profile_summary`) |
| Synthèse de l'opportunité | Score global /100, niveau de risque, compatibilité %, évaluation, points forts, vigilance, à vérifier, méthode détaillée | `views/investor/decision_help.py`, `core/investor/opportunity.py` |
| Comparateur | 2 à 6 placements dans un seul tableau, graphiques score/compatibilité et base 100 | `views/investor/compare.py` |
| Fiche de décision | Bloc « Points forts / Risques / Points à vérifier » (écran et fiche HTML) | `journey.py`, `core/investor/decision.py` |
| Simulation | Cartes Pessimiste / Intermédiaire / Optimiste avec atteinte de l'objectif | `views/investor/simulator.py` |
| Suivi | Barre de progression vers l'objectif, temps écoulé, alertes chiffrées | `views/investor/dashboard.py`, `core/investor/review.py` |
| Menu | Vue d'ensemble · Mon profil investisseur · Opportunités d'investissement · Analyse et comparaison · Simulation de portefeuille · Aide à la décision · Suivi du portefeuille · Connaissances | `app.py` |

### Méthode de la synthèse (transparente)
- **Score global /100** : moyenne pondérée selon le profil de 6 sous-notes sur barème fixe (rendement, volatilité, pire baisse, régularité mensuelle, PER pour les actions, qualité des données) ; un critère absent n'est jamais remplacé.
- **Compatibilité %** : volatilité (30 pts), pire baisse face à la perte acceptée (30), horizon face à la durée conseillée de la classe (20), accès (10), historique (10).
- **Évaluation** : « Intéressante à étudier » si score ≥ 70 et compatibilité ≥ 80 % ; « Peu adaptée » si compatibilité < 50 % ; « Non évaluable » si moins d'un an de données ; sinon « À approfondir ». Jamais « acheter » ni « vendre ».
- Tests : `tests/test_opportunity.py` (6 tests) ; 215 tests au total.

## Corrections après test utilisateur (simplicité et cohérence)
| Priorité | Correction |
|---|---|
| Critique | Perte possible comparée à la perte acceptée partout (`opportunity.loss_gap`) : alerte rouge dans la démo, la page profil, la synthèse et le comparateur. Démo de Salma : le profil retenu est désormais le plus dynamique dont la baisse possible reste dans la perte acceptée (15 % → Modéré, 12 %), au lieu d'Équilibré (20 %). |
| Critique | Mode démo : bandeau « cours FICTIFS », qualité des données non notée (plus de « Données fiables 100/100 »), point à vérifier explicite. |
| Importante | Marché, devise et accès expliqués (`opportunity.market_note`) à l'étape 1, dans Placements, Synthèse et Comparateur ; badge « placement étranger : accès à confirmer, simulation ». |
| Importante | Comparateur : tableau « L'essentiel » (profil, gains possibles, pertes possibles, à vérifier) ; scores, sous-notes et graphiques dans « Indicateurs avancés ». |
| Importante | « Et maintenant ? » après chaque synthèse (Synthèse, Comparateur, Décision) : Comparer, Simuler, Approfondir (placement présélectionné). |

Synthèse : 4 cartes répondant aux 4 questions de l'investisseur. Gains possibles = rendements sur 1 an glissant observés (8 fois sur 10 entre le 10e et le 90e centile, médiane) ; pertes possibles = pire baisse historique. Historique, jamais une promesse. 219 tests.

## Accueil et termes techniques
- Accueil : phrase de bénéfice, deux choix distincts (« Découvrir avec un exemple · 2 min », « Créer mon profil · 10 min » en principal), parcours en 4 étapes, aperçu d'une fiche (données fictives, calculées avec le modèle de la démo), marchés disponibles indiqués ; textes secondaires éclaircis.
- Définitions sur place (info-bulles et légendes) de Volatilité, Sharpe, Pire baisse et Mois positifs (`investor_ui.TERMS`).

## Parcours simplifié et cas de présentation
- Menu : Accueil · 1 Mon profil · 2 Découvrir les placements (Placements, Comparer) · 3 Ma synthèse · Simulation · Aide (démonstration, glossaire, méthode, présentation) · Pour aller plus loin (marchés, actualités). « Portefeuille réel » et « Mes plans » retirés du menu (pages conservées).
- Parcours en 3 étapes : Mon profil → Mes placements → Ma synthèse. Première page allégée : devise choisie selon le marché ; devise, frais et placements dans « Voir les hypothèses et les sources » ; situation financière repliée.
- Simulateur : 3 cas de présentation comparables (`core/investor/cases.py`) et tableau côte à côte ; explication pour le jury dans `docs/CAS_PRESENTATION_JURY.md`.
