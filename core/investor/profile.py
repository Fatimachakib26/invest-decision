"""
Questionnaire d'évaluation du profil d'investisseur et calcul du profil.

Six questions, chacune notée de 1 à 4 points : le total va de 6 à 24 points.
  6 à 10  → Prudent / Conservateur
  11 à 15 → Modéré
  16 à 20 → Équilibré
  21 à 24 → Dynamique / Agressif
Des règles de prudence peuvent ensuite PLAFONNER le profil (jamais le relever) :
  - horizon de moins de 2 ans → Prudent au maximum ;
  - aucune perte acceptée (0 %) → Prudent au maximum ;
  - réaction « je vends tout » à une baisse de 15 % → Modéré au maximum.
"""
from __future__ import annotations

from dataclasses import dataclass

# (clé, question, [(réponse, points), ...])
QUESTIONS = [
    ('horizon', 'Quel est votre horizon de placement (durée avant de récupérer votre argent) ?',
     [('Moins de 2 ans', 1), ('Entre 2 et 5 ans', 2), ('Entre 5 et 10 ans', 3), ('Plus de 10 ans', 4)]),
    ('objectif', 'Quel est votre objectif principal pour ce placement ?',
     [('Préserver mon capital avant tout, même si le rendement est faible', 1),
      ('Générer un revenu régulier avec de faibles variations', 2),
      ('Obtenir un équilibre entre sécurité et croissance du capital', 3),
      ('Maximiser la croissance à long terme, quitte à subir de fortes fluctuations', 4)]),
    ('connaissance', 'Quelle est votre connaissance des marchés financiers (actions, obligations, OPCVM/ETF) ?',
     [('Aucune ou très limitée', 1),
      ('Basique : je comprends les principes généraux sans gérer d\'actifs complexes', 2),
      ('Bonne : je connais le fonctionnement des marchés et le lien entre risque et rendement', 3),
      ('Avancée : j\'investis régulièrement et maîtrise différents produits financiers', 4)]),
    ('part', 'Quelle part de votre épargne totale ce placement représente-t-il ?',
     [("Plus de 75 % (c'est l'essentiel de mes économies)", 1), ('Entre 50 % et 75 %', 2),
      ('Entre 25 % et 50 %', 3), ("Moins de 25 % (je dispose d'une épargne de précaution solide à côté)", 4)]),
    ('reaction', 'Si votre portefeuille perdait 15 % de sa valeur en quelques mois suite à une baisse des marchés, '
                 'que feriez-vous ?',
     [('Je vends tout immédiatement pour limiter les pertes', 1), ('Je vends une partie pour sécuriser le reste', 2),
      ("J'attends patiemment que les marchés remontent", 3), ("J'en profite pour investir davantage à prix réduit", 4)]),
    ('perte', "Quelle perte annuelle maximale êtes-vous prêt(e) à accepter en échange d'un potentiel de gain plus "
              "élevé ?",
     [("0 % : je n'accepte aucune perte en capital", 1), ("Jusqu'à 5 %", 2), ("Jusqu'à 15 %", 3),
      ('Plus de 20 %', 4)]),
]
MIN_POINTS = sum(min(p for _, p in opts) for _, _, opts in QUESTIONS)   # 6
MAX_POINTS = sum(max(p for _, p in opts) for _, _, opts in QUESTIONS)   # 24
ORDER = ["conservateur", "modere", "equilibre", "agressif"]
# Score minimal (en points) de chaque profil
THRESHOLDS = {"conservateur": 6, "modere": 11, "equilibre": 16, "agressif": 21}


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
    points: str = ""                   # plage de points du questionnaire


PROFILES = {
    "conservateur": ProfileDef(
        "conservateur", "Prudent / Conservateur",
        "Priorité absolue à la sécurité du capital et à la liquidité. Répartition orientée vers les supports sans "
        "risque ou à faible volatilité (dépôts à terme, fonds monétaires, obligations à court terme).",
        "Protéger le capital et rester disponible.",
        0.05, 0.08, {"actions": (0.0, 0.15), "obligations": (0.30, 0.85), "or": (0.0, 0.10), "immobilier": (0.0, 0.05),
                    "monetaire": (0.0, 0.60)},
        2, "faible et stable", "6 à 10 points"),
    "modere": ProfileDef(
        "modere", "Modéré",
        "Recherche d'un rendement légèrement supérieur à l'inflation avec une prise de risque limitée. Majorité "
        "d'actifs sécurisés (obligations, monétaire), complétée par une petite poche d'actions (15 % à 30 %).",
        "Battre l'inflation en limitant les variations.",
        0.08, 0.12, {"actions": (0.15, 0.30), "obligations": (0.40, 0.80), "or": (0.0, 0.15), "immobilier": (0.0, 0.05),
                    "monetaire": (0.0, 0.40)},
        3, "modéré", "11 à 15 points"),
    "equilibre": ProfileDef(
        "equilibre", "Équilibré",
        "Acceptation des fluctuations à moyen terme pour dynamiser l'épargne. Répartition généralement partagée "
        "autour de 50 % d'actifs sécurisés ou obligataires et 50 % d'actions ou de fonds diversifiés.",
        "Faire croître l'épargne en limitant les fortes baisses.",
        0.12, 0.20, {"actions": (0.40, 0.60), "obligations": (0.30, 0.55), "or": (0.0, 0.15), "immobilier": (0.0, 0.10),
                    "monetaire": (0.0, 0.20)},
        5, "moyen", "16 à 20 points"),
    "agressif": ProfileDef(
        "agressif", "Dynamique / Agressif",
        "Forte tolérance à la volatilité et horizon long. Portefeuille majoritairement investi en actions, ETF, "
        "immobilier coté ou actifs plus risqués pour viser une performance élevée.",
        "Maximiser la croissance du capital sur 10 ans ou plus.",
        0.20, 0.35, {"actions": (0.70, 1.00), "obligations": (0.0, 0.25), "or": (0.0, 0.10), "immobilier": (0.0, 0.10),
                    "monetaire": (0.0, 0.10)},
        8, "élevé mais irrégulier", "21 à 24 points"),
}


