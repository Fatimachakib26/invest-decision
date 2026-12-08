"""
Questionnaire de profil d'investisseur et calcul du profil.

Chaque réponse rapporte de 0 à 4 points ; le score total (sur 40) est ramené
sur 100. Seuils : < 40 → Conservateur ; 40 à 69 → Modéré ; ≥ 70 → Agressif.
Des règles de prudence peuvent ensuite PLAFONNER le profil (jamais le relever) :
  - horizon de moins de 3 ans → Conservateur au maximum ;
  - épargne de précaution de moins de 3 mois → Modéré au maximum ;
  - réaction « je vends tout » à une baisse de 20 % → Modéré au maximum ;
  - besoin probable de récupérer l'argent avant la fin → Modéré au maximum.
"""
from __future__ import annotations

from dataclasses import dataclass

# (clé, question, [(réponse, points), ...])
QUESTIONS = [
    ('age', 'Quel est votre âge ?',
     [('Moins de 30 ans', 4), ('30 à 44 ans', 3), ('45 à 59 ans', 2), ('60 ans ou plus', 0)]),
    ('liquidite', "Pourriez-vous avoir besoin de récupérer cet argent avant la fin de la durée prévue ?",
     [('Oui, probablement', 0), ("Peut-être, en cas d'imprévu", 2), ('Non, il peut rester investi', 4)]),
    ('horizon', 'Dans combien de temps aurez-vous besoin de cet argent ?',
     [('Moins de 3 ans', 0), ('3 à 5 ans', 1), ('5 à 10 ans', 3), ('Plus de 10 ans', 4)]),
    ('objectif', 'Quel est votre objectif principal ?',
     [('Protéger mon capital', 0), ('Obtenir un revenu régulier', 1), ('Faire croître mon épargne avec un risque modéré', 2), ('Maximiser la croissance à long terme', 4)]),
    ('revenus', 'Vos revenus sont-ils stables ?',
     [('Instables ou incertains', 0), ('Plutôt stables', 2), ('Très stables', 4)]),
    ('precaution', 'Combien de mois de dépenses avez-vous de côté (épargne de précaution) ?',
     [('Moins de 3 mois', 0), ('3 à 6 mois', 2), ('Plus de 6 mois', 4)]),
    ('part', 'Quelle part de votre patrimoine représente ce placement ?',
     [('Plus de la moitié', 0), ('Entre un quart et la moitié', 2), ("Moins d'un quart", 4)]),
    ('experience', 'Quelle est votre expérience des placements ?',
     [('Aucune', 0), ("Comptes d'épargne, OPCVM", 1), ('Actions de temps en temps', 3), ('Placements réguliers en bourse', 4)]),
    ('reaction', 'Votre placement baisse de 20 % en quelques mois. Que faites-vous ?',
     [('Je vends tout', 0), ('Je vends une partie', 1), ("J'attends que ça remonte", 3), ("J'en profite pour acheter plus", 4)]),
    ('perte', 'Quelle perte sur une année pourriez-vous supporter sans changer vos plans ?',
     [('5 % au maximum', 0), ("Jusqu'à 10 %", 1), ("Jusqu'à 20 %", 3), ('Plus de 20 %', 4)]),
]
MAX_POINTS = sum(max(p for _, p in opts) for _, _, opts in QUESTIONS)
ORDER = ["conservateur", "modere", "agressif"]


@dataclass(frozen=True)
class ProfileDef:
    cle: str
    nom: str
    description: str
    objectif: str
    vol_max: float                     # volatilité annuelle maximale visée
    perte_max: float                   # baisse maximale acceptable (indicative)
    bornes: dict                       # classe → (minimum, maximum)
    horizon_conseille: int             # années
    rendement_indicatif: str


