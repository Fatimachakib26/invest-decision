"""
Phrases « À retenir », niveau de risque et statut de qualité des données.

Fonctions pures (sans Streamlit) : elles traduisent les chiffres en une phrase
claire, testée automatiquement.
"""
from __future__ import annotations

import pandas as pd

from core.investor.strategies import NAMES

RECENT_DAYS = 7


def _pct(x: float, d: int = 1) -> str:
    return f"{x * 100:.{d}f}".replace(".", ",").replace("-", "−") + " %"


def risk_level(volatility: float) -> str:
    """Niveau de risque simple d'après la volatilité annuelle estimée."""
    return "Faible" if volatility < 0.06 else "Moyen" if volatility < 0.12 else "Élevé"


def data_status(sources: dict, first: pd.Timestamp, last: pd.Timestamp, today: pd.Timestamp | None = None) -> dict:
    """Statut simple : Données de démonstration, récentes, anciennes, ou copie locale non actualisée."""
    today = (today or pd.Timestamp.today()).normalize()
    age = (today - last.normalize()).days
    kinds = set(sources.values())
    if "demo" in kinds:
        label, kind = "Données de démonstration", "demo"
    elif "cache" in kinds:
        label, kind = "Copie locale (actualisation impossible)", "old"
    elif age > RECENT_DAYS:
        label, kind = "Données anciennes", "old"
    else:
        label, kind = "Données récentes", "ok"
    years = (last - first).days / 365.25
    return {"label": label, "kind": kind, "age": age, "first": first, "last": last, "years": years}


def strategy_takeaway(key: str, summary: pd.DataFrame) -> str:
    """Une phrase claire sur une stratégie, comparée aux deux autres et au repère « parts égales »."""
    s = summary[summary.index.isin(NAMES)]
    r = s.loc[key]
    best_med = r["rendement_median"] >= s["rendement_median"].max() - 1e-12
    worst_dd = r["pire_baisse"] <= s["pire_baisse"].min() + 1e-12
    best_dd = r["pire_baisse"] >= s["pire_baisse"].max() - 1e-12
    med, dd = _pct(r["rendement_median"]), _pct(r["pire_baisse"])
    if best_med and worst_dd:
        txt = (f"Cette stratégie a eu le meilleur rendement habituel dans les tests ({med} par an), mais elle a aussi "
               f"subi la plus forte baisse ({dd}).")
    elif best_med:
        txt = (f"Cette stratégie a eu le meilleur rendement habituel dans les tests ({med} par an), avec des baisses "
               f"moins fortes que d'autres (pire baisse {dd}).")
    elif best_dd:
        txt = (f"Cette stratégie a le mieux résisté aux baisses (pire baisse {dd}), mais elle a rapporté moins "
               f"({med} par an d'habitude).")
    elif worst_dd:
        txt = (f"Cette stratégie a subi la plus forte baisse ({dd}) sans avoir le meilleur rendement habituel "
               f"({med} par an) : elle est difficile à justifier.")
    else:
        txt = f"Cette stratégie est un compromis : {med} par an d'habitude, pire baisse {dd}."
    if "equipondere" in summary.index and summary.loc["equipondere", "rendement_median"] > r["rendement_median"]:
        txt += " Une simple répartition à parts égales a fait mieux, d'habitude."
    return txt


def results_takeaway(paid: float, median: float, unfavorable: float, prob_below: float, years: int, ccy: str) -> str:
    """Lecture des quantiles SIMULÉS. P10 = 10 % des simulations finissent plus bas : ce n'est
    ni une perte maximale ni une probabilité réelle, seulement un résultat conditionnel au modèle."""
    def m(x: float) -> str:
        return f"{x:,.0f}".replace(",", " ").replace("-", "−") + f" {ccy}"
    return (f"Dans {years} ans, si ça se passe normalement : {m(median)} pour {m(paid)} investis (rendement de "
            f"{_pct(median / paid - 1, 0)}). 1 fois sur 10, moins de {m(unfavorable)}. Ce n'est pas une perte maximale : "
            f"un résultat plus bas reste possible. Risque de finir avec moins que le capital investi : "
            f"{prob_below * 100:.0f} % des simulations.")


