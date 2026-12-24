# Invest Décision

Projet de finance quantitative avancée — EMSI.

## Présentation

Invest Décision est une application web d'aide à la décision
d'investissement basée sur le modèle de Markowitz.

Elle permet d'analyser les actifs financiers, d'optimiser
la composition d'un portefeuille et d'évaluer les risques
associés à différentes stratégies.

## Problématique

Les portefeuilles optimisés selon le modèle de Markowitz
offrent-ils de meilleures performances qu'un portefeuille
équipondéré lors d'une validation hors échantillon ?

## Fonctionnalités

- Profil investisseur en 4 questions, avec la raison du profil obtenu.
- Résultat lisible sans connaissances : capital investi, gain, rendement (ROI), risque, chaque mot expliqué.
- Analyse des données financières.
- Optimisation de portefeuille.
- Calcul des indicateurs de performance et de risque.
- Construction de la frontière efficiente.
- Comparaison des stratégies d'investissement.
- Simulation et suivi de portefeuille.
- Comptes avec mot de passe, code de secours et données exportables.
- Espace expert (menu Plus) : laboratoire Markowitz, frontière efficiente, test rétrospectif, risques, indicateurs.

## Méthodologie

- Collecte et préparation des données historiques.
- Estimation des rendements et des covariances.
- Optimisation de la variance minimale.
- Maximisation du ratio de Sharpe.
- Comparaison avec le portefeuille équipondéré (1/N).
- Validation hors échantillon.

## Technologies utilisées

- Python
- Streamlit
- NumPy
- Pandas
- SciPy
- Plotly
- SQLAlchemy
- SQLite et PostgreSQL
- Pytest

## Structure du projet

| Élément | Description |
|---|---|
| lancer.py | Lancement comme application de bureau (Windows, Mac, Linux) |
| app.py | Point d'entrée de l'application |
| config.py | Paramètres de configuration |
| core/ | Calculs financiers et optimisation |
| backend/ | Gestion des données et des comptes |
| components/ | Composants de l'interface |
| views/ | Pages de l'application |
| assets/ | Ressources graphiques |
| static/ | Icônes et manifeste de l'application installable |
| tests/ | Tests automatisés |
| docs/ | Documentation |

## Installation

Prérequis : Python 3.11 ou supérieur ([python.org](https://www.python.org/downloads/)).

**Windows** : double-cliquez sur `Lancer Invest Decision.bat`.
**Mac** : double-cliquez sur `Lancer Invest Decision.command`.

La première fois, les dépendances s'installent dans le dossier `.venv` du projet (quelques minutes). L'application
s'ouvre ensuite dans sa propre fenêtre ; fermer la fenêtre l'arrête.

```bash
python lancer.py               # la même chose depuis un terminal
python lancer.py --raccourci   # Windows : icône sur le Bureau
python lancer.py --reseau      # accessible aussi depuis un téléphone du même Wi-Fi
```

Pour le développement :

```bash
python -m venv .venv
.venv\Scripts\activate          # Mac et Linux : source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Les cours viennent de Yahoo Finance et de Frankfurter, les comptes des sociétés américaines de la SEC, le régulateur
américain (`core/sec.py`). Tout fonctionne sans clé. Pour aller plus loin, copiez `.streamlit/secrets.toml.example` vers
`.streamlit/secrets.toml` et remplissez ce que vous voulez : votre e-mail de contact pour la SEC, une clé Tiingo ou
Twelve Data. Ce fichier reste sur votre ordinateur : il n'est jamais envoyé sur GitHub.

Les comptes sont enregistrés sur l'ordinateur (`data/users/`), ou dans PostgreSQL si `DATABASE_URL` est défini.

## Tests

```bash
python -m pytest -q tests
```

## Limites

Les résultats reposent sur des données historiques et
des hypothèses statistiques. Les simulations ne garantissent
pas les performances futures.

Cette application est destinée à un usage pédagogique.

## Références

- Markowitz, H. (1952). Portfolio Selection.
- Ledoit, O. et Wolf, M. (2004).
  Honey, I Shrunk the Sample Covariance Matrix.
- Memmel, C. (2003).
  Performance Hypothesis Testing with the Sharpe Ratio.
- DeMiguel, V., Garlappi, L. et Uppal, R. (2009).
  Optimal Versus Naive Diversification.

## Cadre académique

Projet réalisé dans le cadre du module de finance
quantitative avancée à l'EMSI, avec assistance d'outils
d'intelligence artificielle.