PROFILES = {
    "conservateur": ProfileDef(
        "conservateur", "Conservateur",
        "Vous privilégiez la sécurité du capital. Vous acceptez un rendement modeste en échange de faibles "
        "variations : l'objectif est de battre l'inflation et le taux sans risque sans prendre de gros risques.",
        "Protéger le capital et obtenir un rendement légèrement supérieur à l'inflation.",
        0.07, 0.10, {"actions": (0.10, 0.30), "obligations": (0.30, 0.85), "or": (0.0, 0.15), "immobilier": (0.0, 0.05),
                    "monetaire": (0.0, 0.40)},
        3, "faible et stable"),
    "modere": ProfileDef(
        "modere", "Modéré (équilibré)",
        "Vous cherchez un équilibre entre sécurité et croissance. Vous acceptez des baisses temporaires "
        "pour un rendement supérieur à long terme.",
        "Faire croître l'épargne en limitant les fortes baisses.",
        0.12, 0.20, {"actions": (0.35, 0.65), "obligations": (0.25, 0.55), "or": (0.0, 0.15), "immobilier": (0.0, 0.10),
                    "monetaire": (0.0, 0.20)},
        5, "moyen"),
    "agressif": ProfileDef(
        "agressif", "Agressif (dynamique)",
        "Vous visez la croissance maximale à long terme et acceptez de fortes variations, y compris des "
        "baisses de 30 % ou plus pendant plusieurs mois.",
        "Maximiser la croissance du capital sur 10 ans ou plus.",
        0.20, 0.35, {"actions": (0.70, 1.00), "obligations": (0.0, 0.25), "or": (0.0, 0.10), "immobilier": (0.0, 0.10),
                    "monetaire": (0.0, 0.10)},
        8, "élevé mais irrégulier"),
}


@dataclass
class ProfileResult:
    score: float                 # sur 100
    points: int
    profil_brut: str             # d'après le seul score
    profil: str                  # après règles de prudence
    contributions: list          # (question, réponse, points, maximum)
    plafonds: list               # règles de prudence appliquées (texte)


def compute_profile(answers: dict[str, int]) -> ProfileResult:
    """`answers` : clé de question → indice de la réponse choisie."""
    missing = [q for q, *_ in QUESTIONS if q not in answers]
    if missing:
        raise ValueError(f"Questions sans réponse : {', '.join(missing)}.")
    contributions, points = [], 0
    for key, label, opts in QUESTIONS:
        idx = answers[key]
        if not 0 <= idx < len(opts):
            raise ValueError(f"Réponse invalide pour « {label} ».")
        p = opts[idx][1]
        points += p
        contributions.append((label, opts[idx][0], p, max(o[1] for o in opts)))
    score = 100 * points / MAX_POINTS
    brut = "conservateur" if score < 40 else "modere" if score < 70 else "agressif"
    rank, caps = ORDER.index(brut), []
    if answers["horizon"] == 0 and rank > 0:
        rank, caps = 0, caps + ["Horizon de moins de 3 ans : profil limité à Conservateur (pas le temps de "
                                "récupérer après une baisse)."]
    if answers["precaution"] == 0 and rank > 1:
        rank, caps = 1, caps + ["Épargne de précaution inférieure à 3 mois : profil limité à Modéré "
                                "(constituez d'abord une réserve)."]
    if answers["reaction"] == 0 and rank > 1:
        rank, caps = 1, caps + ["Vous vendriez tout après une baisse de 20 % : profil limité à Modéré "
                                "(un profil agressif connaît souvent de telles baisses)."]
    if answers.get("liquidite") == 0 and rank > 1:
        rank, caps = 1, caps + ["Vous aurez probablement besoin de récupérer cet argent avant la fin : profil "
                                "limité à Modéré (vous risqueriez de vendre au mauvais moment)."]
    return ProfileResult(score, points, brut, ORDER[rank], contributions, caps)


def horizon_answer(years: int) -> int:
    """Durée saisie (années) → réponse à la question « horizon »."""
    return 0 if years < 3 else 1 if years < 5 else 2 if years <= 10 else 3


