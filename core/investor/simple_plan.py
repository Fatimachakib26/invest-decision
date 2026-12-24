"""Parcours simple : des réponses au plan, en langage courant.

Si le plan proposé peut baisser plus que ce que l'investisseur accepte, on essaie automatiquement :
  1. une version plus prudente (stratégie Sécurité, puis profil inférieur) ;
  2. la version la plus prudente, avec une partie de l'argent gardée sur un compte (`share` < 1) ;
  3. sinon, on répond clairement que la bourse n'est pas adaptée à ce projet.
Chaque adaptation est expliquée à l'écran.
"""
from __future__ import annotations

import copy
import math
from collections.abc import Callable
from dataclasses import dataclass, field

from core.investor.capacity import combine
from core.investor.formats import money, pct
from core.investor.planner import Planner
from core.investor.profile import (
    ACCEPTED_LOSS,
    ORDER,
    PROFILES,
    QUESTIONS,
    RULES,
    accepted_loss,
    compute_profile,
    horizon_answer,
)
from core.investor.projection import risk_report
from core.sec import COMPANIES

# Noms courants des placements (le nom exact reste visible dans la fiche détaillée)
SIMPLE_NAMES = {
    "MONE.MA": "Épargne monétaire en dirhams", "SPY": "Actions américaines", "VEA": "Actions d'Europe et d'Asie",
    "SHY": "Obligations d'État, 1 à 3 ans", "IEF": "Obligations d'État, 7 à 10 ans",
    "TLT": "Obligations d'État, 20 ans et plus", "GLD": "Or", "VNQ": "Immobilier coté",
}
# Le nom garde le mot du métier ; la phrase dit ce que c'est et ce qui fait le rendement
SIMPLE_TEXT = {
    "MONE.MA": "Un placement de banque très calme, qui rapporte un petit intérêt.",
    "SPY": "500 grandes entreprises (Apple, Microsoft, Coca-Cola…) en un seul achat.",
    "VEA": "Nestlé, Toyota, Shell et des centaines d'autres en un seul achat.",
    "SHY": "Vous prêtez à l'État américain, il vous rembourse avec des intérêts.",
    "IEF": "Un prêt plus long à l'État américain : la valeur bouge davantage.",
    "TLT": "Un prêt très long à l'État américain : la valeur peut beaucoup bouger.",
    "GLD": "Suit le prix de l'or, qui monte parfois quand la bourse baisse.",
    "VNQ": "Des sociétés américaines qui louent des bureaux, des magasins et des logements.",
} | {ticker: company.activity for ticker, company in COMPANIES.items()}
SHORT_PROFILE = {"conservateur": "Prudent", "modere": "Modéré", "equilibre": "Équilibré", "agressif": "Dynamique"}

# Écrans du questionnaire : (clé, titre, aide, réponses). Le montant, puis les 3 questions du profil : 4 écrans au plus.
HELP = {
    "horizon": "Plus c'est long, plus on a le temps de se remettre d'une baisse.",
    "compromis": "Viser un meilleur rendement, c'est accepter plus de risque. Dans le doute, prenez la première réponse.",
    "capacite": "De l'argent gardé pour les imprévus : 3 à 6 mois de dépenses, en plus de ce placement.",
}
SCREENS = [("montants", "Combien voulez-vous placer ?", "Seulement l'argent dont vous n'avez pas besoin bientôt.", None),
           *[("duree" if k == "horizon" else k, q, HELP.get(k, ""), None if k == "horizon" else opts)
             for k, q, opts in QUESTIONS]]
MIN_SHARE = 0.20        # en dessous, un plan en bourse n'a plus de sens


def loss_options(amount: float, ccy: str) -> list[str]:
    """Réponses « compromis » avec la baisse acceptée, illustrée par le montant de l'investisseur."""
    opts = next(o for k, _, o in QUESTIONS if k == "compromis")
    out = []
    for o, x in zip(opts, ACCEPTED_LOSS):
        loss = f"{pct(x, 0)} au plus" + (f", soit {money(amount * x, ccy)}" if amount > 0 else "")
        out.append(f"{loss} · {o}")
    return out


