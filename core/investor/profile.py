"""
Questionnaire du profil d'investisseur (réponses A, B ou C) et calcul du profil.

Quatre écrans au plus : le montant, puis les trois questions ci-dessous.
Le bon profil est le plus élevé dont la personne remplit TOUTES les conditions, telles que définies dans PROFILES :
  - la baisse acceptée (10 %, 20 %, 35 %) couvre la baisse possible du profil ;
  - la durée atteint le nombre d'années conseillé pour le profil (2, 3, 5 ou 8 ans) ;
  - l'épargne de précaution le permet : sans elle, Modéré au maximum ; si une partie de l'argent peut devenir
    nécessaire, Équilibré au maximum.
Chaque réponse donne donc un profil maximal, et la plus prudente décide. Rien n'est réparti pour « varier » les titres.
"""
from __future__ import annotations

from dataclasses import dataclass

LETTERS = "ABCD"
# (clé, question, réponses de la plus prudente à la plus favorable). La durée est saisie en années : voir horizon_answer
QUESTIONS = [
    ("horizon", "Dans combien d'années aurez-vous besoin de cet argent ?",
     ["Moins de 3 ans", "3 ou 4 ans", "5 à 7 ans", "8 ans ou plus"]),
    ("compromis", "Quelle baisse pouvez-vous supporter sans vendre ?",
     ["Je veux surtout protéger mon capital", "J'accepte des hauts et des bas pour un meilleur rendement",
      "J'accepte de fortes baisses pour viser le rendement le plus élevé"]),
    ("capacite", "Avez-vous une épargne de précaution à côté ?",
     ["Pas encore", "Oui, mais je pourrais avoir besoin d'une partie de l'argent placé",
      "Oui, et l'argent placé peut rester investi"]),
]
ORDER = ["conservateur", "modere", "equilibre", "agressif"]
BY_LETTER = {"A": "conservateur", "B": "equilibre", "C": "agressif"}
# Baisse maximale acceptée, déclarée à la question « compromis » (affichée dans chaque réponse) : elle donne le profil
ACCEPTED_LOSS = [0.10, 0.20, 0.35]


def accepted_loss(answers: dict | None) -> float | None:
    """Baisse acceptée (fraction positive), ou None si la question n'a pas de réponse."""
    i = (answers or {}).get("compromis")
    return None if i is None else ACCEPTED_LOSS[i]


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
    regle: str = ""                    # lecture du questionnaire


PROFILES = {
    "conservateur": ProfileDef(
        "conservateur", "Prudent / Conservateur",
        "Priorité absolue à la sécurité du capital et à la liquidité. Répartition orientée vers les supports sans "
        "risque ou à faible volatilité (dépôts à terme, fonds monétaires, obligations à court terme).",
        "Protéger le capital et rester disponible.",
        0.05, 0.08, {"actions": (0.0, 0.15), "obligations": (0.30, 0.85), "or": (0.0, 0.10), "immobilier": (0.0, 0.05),
                    "monetaire": (0.0, 0.60)},
        2, "faible et stable", "baisse de 10 % au plus"),
    "modere": ProfileDef(
        "modere", "Modéré",
        "Recherche d'un rendement légèrement supérieur à l'inflation avec une prise de risque limitée. Majorité "
        "d'actifs sécurisés (obligations, monétaire), complétée par une petite poche d'actions (15 % à 30 %).",
        "Battre l'inflation en limitant les variations.",
        0.08, 0.12, {"actions": (0.15, 0.30), "obligations": (0.40, 0.80), "or": (0.0, 0.15), "immobilier": (0.0, 0.05),
                    "monetaire": (0.0, 0.40)},
        3, "modéré", "baisse de 20 % au plus, et 3 ou 4 ans devant soi ou pas d'épargne de précaution"),
    "equilibre": ProfileDef(
        "equilibre", "Équilibré",
        "Acceptation des fluctuations à moyen terme pour dynamiser l'épargne. Répartition généralement partagée "
        "autour de 50 % d'actifs sécurisés ou obligataires et 50 % d'actions ou de fonds diversifiés.",
        "Faire croître l'épargne en limitant les fortes baisses.",
        0.12, 0.20, {"actions": (0.40, 0.60), "obligations": (0.30, 0.55), "or": (0.0, 0.15), "immobilier": (0.0, 0.10),
                    "monetaire": (0.0, 0.20)},
        5, "moyen", "baisse de 20 % au plus"),
    "agressif": ProfileDef(
        "agressif", "Dynamique / Agressif",
        "Forte tolérance à la volatilité et horizon long. Portefeuille majoritairement investi en actions, ETF, "
        "immobilier coté ou actifs plus risqués pour viser une performance élevée.",
        "Maximiser la croissance du capital sur 10 ans ou plus.",
        0.20, 0.35, {"actions": (0.70, 1.00), "obligations": (0.0, 0.25), "or": (0.0, 0.10), "immobilier": (0.0, 0.10),
                    "monetaire": (0.0, 0.10)},
        8, "élevé mais irrégulier", "baisse de 35 % au plus"),
}


@dataclass
class ProfileResult:
    lettre: str                  # réponse à la question sur la baisse acceptée
    profil_brut: str             # d'après la seule baisse acceptée
    profil: str                  # après règles de prudence
    contributions: list          # (question, réponse, lettre)
    plafonds: list               # règles de prudence appliquées (texte)

    @property
    def detail(self) -> str:
        return f"baisse acceptée de {ACCEPTED_LOSS[LETTERS.index(self.lettre)] * 100:.0f} %"


