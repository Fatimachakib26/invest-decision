"""
Capacité financière réelle (distincte de la tolérance psychologique mesurée par le questionnaire).

La tolérance dit ce que l'investisseur ACCEPTE ; la capacité dit ce qu'il PEUT supporter sans être
forcé de vendre : épargne de précaution, surplus mensuel, besoin d'argent avant l'horizon.
Le profil retenu est le plus prudent des deux. Une information absente n'est jamais supposée
favorable : la capacité correspondante est « inconnue ».
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.investor.profile import ORDER

EMERGENCY_MONTHS = 3          # repère minimal d'épargne de précaution (mois de dépenses)
NEED_SHARE = 0.30             # besoin avant l'horizon au-delà duquel le risque est limité


@dataclass
class Capacity:
    plafond: str | None                  # profil maximal permis par la capacité (None = pas de limite connue)
    precaution_ok: bool | None           # épargne de précaution suffisante (None = inconnu)
    surplus: float | None                # revenus − dépenses − engagements (par mois)
    mois_precaution: float | None
    raisons: list[str] = field(default_factory=list)
    manquantes: list[str] = field(default_factory=list)


def assess_capacity(*, income: float | None, expenses: float | None, commitments: float | None,
                    emergency: float | None, need_before: float | None, initial: float, monthly: float) -> Capacity:
    raisons, manquantes = [], []
    cap_rank = len(ORDER) - 1
    out_exp = None if expenses is None else expenses + (commitments or 0.0)
    surplus = None if income is None or out_exp is None else income - out_exp
    if surplus is None:
        manquantes.append("revenus ou dépenses mensuels")
    elif monthly > max(surplus, 0) + 1e-9:
        cap_rank = min(cap_rank, ORDER.index("modere"))
        raisons.append(f"Le versement prévu ({monthly:,.0f}) dépasse votre surplus mensuel ({surplus:,.0f}) : "
                       "risque de devoir vendre. Profil limité à Modéré.".replace(",", " "))
    months = None
    ok = None
    if emergency is None or out_exp is None:
        manquantes.append("épargne de précaution")
    else:
        months = emergency / out_exp if out_exp > 0 else float("inf")
        ok = months >= EMERGENCY_MONTHS
        if not ok:
            cap_rank = min(cap_rank, ORDER.index("modere"))
            raisons.append(f"Épargne de précaution : {months:.1f} mois de dépenses (repère : au moins "
                           f"{EMERGENCY_MONTHS}). Profil limité à Modéré.")
    if need_before is None:
        manquantes.append("besoin d'argent avant l'horizon")
    elif initial > 0 and need_before / initial > NEED_SHARE:
        cap_rank = min(cap_rank, ORDER.index("modere"))
        raisons.append(f"Vous aurez besoin de {need_before / initial:.0%} du montant avant l'horizon. "
                       "Profil limité à Modéré.")
    plafond = ORDER[cap_rank] if cap_rank < len(ORDER) - 1 else None
    return Capacity(plafond, ok, surplus, months, raisons, manquantes)


def combine(tolerance: str, capacity: Capacity) -> str:
    """Profil retenu = le plus prudent entre tolérance et capacité."""
    if capacity.plafond is None:
        return tolerance
    return ORDER[min(ORDER.index(tolerance), ORDER.index(capacity.plafond))]
