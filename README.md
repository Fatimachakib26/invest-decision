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

- Détermination du profil investisseur.
- Analyse des données financières.
- Optimisation de portefeuille.
- Calcul des indicateurs de performance et de risque.
- Construction de la frontière efficiente.
- Comparaison des stratégies d'investissement.
- Simulation et suivi de portefeuille.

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
| app.py | Point d'entrée de l'application |
| config.py | Paramètres de configuration |
| core/ | Calculs financiers et optimisation |
| backend/ | Gestion des données et des comptes |
| components/ | Composants de l'interface |
| views/ | Pages de l'application |
| assets/ | Ressources graphiques |
| tests/ | Tests automatisés |
| docs/ | Documentation |

## Installation

Prérequis : Python 3.10 ou supérieur.

```bash
pip install -r requirements.txt
streamlit run app.py
```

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
