"""Trois cas de présentation comparables : même montant, même durée, même objectif ;
seules les réponses sur le risque changent, donc le profil et la répartition."""
from __future__ import annotations

from core.investor.profile import QUESTIONS, compute_profile

COMMON = {"initial": 50_000, "monthly": 1_000, "years": 10, "goal": 220_000}   # MAD, marché Maroc

# answers : indice de la réponse choisie (0 = première réponse) pour chaque question du questionnaire
CASES = {
    "conservateur": {
        "titre": "Cas 1 · Investisseur prudent",
        "answers": {"horizon": 2, "objectif": 0, "connaissance": 0, "part": 0, "reaction": 1, "perte": 1},
        "weights": {"monetaire": .60, "obligations": .35, "or": .05},
        "loss": .05,
        "idee": "Veut surtout ne pas perdre : l'essentiel de son épargne, peu d'expérience, accepte 5 % de perte.",
    },
    "modere": {
        "titre": "Cas 2 · Investisseur modéré",
        "answers": {"horizon": 2, "objectif": 1, "connaissance": 1, "part": 1, "reaction": 1, "perte": 2},
        "weights": {"obligations": .50, "actions": .25, "monetaire": .20, "or": .05},
        "loss": .15,
        "idee": "Veut battre l'inflation sans fortes variations : connaissances de base, accepte 15 % de perte.",
    },
    "agressif": {
        "titre": "Cas 3 · Investisseur dynamique",
        "answers": {"horizon": 2, "objectif": 3, "connaissance": 3, "part": 3, "reaction": 3, "perte": 3},
        "weights": {"actions": .75, "obligations": .15, "or": .05, "immobilier": .05},
        "loss": .30,
        "idee": "Vise la croissance : expérimenté, petite part de son épargne, rachète en cas de baisse, "
                "accepte plus de 20 % de perte.",
    },
}


def answers_text(key: str) -> list[tuple[str, str, int]]:
    """(question, réponse choisie, points) pour un cas."""
    a = CASES[key]["answers"]
    return [(q, opts[a[k]][0], opts[a[k]][1]) for k, q, opts in QUESTIONS]


def profile_of(key: str):
    return compute_profile(CASES[key]["answers"])
