"""Glossaire des termes financiers, en mots simples."""
GLOSSARY = [
    ('Action',
     "Part du capital d'une entreprise. Sa valeur monte et baisse avec les résultats et le marché."),
    ('Obligation',
     "Prêt à un État ou une entreprise, qui verse des intérêts. Moins risquée qu'une action."),
    ('ETF (fonds indiciel)',
     'Fonds coté en bourse qui achète tout un panier de titres (par exemple les 500 plus grandes entreprises américaines) : diversification en un seul achat.'),
    ('Diversification',
     "Répartir son argent entre des actifs différents pour qu'une mauvaise nouvelle n'ait pas trop d'effet sur l'ensemble."),
    ('Rendement',
     'Gain ou perte sur une période, en pourcentage du montant investi.'),
    ('Risque',
     "Possibilité que la valeur de votre placement baisse, parfois fortement, avant de remonter (ou non). "
     "Plus on cherche de rendement, plus le risque est élevé."),
    ('Scénario',
     "Un avenir possible parmi d'autres, calculé à partir d'hypothèses. Ce n'est jamais une promesse."),
    ('Volatilité',
     "Ampleur habituelle des variations d'un placement sur un an. Plus elle est haute, plus la valeur peut monter ou baisser fortement."),
    ('Baisse maximale (drawdown)',
     'Plus forte chute entre un sommet et le creux suivant.'),
    ('Ratio de Sharpe',
     'Rendement obtenu au-delà du taux sans risque, divisé par la volatilité : le rendement par unité de risque.'),
    ('Taux sans risque',
     "Rendement d'un placement presque sans risque. Au Maroc, on utilise le taux directeur de Bank Al-Maghrib (2,25 %)."),
    ('Inflation',
     "Hausse générale des prix : elle réduit le pouvoir d'achat de l'argent qui dort."),
    ('Risque de change',
     "Variation de la valeur d'un placement en devise étrangère quand le cours de cette devise change par rapport au dirham."),
    ('Frais de courtage',
     'Commission payée à la banque ou au courtier à chaque achat ou vente.'),
    ('Rééquilibrage',
     'Revenir à la répartition choisie en vendant ce qui a trop monté et en achetant ce qui a baissé.'),
    ('Horizon de placement',
     "Durée pendant laquelle vous pouvez laisser l'argent investi."),
    ('Épargne de précaution',
     'Réserve disponible immédiatement (3 à 6 mois de dépenses) pour les imprévus, à ne pas investir en bourse.'),
    ('PER',
     "Prix de l'action divisé par le bénéfice par action : combien d'années de bénéfices on paie. Un PER élevé signifie une action chère ou une forte croissance attendue."),
    ('Monte-Carlo',
     "Méthode qui simule des milliers d'avenirs possibles au hasard pour obtenir une fourchette de résultats, pas une promesse."),
    ('VaR (valeur à risque)',
     "Perte qui n'est dépassée que dans 5 % des cas sur une période donnée."),
    ('Markowitz',
     "Méthode (1952) qui cherche la meilleure combinaison d'actifs pour un niveau de risque donné, en tenant compte de leurs liens (corrélations)."),
]


def define(term: str) -> str:
    """Définition d'un terme (recherche sans tenir compte des majuscules ni de la parenthèse)."""
    t = term.lower()
    for name, text in GLOSSARY:
        if name.lower() == t or name.lower().split(" (")[0] == t:
            return text
    raise KeyError(term)