def answer_cards(key: str, amount: float, ccy: str) -> list[tuple[str, str]]:
    """Réponses de l'écran simple, en deux niveaux : l'essentiel, puis une précision."""
    opts = next(o for k, _, o in QUESTIONS if k == key)
    if key == "compromis":
        return [(f"−{money(amount * x, ccy)}" if amount > 0 else f"−{pct(x, 0)}", f"{pct(x, 0)} au plus. {o}.")
                for o, x in zip(opts, ACCEPTED_LOSS)]
    return list(zip(("Pas encore", "Oui, mais…", "Oui"), ("Je dois d'abord la constituer.",
                    "Je pourrais avoir besoin d'une partie de l'argent placé.", "L'argent placé peut rester investi.")))


def complete(inv: dict) -> bool:
    a = inv.get("answers", {})
    return (all(k in a for k, *_ in QUESTIONS if k != "horizon") and bool(inv.get("horizon"))
            and (inv.get("initial", 0) or 0) + (inv.get("monthly", 0) or 0) > 0)


@dataclass
class SimplePlan:
    inv: dict                                 # réponses, avec les montants réellement placés
    ok: bool                                  # False : la bourse ne convient pas à ces réponses
    res: dict                                 # résultats du moteur
    suit: object                              # contrôle de compatibilité
    profile: str
    adapted: str = ""                         # explication si une version plus prudente a été retenue
    worst: float = 0.0                        # pire baisse passée (fraction positive)
    accepted: float = 0.0
    investor: str = ""                        # profil de l'investisseur (le plan peut être plus prudent)
    share: float = 1.0                        # part de l'argent à placer ; le reste demeure sur un compte
    checks: list[str] = field(default_factory=list)       # points à vérifier, en langage courant


def set_profile(inv: dict) -> str:
    """Profil calculé (questionnaire + capacité financière), écrit dans `inv`."""
    inv["answers"]["horizon"] = horizon_answer(inv["horizon"])
    r = compute_profile(inv["answers"])
    retained = combine(r.profil, Planner(inv).capacity())
    inv.update(profile=retained, profile_calc=retained, profil_detail=r.detail, limites=r.plafonds,
               stocks=[], strategy=None)
    return retained


def why_profile(answers: dict) -> str:
    """Pourquoi ce profil : la baisse acceptée, puis la ou les réponses qui ont décidé."""
    r = compute_profile(answers)
    start = f"Vous acceptez une baisse de {pct(accepted_loss(answers), 0)}"
    causes = [text[0].lower() + text[1:].split(" : ")[0] for key, i, limit, text in RULES
              if r.profil != r.profil_brut and answers[key] == i and limit == r.profil]
    if causes:
        return f"{start}, mais {' et '.join(causes)}."
    return (f"{start} au plus : la protection de votre capital passe d'abord." if r.profil == ORDER[0]
            else f"{start} ; votre durée et votre épargne le permettent.")


def blocking(suit) -> list:
    """Contrôles essentiels non respectés qu'un plan plus prudent peut corriger.

    L'épargne de précaution n'en fait pas partie : aucun plan ne la remplace. Elle est demandée en premier à l'écran."""
    return [c for c in suit.non_respectees if c.essentielle and c.code != "precaution"]


