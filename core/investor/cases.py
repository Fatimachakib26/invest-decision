"""Trois cas de présentation comparables : même montant, même durée, même objectif ;
seules les réponses sur le risque changent, donc le profil et la répartition."""
from __future__ import annotations

from core.investor.profile import LETTERS, QUESTIONS, compute_profile

COMMON = {"initial": 50_000, "monthly": 1_000, "years": 10, "goal": 220_000}   # MAD, marché Maroc

# answers : indice de la réponse choisie (0 = A, 1 = B, 2 = C) pour chaque question du questionnaire
CASES = {
    "conservateur": {
        "titre": "Cas 1 · Investisseur prudent",
        "answers": {"horizon": 2, "objectif": 0, "reaction": 0, "capacite": 1, "connaissance": 0, "compromis": 0,
                    "liquidite": 1},
        "weights": {"monetaire": .60, "obligations": .35, "or": .05},
        "loss": .10,
        "idee": "Veut surtout préserver son capital : débutant, vendrait en cas de forte baisse, accepte 10 % de perte.",
    },
    "equilibre": {
        "titre": "Cas 2 · Investisseur équilibré",
        "answers": {"horizon": 2, "objectif": 1, "reaction": 1, "capacite": 1, "connaissance": 1, "compromis": 1,
                    "liquidite": 1},
        "weights": {"actions": .45, "obligations": .35, "monetaire": .10, "or": .10},
        "loss": .20,
        "idee": "Cherche un équilibre entre sécurité et rendement : notions de base, attend en cas de baisse, accepte "
                "20 % de perte.",
    },
    "agressif": {
        "titre": "Cas 3 · Investisseur dynamique",
        "answers": {"horizon": 2, "objectif": 2, "reaction": 2, "capacite": 2, "connaissance": 2, "compromis": 2,
                    "liquidite": 2},
        "weights": {"actions": .75, "obligations": .15, "or": .05, "immobilier": .05},
        "loss": .35,
        "idee": "Vise la croissance : expérimenté, forte capacité d'épargne, renforce en cas de baisse, accepte 35 % "
                "de perte.",
    },
}


def answers_text(key: str) -> list[tuple[str, str, str]]:
    """(question, réponse choisie, lettre) pour un cas."""
    a = CASES[key]["answers"]
    return [(q, opts[a[k]], LETTERS[a[k]]) for k, q, opts in QUESTIONS]


def profile_of(key: str):
    return compute_profile(CASES[key]["answers"])
