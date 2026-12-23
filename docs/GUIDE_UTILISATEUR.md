# Invest Décision : guide utilisateur

> Outil pédagogique. Il ne passe aucun ordre et ne promet aucun rendement.

## 1. Installer et lancer (Mac, VS Code)
1. Décompressez le ZIP, puis ouvrez le dossier `QuantInvest_Pro` dans VS Code (Fichier → Ouvrir le dossier).
2. Ouvrez un terminal (Terminal → Nouveau terminal), puis tapez :
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   streamlit run app.py
   ```
3. Le navigateur s'ouvre sur http://localhost:8501. Pour arrêter : `Ctrl + C` dans le terminal.
4. Les fois suivantes : `source .venv/bin/activate` puis `streamlit run app.py`.

Sous Windows, remplacez `source .venv/bin/activate` par `.venv\Scripts\activate`.

## 2. Faire son plan (2 minutes, sans compte)
1. Cliquez sur **Commencer**.
2. Répondez aux 8 questions : un clic sur une réponse passe à la suivante. La flèche permet de revenir.
3. Lisez le résultat : trois issues possibles, la répartition, le risque à accepter.
4. **Oui, enregistrer mon plan** (l'application propose alors un compte) ou **Non, moins de risque**.

Si vous n'acceptez aucune baisse, l'application répond que la bourse ne convient pas à ce projet.

## 3. Les quatre entrées
- **Accueil** : la valeur estimée du plan, le prochain versement et ce qu'il y a à faire.
- **Mon plan** : vos réponses et votre résultat.
- **Placements** : ce que contient chaque placement, son risque, son évolution. L'étoile l'ajoute aux favoris.
- **Mon compte** : alertes par e-mail, mot de passe, téléchargement ou suppression de vos données, données fictives.

## 4. Plus d'outils
- **Modifier et suivre mes plans** : changer un versement ou une durée, voir l'écart à la répartition, supprimer un plan.
- **Noter mes achats réels** : ce que vous avez vraiment acheté, avec gain ou perte ; import d'un fichier possible.
- **Simulateur** : chaque hypothèse modifiable ; vos dernières simulations sont conservées avec un compte.
- **Analyse détaillée** : les mêmes calculs que « Mon plan », avec tous les réglages.
- **Recherche avancée** : filtres, import de cours vérifiés (`date;prix`) et de catalogues d'OPCVM.
- **Comparer**, **Synthèse**, **Marchés**, **Actualités**, **Glossaire**, **Méthode**, **Présentation**.

## 5. Lire les résultats
- « Dans 10 % des simulations » n'est **pas** une perte maximale.
- « Pire baisse historique » n'est **pas** un plafond.
- La qualité des données (0–100) décrit l'historique, les trous et la fraîcheur : ce n'est pas une note du placement.
- Un statut « Simulation — accès non confirmé » ou « À vérifier » signifie qu'il faut confirmer auprès d'une banque que vous pouvez acheter ce placement.

## 6. Questions fréquentes
- **Les cours ne se chargent pas** : vérifiez Internet puis « Réessayer », ou activez « Utiliser des données fictives » dans Mon compte.
- **Chrome traduit la page** : désactivez la traduction automatique pour ce site.
- **Tests** : `python -m pytest -q tests`.
