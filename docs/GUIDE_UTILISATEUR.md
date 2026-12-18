# QuantInvest Pro : guide utilisateur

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

## 2. Se connecter
- **Créer un compte** : votre plan, votre portefeuille et votre liste de surveillance sont enregistrés (base locale `data/users/accounts.db`).
- **Continuer sans compte** : rien n'est conservé après la fermeture.
- **Mode démo** : données fictives, idéal pour une présentation sans Internet.

## 3. Construire mon plan (4 étapes)
| Étape | Ce que vous faites | Ce que l'application vérifie |
|---|---|---|
| 1. Ma situation et mon objectif | Marché (Maroc ou international), revenus, charges, réserve, objectif, puis le questionnaire (6 questions) | Capacité financière et tolérance au risque : le profil retenu est le plus prudent des deux |
| 2. Mes possibilités | Montants, horizon, choix des actions | Épargne de précaution, cohérence montant / horizon |
| 3. Comparer et simuler | Stratégies testées sur le passé, résultats, risques, plan d'achat | Compatibilité : *compatible*, *à adapter*, *incompatible* ou *non vérifiable* |
| 4. Ma décision | Confirmations, fiche de décision (HTML à imprimer en PDF), enregistrement | Aucune recommandation forcée si rien n'est compatible |

Cliquez sur une étape de la barre de progression pour y revenir. Si vous modifiez une réponse, les résultats qui en dépendent sont recalculés.

## 4. Les autres pages
- **Tableau de bord** : votre plan en chiffres et les décisions à examiner (avec faits, options et conséquences).
- **Placements** : recherche, filtres, fiche détaillée, liste de surveillance, import de cours vérifiés (ex. export de la Bourse de Casablanca, colonnes `date;prix`) et de catalogues d'OPCVM (modèle téléchargeable ; source et date de vérification obligatoires).
- **Marchés**, **Actualités** : cours et nouvelles Yahoo Finance.
- **Portefeuille réel** : saisissez ou importez vos opérations ; l'application calcule positions, coût moyen, plus-values, performance (TWR et XIRR) et propose un rééquilibrage (sans vente par défaut).
- **Mes plans** : versions successives de vos plans, mise à jour du versement ou de l'horizon.
- **Simulateur** : changez chaque hypothèse (rendement, volatilité, inflation, frais, retraits) et voyez l'effet.
- **Glossaire**, **Nos calculs**, **Présentation** : explications des méthodes et limites.

## 5. Lire les résultats
- « Dans 10 % des simulations » n'est **pas** une perte maximale.
- « Pire baisse historique » n'est **pas** un plafond.
- La qualité des données (0–100) décrit l'historique, les trous et la fraîcheur : ce n'est pas une note du placement.
- Un statut « Simulation — accès non confirmé » ou « À vérifier » signifie qu'il faut confirmer auprès d'une banque que vous pouvez acheter ce placement.

## 6. Questions fréquentes
- **Les cours ne se chargent pas** : vérifiez Internet puis « Réessayer », ou utilisez le mode démo.
- **Chrome traduit la page** : désactivez la traduction automatique pour ce site.
- **Tests** : `python -m pytest -q tests`.