def risk_takeaway(drawdown: float, loss_amount: float, accepted: float, ccy: str) -> str:
    amount = f"{abs(loss_amount):,.0f}".replace(",", " ") + f" {ccy}"
    if -drawdown > accepted:
        return (f"Dans le passé, ce portefeuille a déjà perdu {_pct(-drawdown)} ({amount}) : c'est plus que les "
                f"{_pct(accepted, 0)} que vous acceptez. Ne continuez que si vous êtes sûr de ne pas vendre.")
    return (f"La pire baisse HISTORIQUE ({_pct(-drawdown)}, soit {amount}) reste dans la perte que vous acceptez "
            f"({_pct(accepted, 0)}). Ce n'est pas un plafond : l'avenir peut faire pire.")


# ---------- Alerte de concentration ----------
# Secteur de chaque action proposée (les fonds et ETF sont déjà diversifiés et ne sont pas comptés)
SECTORS = {"AAPL": "Technologie", "MSFT": "Technologie", "NVDA": "Technologie", "GOOGL": "Technologie",
           "META": "Technologie", "AMZN": "Technologie", "JPM": "Banque", "JNJ": "Santé",
           "KO": "Consommation de base", "XOM": "Énergie"}
SINGLE_LIMIT = 0.10   # une seule action : au-delà de 10 % du portefeuille
SECTOR_LIMIT = 0.20   # un seul secteur (actions individuelles) : au-delà de 20 %


def concentration_alerts(weights: dict, names: dict, sectors: dict = SECTORS, single: float = SINGLE_LIMIT,
                         sector: float = SECTOR_LIMIT) -> list[dict]:
    """Actions ou secteurs qui pèsent trop lourd. `weights` : ticker → poids ; `names` : ticker → nom.
    Seules les actions présentes dans `sectors` sont des actions individuelles."""
    out = []
    for t, w in sorted(weights.items(), key=lambda x: -x[1]):
        if t in sectors and w > single + 1e-9:
            out.append({"type": "action", "nom": names.get(t, t), "poids": float(w), "limite": single})
    by_sector: dict[str, list] = {}
    for t, w in weights.items():
        if t in sectors and w > 0:
            by_sector.setdefault(sectors[t], []).append((t, w))
    for sec, items in sorted(by_sector.items(), key=lambda x: -sum(w for _, w in x[1])):
        tot = sum(w for _, w in items)
        if tot > sector + 1e-9:
            out.append({"type": "secteur", "nom": sec, "poids": float(tot), "limite": sector,
                        "actions": [names.get(t, t) for t, _ in sorted(items, key=lambda x: -x[1])]})
    return out


# ---------- Scénarios de baisse ----------
def drop_scenarios(value: float, drops: tuple = (0.10, 0.20, 0.30), accepted: float | None = None) -> pd.DataFrame:
    """Perte en montant si le portefeuille baisse de 10, 20 ou 30 %, et hausse nécessaire pour revenir au départ."""
    rows = []
    for d in drops:
        rows.append({"Baisse": d, "Perte": -value * d, "Valeur restante": value * (1 - d),
                     "Hausse nécessaire pour revenir": d / (1 - d),
                     "Au-delà de votre limite": bool(accepted is not None and d > accepted + 1e-9)})
    return pd.DataFrame(rows)


# ---------- Avant / après les frais ----------
def fee_impact(gross: float, net: float, paid: float) -> dict:
    """Écart entre le résultat estimé sans frais et avec frais (scénario médian)."""
    cost = gross - net
    gain_gross = gross - paid
    return {"sans_frais": gross, "avec_frais": net, "ecart": cost, "part_du_resultat": cost / gross if gross else 0.0,
            "part_du_gain": cost / gain_gross if gain_gross > 0 else None}


def fee_takeaway(fi: dict, years: int, ccy: str) -> str:
    def m(x: float) -> str:
        return f"{x:,.0f}".replace(",", " ") + f" {ccy}"
    txt = (f"Sur {years} ans, les frais réduisent le résultat estimé de {m(fi['ecart'])} "
           f"({_pct(fi['part_du_resultat'])} du montant final)")
    if fi["part_du_gain"] is not None:
        txt += f", soit {_pct(fi['part_du_gain'], 0)} du gain que vous auriez eu sans frais"
    return txt + ". Comparer les frais entre banques peut donc valoir la peine."
