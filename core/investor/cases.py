"""Trois cas de présentation comparables : même montant, même durée, même objectif ;
seules les réponses sur le risque changent, donc le profil et la répartition."""
from __future__ import annotations

from core.investor.profile import LETTERS, QUESTIONS, compute_profile

COMMON = {"initial": 50_000, "monthly": 1_000, "years": 10, "goal": 220_000}   # MAD, marché Maroc

# answers : indice de la réponse choisie (0 = la plus prudente) pour chaque question du questionnaire
CASES = {
    "conservateur": {
        "titre": "Cas 1 · Investisseur prudent",
        "answers": {"horizon": 3, "compromis": 0, "capacite": 1},
        "weights": {"monetaire": .60, "obligations": .35, "or": .05},
        "loss": .10,
        "idee": "Veut surtout protéger son capital : 10 % de baisse au plus.",
    },
    "equilibre": {
        "titre": "Cas 2 · Investisseur équilibré",
        "answers": {"horizon": 3, "compromis": 1, "capacite": 1},
        "weights": {"actions": .45, "obligations": .35, "monetaire": .10, "or": .10},
        "loss": .20,
        "idee": "Accepte des hauts et des bas pour un meilleur rendement : 20 % de baisse au plus.",
    },
    "agressif": {
        "titre": "Cas 3 · Investisseur dynamique",
        "answers": {"horizon": 3, "compromis": 2, "capacite": 2},
        "weights": {"actions": .75, "obligations": .15, "or": .05, "immobilier": .05},
        "loss": .35,
        "idee": "Vise le rendement le plus élevé : argent disponible à long terme, 35 % de baisse au plus.",
    },
}


def answers_text(key: str) -> list[tuple[str, str, str]]:
    """(question, réponse choisie, lettre) pour un cas."""
    a = CASES[key]["answers"]
    return [(q, opts[a[k]], LETTERS[a[k]]) for k, q, opts in QUESTIONS]


def profile_of(key: str):
    return compute_profile(CASES[key]["answers"])