# « Je ne sais pas » : explication simple + réponse PRUDENTE suggérée (l'utilisateur doit la valider)
DONT_KNOW = {
    "liquidite": ("Pensez aux dépenses prévues dans les prochaines années (voiture, mariage, études, logement). "
                  "Si l'une pourrait utiliser cet argent, répondez « Oui » ou « Peut-être ».", 0),
    "perte": ("Imaginez que vos 10 000 MAD affichent 8 000 MAD après un an. Si cela vous empêcherait de dormir ou "
              "vous ferait tout vendre, choisissez la réponse la plus basse.", 0),
    "reaction": ("La plupart des débutants vendent pendant une forte baisse, souvent au pire moment. En cas de "
                 "doute, la réponse prudente est « Je vends une partie ».", 1),
    "objectif": ("Si vous voulez surtout ne pas perdre d'argent, l'objectif est de protéger votre capital.", 0),
    "precaution": ("Additionnez l'argent disponible tout de suite (compte courant, livret) et divisez par vos "
                   "dépenses d'un mois.", 0),
    "revenus": ("Un salaire fixe en CDI est « très stable » ; des revenus qui changent beaucoup d'un mois à "
                "l'autre sont « instables ».", 0),
    "part": ("Comparez ce montant à tout ce que vous possédez en épargne (hors logement).", 0),
    "experience": ("Si vous n'avez jamais acheté d'actions ou de fonds, répondez « Aucune ».", 0),
    "age": ("Votre âge sert à estimer le temps dont vous disposez pour récupérer après une baisse.", None),
}


# Perte annuelle acceptable déclarée (question « perte »), par réponse
ACCEPTED_LOSS = [0.05, 0.10, 0.20, 0.30]
LIMITS = ("Ce profil est une **estimation** tirée de vos réponses, pas un diagnostic certain : une réponse peut "
          "être donnée au hasard, la situation change avec le temps, et personne ne sait vraiment comment il "
          "réagira à une forte baisse avant de l'avoir vécue. Le questionnaire ne connaît ni vos dettes, ni vos "
          "projets précis, ni votre fiscalité.")


def influence(result: ProfileResult) -> list[tuple[str, str, str]]:
    """(question, réponse, effet) : les réponses qui tirent le plus le profil vers la prudence ou le risque."""
    out = []
    for q, a, p, mx in result.contributions:
        share = p / mx
        if share <= 0.25:
            out.append((q, a, "pousse vers la prudence"))
        elif share >= 0.75:
            out.append((q, a, "pousse vers le risque"))
    return out


def coherence_alerts(answers: dict[str, int], profile_key: str, initial: float, horizon: int,
                     reserve: float | None = None, expenses: float | None = None, ccy: str = "") -> list[str]:
    """Incohérences entre le profil retenu, les montants et les réponses, en langage simple."""
    p = PROFILES[profile_key]
    alerts = []
    u = f" {ccy}" if ccy else ""
    accepted = ACCEPTED_LOSS[answers["perte"]]
    if p.perte_max > accepted + 1e-9:
        msg = (f"Vous avez dit supporter une perte de {accepted:.0%} sur un an, mais un profil {p.nom} peut "
               f"connaître des baisses de {p.perte_max:.0%}")
        if initial > 0:
            msg += (f" : sur {initial:,.0f}{u}, cela fait {initial * p.perte_max:,.0f}{u} au lieu de "
                    f"{initial * accepted:,.0f}{u}").replace(",", " ")
        alerts.append(msg + (". Même ce profil, le plus prudent, peut baisser davantage : gardez la part que vous ne "
                             "pouvez pas risquer sur un compte ou un placement sans risque." if profile_key == "conservateur"
                             else ". Revoyez votre réponse ou choisissez un profil plus prudent."))
    if expenses and expenses > 0 and reserve is not None and reserve < 3 * expenses:
        alerts.append(f"Votre réserve disponible ({reserve:,.0f}{u}) couvre moins de 3 mois de dépenses "
                      f"({3 * expenses:,.0f}{u}). Gardez d'abord cette épargne de précaution sur un compte "
                      "disponible, et n'investissez que le surplus.".replace(",", " "))
    elif answers.get("precaution") == 0:
        alerts.append("Vous avez moins de 3 mois de dépenses de côté : constituez d'abord cette réserve avant "
                      "d'investir en bourse.")
    if answers.get("part") == 0 and profile_key != "conservateur":
        alerts.append("Ce placement représente plus de la moitié de votre patrimoine : une forte baisse toucherait "
                      "l'essentiel de votre épargne. Envisagez un montant plus faible ou un profil plus prudent.")
    if horizon < p.horizon_conseille:
        alerts.append(f"Horizon de {horizon} an(s) court pour un profil {p.nom} (conseillé : {p.horizon_conseille} "
                      "ans ou plus) : allongez l'horizon ou choisissez un profil plus prudent.")
    return alerts