@dataclass
class ProfileResult:
    score: float                 # total des points (de 6 à 24)
    points: int
    profil_brut: str             # d'après le seul score
    profil: str                  # après règles de prudence
    contributions: list          # (question, réponse, points, maximum)
    plafonds: list               # règles de prudence appliquées (texte)


def profile_from_points(points: int) -> str:
    """Profil correspondant à un total de points (6 à 24)."""
    return next(k for k in reversed(ORDER) if points >= THRESHOLDS[k])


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
    brut = profile_from_points(points)
    rank, caps = ORDER.index(brut), []
    if answers["horizon"] == 0 and rank > 0:
        rank, caps = 0, caps + ["Horizon de moins de 2 ans : profil limité à Prudent (pas le temps de récupérer "
                                "après une baisse)."]
    if answers["perte"] == 0 and rank > 0:
        rank, caps = 0, caps + ["Vous n'acceptez aucune perte en capital : profil limité à Prudent (tout placement "
                                "en bourse peut baisser)."]
    if answers["reaction"] == 0 and rank > 1:
        rank, caps = 1, caps + ["Vous vendriez tout après une baisse de 15 % : profil limité à Modéré (vendre pendant "
                                "une baisse transforme une perte temporaire en perte définitive)."]
    return ProfileResult(float(points), points, brut, ORDER[rank], contributions, caps)


def horizon_answer(years: int) -> int:
    """Durée saisie (années) → réponse à la question « horizon »."""
    return 0 if years < 2 else 1 if years < 5 else 2 if years <= 10 else 3


# « Je ne sais pas » : explication simple + réponse PRUDENTE suggérée (l'utilisateur doit la valider)
DONT_KNOW = {
    "objectif": ("Si vous voulez surtout ne pas perdre d'argent, l'objectif est de préserver votre capital.", 0),
    "connaissance": ("Si vous n'avez jamais acheté d'actions, d'obligations ou de fonds (OPCVM, ETF), répondez "
                     "« Aucune ou très limitée ».", 0),
    "part": ("Comparez ce montant à toute votre épargne (hors logement). S'il en représente l'essentiel, choisissez "
             "la première réponse.", 0),
    "reaction": ("La plupart des débutants vendent pendant une forte baisse, souvent au pire moment. En cas de "
                 "doute, la réponse prudente est « Je vends une partie ».", 1),
    "perte": ("Imaginez que vos 10 000 MAD affichent 8 500 MAD après un an. Si cela vous empêcherait de dormir ou "
              "vous ferait tout vendre, choisissez une réponse basse.", 1),
}


# Perte annuelle acceptable déclarée (question « perte »), par réponse
ACCEPTED_LOSS = [0.0, 0.05, 0.15, 0.30]
LIMITS = ("Ce profil est une **estimation** tirée de vos réponses, pas un diagnostic certain : une réponse peut "
          "être donnée au hasard, la situation change avec le temps, et personne ne sait vraiment comment il "
          "réagira à une forte baisse avant de l'avoir vécue. Le questionnaire ne connaît ni vos dettes, ni vos "
          "projets précis, ni votre fiscalité. **Au Maroc**, pour ouvrir un compte-titres ou souscrire à des OPCVM "
          "(auprès d'une société de bourse ou d'une banque), vous devrez remplir le questionnaire réglementaire "
          "client prévu par l'AMMC (loi 43-05) : situation financière, connaissances et origine des fonds.")


def influence(result: ProfileResult) -> list[tuple[str, str, str]]:
    """(question, réponse, effet) : les réponses qui tirent le plus le profil vers la prudence ou le risque."""
    out = []
    for q, a, p, mx in result.contributions:
        if p <= 1:
            out.append((q, a, "pousse vers la prudence"))
        elif p >= mx:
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
        msg = (f"Vous avez dit accepter une perte de {accepted:.0%} sur un an, mais un profil {p.nom} peut "
               f"connaître des baisses de {p.perte_max:.0%}")
        if initial > 0:
            msg += (f" : sur {initial:,.0f}{u}, cela fait {initial * p.perte_max:,.0f}{u} au lieu de "
                    f"{initial * accepted:,.0f}{u}").replace(",", " ")
        alerts.append(msg + (". Même ce profil, le plus prudent, peut baisser : gardez la part que vous ne pouvez pas "
                             "risquer sur un compte ou un dépôt sans risque." if profile_key == "conservateur"
                             else ". Revoyez votre réponse ou choisissez un profil plus prudent."))
    if expenses and expenses > 0 and reserve is not None and reserve < 3 * expenses:
        alerts.append(f"Votre réserve disponible ({reserve:,.0f}{u}) couvre moins de 3 mois de dépenses "
                      f"({3 * expenses:,.0f}{u}). Gardez d'abord cette épargne de précaution sur un compte "
                      "disponible, et n'investissez que le surplus.".replace(",", " "))
    if answers.get("part") == 0 and profile_key != "conservateur":
        alerts.append("Ce placement représente plus de 75 % de votre épargne : une forte baisse toucherait "
                      "l'essentiel de vos économies. Envisagez un montant plus faible ou un profil plus prudent.")
    if horizon < p.horizon_conseille:
        alerts.append(f"Horizon de {horizon} an(s) court pour un profil {p.nom} (conseillé : {p.horizon_conseille} "
                      "ans ou plus) : allongez l'horizon ou choisissez un profil plus prudent.")
    return alerts
