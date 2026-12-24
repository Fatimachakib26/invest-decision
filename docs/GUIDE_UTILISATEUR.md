# Invest Décision : guide utilisateur

> Outil pédagogique. Il ne passe aucun ordre et ne promet aucun rendement.

## 1. Installer et lancer
1. Installez Python 3.11 ou plus récent : https://www.python.org/downloads/
2. Double-cliquez sur **Lancer Invest Decision.bat** (Windows) ou **Lancer Invest Decision.command** (Mac).
   La première fois, l'installation prend quelques minutes et demande Internet.
3. L'application s'ouvre dans sa propre fenêtre. Pour l'arrêter, fermez la fenêtre.

Icône sur le Bureau (Windows) : `python lancer.py --raccourci` dans un terminal ouvert sur le dossier du projet.
Sur un site en ligne (https), le navigateur propose aussi « Installer l'application » ou « Ajouter à l'écran d'accueil ».

## 2. Faire son plan (2 minutes, sans compte)
1. Cliquez sur **Commencer**.
2. Répondez aux 4 questions : le montant, la durée, la baisse que vous pouvez supporter, votre épargne de précaution.
   La flèche revient en arrière, la croix quitte.
3. Lisez le résultat : votre profil et la raison de ce profil, votre gain et votre rendement (ROI), ce qui se passe si ça va
   mal ou bien, où investir l'argent, et la pire baisse déjà vue.
4. **Oui, enregistrer mon plan** (l'application propose alors un compte) ou **Non, moins de risque**.

« Année par année », « Comment acheter ces placements ? » et « D'où viennent ces chiffres ? » sont sous le résultat.
Un mot souligné de points s'explique : passez la souris dessus, ou touchez-le sur un téléphone.

### Comment votre profil est choisi
C'est le plus élevé dont vous remplissez **toutes** les conditions.

| Profil | Baisse acceptée | Durée | Épargne de précaution |
|---|---|---|---|
| Prudent | 10 % | toutes | toutes les réponses |
| Modéré | 20 % ou plus | 3 ans ou plus | toutes les réponses |
| Équilibré | 20 % ou plus | 5 ans ou plus | oui, même si vous pourriez avoir besoin d'une partie de l'argent |
| Dynamique | 35 % | 8 ans ou plus | oui, et l'argent peut rester investi |

## 3. Le menu
- **Accueil** : la valeur du plan, le prochain versement et ce qu'il y a à faire.
- **Mon plan** : votre résultat, et vos réponses à modifier.
- **Placements** : ce que contient chaque placement et son risque. « Voir » ouvre son évolution et l'ajoute aux favoris.
- **Plus** : les outils ci-dessous. Aucun n'est nécessaire pour faire un plan.
- **Votre prénom** (ou « Se connecter ») : alertes par e-mail, mot de passe, code de secours, vos données, données fictives, déconnexion.

## 4. Plus d'outils
- **Et si… ?** : un autre montant, une autre durée ou un autre risque, avec le même calcul que « Mon plan ». Toutes les
  hypothèses sont dans « Tous les réglages ».
- **Comparer** : deux à quatre placements côte à côte.
- **Mes achats** : notez ce que vous avez vraiment acheté ; l'application calcule votre rendement.
- **Mes plans** : changer un versement ou une durée, télécharger la fiche, supprimer un plan.
- **La bourse aujourd'hui** : le rendement de chaque placement, de une semaine à cinq ans.
- **Les mots expliqués** : une phrase et un exemple pour chaque mot. **Actualités** : la presse économique en français.
- **Espace expert** : plan avec tous les réglages, « Ce placement est-il pour moi ? », recherche et ajout de cours
  (`date;prix`) ou d'OPCVM, tableau de bord complet, et le laboratoire Markowitz (frontière efficiente, test sur le passé,
  risques, indicateurs). Chaque page commence par une explication simple.
  « Une entreprise à la loupe » montre les comptes officiels d'une société, avec le lien vers le rapport de chaque chiffre.

## 5. Lire les résultats
- **Rendement (ROI)** : le gain divisé par le capital investi. 20 % sur 10 000 MAD, c'est 2 000 MAD de gain.
- « Si ça se passe mal » arrive 1 fois sur 10 dans nos calculs. Ce n'est **pas** une perte maximale.
- La pire baisse passée n'est **pas** un plafond : l'avenir peut faire pire.
- La qualité des données (0–100) décrit l'historique, les trous et la fraîcheur : ce n'est pas une note du placement.
- « Demandez à votre banque » : ces placements sont cotés à l'étranger. Seule votre banque peut dire si vous pouvez les acheter.

## 6. Questions fréquentes
- **Mot de passe oublié** : à la création du compte, l'application donne un **code de secours**. Gardez-le : dans
  « Mot de passe oublié ? », il permet de choisir un nouveau mot de passe. Il sert une seule fois, puis un nouveau code
  s'affiche. Sans code, le compte ne peut pas être retrouvé. Pour en créer un : votre prénom → Code de secours.
- **Les cours ne se chargent pas** : vérifiez Internet puis « Réessayer », ou activez « Utiliser des données fictives » dans Mon compte.
- **Mes comptes et mes plans** : ils sont enregistrés sur votre ordinateur, dans le dossier `data/users`.
- **L'application ne s'ouvre pas** : la cause est écrite dans `data/run/app.log`.
- **Chrome traduit la page** : désactivez la traduction automatique pour ce site.
- **Tests** : `python -m pytest -q tests`.