# Conditions non remplies : (question, réponse, profil maximal, explication)
RULES = [
    ("horizon", 0, "conservateur", "Vous aurez besoin de cet argent dans moins de 3 ans : il n'aurait pas le temps de "
                                   "remonter après une baisse."),
    ("horizon", 1, "modere", "Vous aurez besoin de cet argent dans moins de 5 ans : c'est trop court pour un profil "
                             "Équilibré."),
    ("horizon", 2, "equilibre", "Vous aurez besoin de cet argent dans moins de 8 ans : c'est trop court pour un profil "
                                "Dynamique."),
    ("capacite", 0, "modere", "Vous n'avez pas encore d'épargne de précaution : un imprévu pourrait vous obliger à vendre "
                              "au mauvais moment."),
    ("capacite", 1, "equilibre", "Vous pourriez avoir besoin d'une partie de cet argent : il faudrait peut-être vendre "
                                 "pendant une baisse."),
]


def compute_profile(answers: dict[str, int]) -> ProfileResult:
    """`answers` : clé de question → indice de la réponse choisie (0 = A, la plus prudente)."""
    missing = [q for q, *_ in QUESTIONS if q not in answers]
    if missing:
        raise ValueError(f"Questions sans réponse : {', '.join(missing)}.")
    contributions = []
    for key, label, opts in QUESTIONS:
        idx = answers[key]
        if not 0 <= idx < len(opts):
            raise ValueError(f"Réponse invalide pour « {label} ».")
        contributions.append((label, opts[idx], LETTERS[idx]))
    letter = LETTERS[answers["compromis"]]
    brut = BY_LETTER[letter]
    applied = [(limit, text) for key, idx, limit, text in RULES
               if answers[key] == idx and ORDER.index(limit) < ORDER.index(brut)]
    retained = min([brut, *(limit for limit, _ in applied)], key=ORDER.index)
    return ProfileResult(letter, brut, retained, contributions, [text for _, text in applied])


def horizon_answer(years: int) -> int:
    """Durée saisie (années) → réponse à la question « horizon » : le profil le plus élevé dont la durée conseillée est atteinte."""
    return max(sum(years >= PROFILES[k].horizon_conseille for k in ORDER) - 1, 0)


# « Je ne sais pas » : explication simple + réponse PRUDENTE suggérée (l'utilisateur doit la valider)
DONT_KNOW = {
    "compromis": ("Imaginez que vos 10 000 MAD affichent 8 000 MAD après un an. Si cela vous empêcherait de dormir ou "
                  "vous ferait tout vendre, choisissez la première réponse.", 0),
    "capacite": ("L'épargne de précaution couvre 3 à 6 mois de dépenses et reste disponible sur un compte. Si vous "
                 "n'êtes pas certain de l'avoir, répondez « Pas encore ».", 0),
}


ANSWERS_VERSION = 3               # 3 : le montant et trois questions A/B/C (2 : sept questions)
KEPT = ("market", "currency", "residence", "initial", "monthly", "horizon")


def upgrade_answers(saved: dict) -> dict:
    """Brouillon de l'ancien questionnaire : les questions ont changé, seuls les montants et la durée sont repris."""
    if saved.get("version_reponses") == ANSWERS_VERSION:
        return saved
    return {"step": 0, "reached": 0, **{k: saved[k] for k in (*KEPT, "sauve_le") if k in saved}}


LIMITS = ("Ce profil est une **estimation** tirée de vos réponses, pas un diagnostic certain : une réponse peut "
          "être donnée au hasard, la situation change avec le temps, et personne ne sait vraiment comment il "
          "réagira à une forte baisse avant de l'avoir vécue. Le questionnaire ne connaît ni vos dettes, ni vos "
          "projets précis, ni votre fiscalité. **Au Maroc**, pour ouvrir un compte-titres ou souscrire à des OPCVM "
          "(auprès d'une société de bourse ou d'une banque), vous devrez remplir le questionnaire réglementaire "
          "client prévu par l'AMMC (loi 43-05) : situation financière, connaissances et origine des fonds.")


def influence(result: ProfileResult) -> list[tuple[str, str, str]]:
    """(question, réponse, effet) : la baisse acceptée, puis les réponses qui limitent le profil."""
    keys = [k for k, *_ in QUESTIONS]
    out = []
    for key, (question, answer, letter) in zip(keys, result.contributions):
        limits = [limit for k, idx, limit, _ in RULES if k == key and idx == LETTERS.index(letter)]
        if key == "compromis":
            out.insert(0, (question, answer, f"permet le profil {PROFILES[result.profil_brut].nom}"))
        elif limits and ORDER.index(limits[0]) < ORDER.index(result.profil_brut):
            out.append((question, answer, f"limite le profil à {PROFILES[limits[0]].nom}"))
    return out


def coherence_alerts(answers: dict[str, int], profile_key: str, initial: float, horizon: int,
                     reserve: float | None = None, expenses: float | None = None, ccy: str = "") -> list[str]:
    """Incohérences entre le profil retenu, les montants et les réponses, en langage simple."""
    p = PROFILES[profile_key]
    alerts = []
    u = f" {ccy}" if ccy else ""
    accepted = accepted_loss(answers)
    if accepted is not None and p.perte_max > accepted + 1e-9:
        msg = (f"Vous avez dit accepter une baisse de {accepted:.0%}, mais un profil {p.nom} peut "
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
    if horizon < p.horizon_conseille:
        alerts.append(f"Horizon de {horizon} an(s) court pour un profil {p.nom} (conseillé : {p.horizon_conseille} "
                      "ans ou plus) : allongez l'horizon ou choisissez un profil plus prudent.")
    return alerts