def build(inv: dict, d: dict, strategies: Callable, demo: bool = False, start: str | None = None) -> SimplePlan:
    """Premier plan qui respecte la perte acceptée, du profil calculé vers le plus prudent.

    `start` : profil de départ (bouton « Moins de risque »). `inv` reçoit le profil et la stratégie retenus."""
    planner = Planner(inv, demo)
    accepted = accepted_loss(inv["answers"])
    mine = SHORT_PROFILE[inv["profile_calc"]]
    top = start or inv["profile_calc"]
    first = None
    for profile in reversed(ORDER[:ORDER.index(top) + 1]):
        inv["profile"] = profile
        pr = strategies(planner, d["prix"])
        for key in dict.fromkeys((pr.defaut, "securite")):
            inv["strategy"] = key
            res = planner.results(pr, d)
            suit = planner.suitability(res)
            worst = abs(risk_report(res["r"], 1.0)["drawdown"])
            first = worst if first is None else first
            if not blocking(suit) and "perte" not in {c.code for c in suit.non_respectees}:
                note = ""
                if start:
                    note = f"Vous avez demandé moins de risque : votre profil reste {mine}, le plan est {SHORT_PROFILE[profile]}."
                elif profile != top:
                    why = (f"a déjà baissé de {pct(first, 0)} et vous acceptez {pct(accepted, 0)}" if first > accepted
                           else "ne respecte pas toutes vos réponses")
                    note = f"Votre profil est {mine}, mais un plan {mine} {why} : voici un plan {SHORT_PROFILE[profile]}."
                elif first - worst > 0.005:
                    note = (f"Version plus prudente retenue : la première aurait baissé de {pct(first, 0)} au pire, "
                            f"vous acceptez {pct(accepted, 0)}.")
                return _result(inv, True, res, suit, worst, accepted, note)
    # Le plan le plus prudent (dernier essayé) reste trop risqué : n'en placer qu'une partie
    share = min(accepted / worst if worst else 1.0, PROFILES[profile].vol_max / res["s"].volatilite, 1.0)
    share = math.floor(share * 20) / 20                                  # arrondi prudent, par pas de 5 %
    if share >= MIN_SHARE:
        part = dict(inv, initial=round(inv["initial"] * share, -2), monthly=round(inv["monthly"] * share, -1),
                    part_investie=share)
        planner = Planner(part, demo)
        res = planner.results(pr, d)
        suit = planner.suitability(res)
        if not blocking(suit):
            note = ("" if profile == inv["profile_calc"] else f"Votre profil est {mine}, le plan est {SHORT_PROFILE[profile]}. ") + (
                    f"Vous acceptez une baisse de {pct(accepted, 0)} : placez seulement {pct(share, 0)} de la somme et "
                    "gardez le reste sur votre compte.")
            return _result(part, True, res, suit, worst, accepted, note, share)
    return _result(inv, False, res, suit, worst, accepted)


TYPICAL = {"conservateur": 0, "modere": 1, "equilibre": 1, "agressif": 2}      # baisse acceptée habituelle de chaque profil


def level_plan(level: str, inv: dict, market: str, currency: str, d: dict, strategies: Callable, demo: bool = False) -> SimplePlan:
    """« Et si… ? » : le plan d'un niveau de risque, calculé par le même moteur que « Mon plan ».

    Pour le niveau du plan de la personne, c'est exactement son plan : les deux pages donnent le même chiffre."""
    mine = (inv.get("profile_calc") and inv.get("profile") == level and inv.get("market", "MA") == market
            and inv.get("currency", "MAD") == currency and complete(inv))
    if mine:
        i = copy.deepcopy(inv)
        if not i.get("depart"):
            set_profile(i)
        return build(i, d, strategies, demo, i.get("depart"))
    p = PROFILES[level]
    i = {"market": market, "currency": currency, "residence": inv.get("residence", "MA"), "initial": 10_000.0, "monthly": 500.0,
         "horizon": max(10, p.horizon_conseille), "answers": {"compromis": TYPICAL[level], "capacite": 2}}
    set_profile(i)
    i.update(profile=level, profile_calc=level)
    return build(i, d, strategies, demo)


def _result(inv: dict, ok: bool, res: dict, suit, worst: float, accepted: float, note: str = "",
            share: float = 1.0) -> SimplePlan:
    checks = []
    for c in suit.controles:
        if c.etat == "ok":
            continue
        if c.code == "precaution":
            checks.append("Gardez d'abord 3 à 6 mois de dépenses de côté." if c.etat == "echec" else
                          "Vérifiez que vous avez 3 à 6 mois de dépenses de côté.")
        elif c.code == "acces":
            checks.append("Demandez à votre banque si ces placements, ou des équivalents, sont accessibles depuis le Maroc."
                          if inv.get("residence", "MA") == "MA" else
                          "Vérifiez auprès de votre courtier que ces placements vous sont accessibles.")
        elif c.code == "horizon":
            checks.append(f"Durée courte : {PROFILES[inv['profile']].horizon_conseille} ans au moins sont conseillés.")
        elif c.code == "achetable":
            checks.append("Une part de certains placements coûte plus cher que la somme prévue : demandez si vous pouvez "
                          "acheter des fractions de part, ou un fonds équivalent moins cher.")
        elif c.code not in ("donnees", "perte", "risque"):
            checks.append(f"{c.libelle} : {c.detail}")
    if inv["profile"] == ORDER[0]:
        checks.append("Si vous n'acceptez aucune baisse, préférez un compte sur carnet ou un dépôt à terme.")
    return SimplePlan(inv, ok, res, suit, inv["profile"], note, worst, accepted,
                      inv.get("profile_calc", inv["profile"]), share, checks)
