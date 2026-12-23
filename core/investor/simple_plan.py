"""Parcours simple : des réponses au plan, en langage courant.

Si le plan proposé peut baisser plus que ce que l'investisseur accepte, on essaie automatiquement :
  1. une version plus prudente (stratégie Sécurité, puis profil inférieur) ;
  2. la version la plus prudente, avec une partie de l'argent gardée sur un compte (`share` < 1) ;
  3. sinon, on répond clairement que la bourse n'est pas adaptée à ce projet.
Chaque adaptation est expliquée à l'écran.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from core.investor.capacity import combine
from core.investor.formats import money, pct
from core.investor.planner import Planner
from core.investor.profile import ACCEPTED_LOSS, ORDER, PROFILES, QUESTIONS, compute_profile, horizon_answer
from core.investor.projection import risk_report
from core.investor.suitability import INCOMPATIBLE

# Noms courants des placements (le nom exact reste visible dans la fiche détaillée)
SIMPLE_NAMES = {
    "MONE.MA": "Épargne monétaire en dirhams", "SPY": "Grandes entreprises américaines",
    "VEA": "Grandes entreprises d'Europe et d'Asie", "SHY": "Obligations d'État courtes",
    "IEF": "Obligations d'État moyennes", "TLT": "Obligations d'État longues", "GLD": "Or", "VNQ": "Immobilier coté",
}
SHORT_PROFILE = {"conservateur": "Prudent", "modere": "Modéré", "equilibre": "Équilibré", "agressif": "Dynamique"}

# Écrans du questionnaire : (clé, titre, aide, réponses courtes). Les réponses suivent l'ordre et les points
# de core.investor.profile.QUESTIONS : seule la formulation est simplifiée.
SCREENS = [
    ("objectif", "Que voulez-vous faire de cet argent ?", "",
     ["Le protéger avant tout", "Avoir un petit revenu régulier", "Un équilibre entre sécurité et croissance",
      "Le faire grandir le plus possible"]),
    ("montants", "Combien voulez-vous placer ?", "Gardez à part l'argent dont vous aurez besoin bientôt.", None),
    ("duree", "Pendant combien d'années pouvez-vous le laisser ?",
     "Plus la durée est longue, plus on a le temps de se remettre d'une baisse.", None),
    ("perte", "Quelle baisse pourriez-vous accepter en une mauvaise année ?", "", None),
    ("reaction", "Votre placement perd 15 % en quelques mois. Que faites-vous ?", "",
     ["Je vends tout", "Je vends une partie", "J'attends que ça remonte", "J'en profite pour acheter plus"]),
    ("part", "Cet argent représente quelle part de toute votre épargne ?", "",
     ["Plus de 75 %, presque tout", "Entre 50 % et 75 %", "Entre 25 % et 50 %", "Moins de 25 %"]),
    ("reserve", "Avez-vous 3 à 6 mois de dépenses de côté, en plus ?",
     "C'est votre réserve en cas d'imprévu. Elle ne doit pas être investie.",
     ["Oui", "Non", "Je ne sais pas"]),
    ("connaissance", "Connaissez-vous les placements en bourse ?", "",
     ["Pas du tout", "Un peu", "Bien", "Très bien, j'investis régulièrement"]),
]
MIN_SHARE = 0.20        # en dessous, un plan en bourse n'a plus de sens
RESERVE = ["oui", "non", None]
LOSS_LABELS = ["Aucune baisse", "Jusqu'à 5 %", "Jusqu'à 15 %", "Plus de 20 %"]


def loss_options(amount: float, ccy: str) -> list[str]:
    """Réponses « perte » illustrées avec le montant de l'investisseur."""
    if amount <= 0:
        return LOSS_LABELS
    return [LOSS_LABELS[0]] + [f"{lab} · {money(amount * x, ccy)} sur {money(amount, ccy)}"
                               for lab, x in zip(LOSS_LABELS[1:], (0.05, 0.15, 0.20))]


def complete(inv: dict) -> bool:
    a = inv.get("answers", {})
    return (all(k in a for k, *_ in QUESTIONS if k != "horizon") and "emergency" in inv and bool(inv.get("horizon"))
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
    share: float = 1.0                        # part de l'argent à placer ; le reste demeure sur un compte
    checks: list[str] = field(default_factory=list)       # points à vérifier, en langage courant


def set_profile(inv: dict) -> str:
    """Profil calculé (questionnaire + capacité financière), écrit dans `inv`."""
    inv["answers"]["horizon"] = horizon_answer(inv["horizon"])
    r = compute_profile(inv["answers"])
    retained = combine(r.profil, Planner(inv).capacity())
    inv.update(profile=retained, profile_calc=retained, score=r.score, stocks=[], strategy=None)
    return retained


def build(inv: dict, d: dict, strategies: Callable, demo: bool = False, start: str | None = None) -> SimplePlan:
    """Premier plan qui respecte la perte acceptée, du profil calculé vers le plus prudent.

    `start` : profil de départ (bouton « Moins de risque »). `inv` reçoit le profil et la stratégie retenus."""
    planner = Planner(inv, demo)
    accepted = ACCEPTED_LOSS[inv["answers"]["perte"]]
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
            if suit.statut != INCOMPATIBLE and "perte" not in {c.code for c in suit.non_respectees}:
                note = "" if first - worst <= 0.005 else (
                    f"Version plus prudente retenue : la première aurait baissé de {pct(first, 0)} au pire, "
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
        if suit.statut != INCOMPATIBLE:
            note = (f"Vous acceptez une baisse de {pct(accepted, 0)} : placez seulement {pct(share, 0)} de la somme et "
                    "gardez le reste sur votre compte.")
            return _result(part, True, res, suit, worst, accepted, note, share)
    return _result(inv, False, res, suit, worst, accepted)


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
    return SimplePlan(inv, ok, res, suit, inv["profile"], note, worst, accepted, share, checks)
