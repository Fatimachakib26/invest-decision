"""
Questionnaire d'évaluation du profil d'investisseur (7 questions, réponses A, B ou C) et calcul du profil.

Grille de lecture : la lettre la plus fréquente donne le profil.
  majorité de A → Prudent ; majorité de B → Équilibré ; majorité de C → Dynamique.
  En cas d'égalité, le profil le plus prudent est retenu.
Des règles de prudence peuvent ensuite PLAFONNER le profil (jamais le relever) :
  - argent nécessaire dans moins de 2 ans, ou retrait important possible à tout moment → Prudent au maximum ;
  - pas d'épargne de précaution, ou vente en cas de forte baisse → Équilibré au maximum.
Le niveau « Modéré » n'est pas un résultat du questionnaire : c'est un plan intermédiaire, proposé quand un plan
Équilibré dépasse la baisse acceptée ou quand l'investisseur demande moins de risque.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

LETTERS = "ABC"
# (clé, question, [réponse A, réponse B, réponse C])
QUESTIONS = [
    ("horizon", "Dans combien de temps aurez-vous besoin de la majorité de cet argent ?",
     ["Moins de 2 ans, ou imprévu", "Entre 2 et 5 ans : projet à moyen terme",
      "Plus de 5 ans : patrimoine, retraite"]),
    ("objectif", "Quel est votre objectif principal ?",
     ["Préserver mon capital avant tout", "Équilibrer sécurité et rendement régulier",
      "Maximiser la croissance du capital sur la durée"]),
    ("reaction", "Votre placement baisse de 20 % en quelques mois. Que faites-vous ?",
     ["Je vends pour limiter les pertes", "J'attends en surveillant, sans trop toucher",
      "J'en profite pour renforcer, si mes convictions tiennent"]),
    ("capacite", "Avez-vous une épargne de précaution ?",
     ["Pas encore", "Oui, et mes revenus sont stables",
      "Oui, avec une forte capacité d'épargne et peu de besoins à court terme"]),
    ("connaissance", "Connaissez-vous les placements ?",
     ["Je débute : je préfère du simple et encadré", "Notions de base : fonds (OPCVM), obligations, actions",
      "À l'aise avec la volatilité, la diversification et le suivi régulier"]),
    ("compromis", "Quel compromis entre rendement et risque préférez-vous ?",
     ["Rendement faible, risque minime", "Rendement modéré, variations mesurées",
      "Rendement potentiel élevé, fortes variations"]),
    ("liquidite", "Pourriez-vous avoir besoin de retirer cet argent en cours de route ?",
     ["Oui, une grosse part à tout moment", "Des retraits partiels, mais pas urgents",
      "Non, il peut rester placé à long terme"]),
]
ORDER = ["conservateur", "modere", "equilibre", "agressif"]
BY_LETTER = {"A": "conservateur", "B": "equilibre", "C": "agressif"}
# Baisse maximale acceptée, déclarée à la question « compromis » (affichée dans chaque réponse)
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
        2, "faible et stable", "majorité de A"),
    "modere": ProfileDef(
        "modere", "Modéré",
        "Recherche d'un rendement légèrement supérieur à l'inflation avec une prise de risque limitée. Majorité "
        "d'actifs sécurisés (obligations, monétaire), complétée par une petite poche d'actions (15 % à 30 %).",
        "Battre l'inflation en limitant les variations.",
        0.08, 0.12, {"actions": (0.15, 0.30), "obligations": (0.40, 0.80), "or": (0.0, 0.15), "immobilier": (0.0, 0.05),
                    "monetaire": (0.0, 0.40)},
        3, "modéré", "plan intermédiaire"),
    "equilibre": ProfileDef(
        "equilibre", "Équilibré",
        "Acceptation des fluctuations à moyen terme pour dynamiser l'épargne. Répartition généralement partagée "
        "autour de 50 % d'actifs sécurisés ou obligataires et 50 % d'actions ou de fonds diversifiés.",
        "Faire croître l'épargne en limitant les fortes baisses.",
        0.12, 0.20, {"actions": (0.40, 0.60), "obligations": (0.30, 0.55), "or": (0.0, 0.15), "immobilier": (0.0, 0.10),
                    "monetaire": (0.0, 0.20)},
        5, "moyen", "majorité de B"),
    "agressif": ProfileDef(
        "agressif", "Dynamique / Agressif",
        "Forte tolérance à la volatilité et horizon long. Portefeuille majoritairement investi en actions, ETF, "
        "immobilier coté ou actifs plus risqués pour viser une performance élevée.",
        "Maximiser la croissance du capital sur 10 ans ou plus.",
        0.20, 0.35, {"actions": (0.70, 1.00), "obligations": (0.0, 0.25), "or": (0.0, 0.10), "immobilier": (0.0, 0.10),
                    "monetaire": (0.0, 0.10)},
        8, "élevé mais irrégulier", "majorité de C"),
}


@dataclass
class ProfileResult:
    lettre: str                  # lettre la plus fréquente (la plus prudente en cas d'égalité)
    compte: dict                 # {"A": n, "B": n, "C": n}
    profil_brut: str             # d'après la seule grille de lecture
    profil: str                  # après règles de prudence
    contributions: list          # (question, réponse, lettre)
    plafonds: list               # règles de prudence appliquées (texte)

    @property
    def detail(self) -> str:
        n = self.compte[self.lettre]
        return f"{n} réponse{'s' if n > 1 else ''} {self.lettre} sur {len(QUESTIONS)}"


def profile_letter(count: dict) -> str:
    """Lettre majoritaire ; à égalité, la plus prudente."""
    return max(LETTERS, key=lambda x: (count.get(x, 0), -LETTERS.index(x)))


def compute_profile(answers: dict[str, int]) -> ProfileResult:
    """`answers` : clé de question → indice de la réponse choisie (0 = A, 1 = B, 2 = C)."""
    missing = [q for q, *_ in QUESTIONS if q not in answers]
    if missing:
        raise ValueError(f"Questions sans réponse : {', '.join(missing)}.")
    contributions = []
    for key, label, opts in QUESTIONS:
        idx = answers[key]
        if not 0 <= idx < len(opts):
            raise ValueError(f"Réponse invalide pour « {label} ».")
        contributions.append((label, opts[idx], LETTERS[idx]))
    found = Counter(x for *_, x in contributions)
    count = {x: found[x] for x in LETTERS}
    letter = profile_letter(count)
    brut = BY_LETTER[letter]
    rank, caps = ORDER.index(brut), []
    rules = [("horizon", "conservateur", "Vous aurez besoin de cet argent dans moins de 2 ans : profil limité à Prudent "
                                         "(pas le temps de récupérer après une baisse)."),
             ("liquidite", "conservateur", "Vous pourriez retirer une grosse part à tout moment : profil limité à Prudent "
                                           "(il faudrait peut-être vendre pendant une baisse)."),
             ("capacite", "equilibre", "Vous n'avez pas encore d'épargne de précaution : profil limité à Équilibré."),
             ("reaction", "equilibre", "Vous vendriez après une forte baisse : profil limité à Équilibré (vendre pendant "
                                       "une baisse transforme une perte temporaire en perte définitive).")]
    for key, limit, text in rules:
        if answers[key] == 0 and rank > ORDER.index(limit):
            rank = ORDER.index(limit)
            caps.append(text)
    return ProfileResult(letter, count, brut, ORDER[rank], contributions, caps)


def horizon_answer(years: int) -> int:
    """Durée saisie (années) → réponse à la question « horizon »."""
    return 0 if years < 2 else 1 if years <= 5 else 2


# « Je ne sais pas » : explication simple + réponse PRUDENTE suggérée (l'utilisateur doit la valider)
DONT_KNOW = {
    "objectif": ("Si vous voulez surtout ne pas perdre d'argent, l'objectif est de préserver votre capital.", 0),
    "reaction": ("La plupart des débutants vendent pendant une forte baisse, souvent au pire moment. En cas de "
                 "doute, choisissez la première réponse.", 0),
    "capacite": ("L'épargne de précaution couvre 3 à 6 mois de dépenses et reste disponible sur un compte. Si vous "
                 "n'êtes pas certain de l'avoir, répondez « Pas encore ».", 0),
    "connaissance": ("Si vous n'avez jamais acheté d'actions, d'obligations ou de fonds (OPCVM, ETF), choisissez la "
                     "première réponse.", 0),
    "compromis": ("Imaginez que vos 10 000 MAD affichent 8 000 MAD après un an. Si cela vous empêcherait de dormir ou "
                  "vous ferait tout vendre, choisissez la première réponse.", 0),
    "liquidite": ("Pensez aux dépenses déjà prévues : logement, études, mariage, santé. En cas de doute, considérez que "
                  "vous pourriez en avoir besoin.", 0),
}


ANSWERS_VERSION = 2               # 2 : questionnaire de 7 questions A/B/C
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
    """(question, réponse, effet) : les réponses qui tirent le profil vers la prudence ou le risque."""
    effect = {"A": "pousse vers la prudence", "C": "pousse vers le risque"}
    return [(q, a, effect[x]) for q, a, x in result.contributions if x in effect]


def coherence_alerts(answers: dict[str, int], profile_key: str, initial: float, horizon: int,
                     reserve: float | None = None, expenses: float | None = None, ccy: str = "") -> list[str]:
    """Incohérences entre le profil retenu, les montants et les réponses, en langage simple."""
    p = PROFILES[profile_key]
    alerts = []
    u = f" {ccy}" if ccy else ""
    accepted = accepted_loss(answers)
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
