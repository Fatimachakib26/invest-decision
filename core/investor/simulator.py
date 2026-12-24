"""
Simulateur financier : projections à paramètres libres, deux méthodes, probabilité d'atteindre un
objectif (conditionnelle au modèle), capital en pouvoir d'achat et analyse de sensibilité.

Conventions identiques au parcours : rendements mensuels logarithmiques, frais d'entrée sur chaque
versement, frais annuels prélevés chaque mois, portefeuille rééquilibré implicitement chaque mois
(les proportions par classe restent constantes).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.investor.markets import LONG_TERM_RETURN
from core.investor.projection import Projection, bootstrap_project, project
from core.portfolio import max_drawdown

PPY = 252


@dataclass
class SimParams:
    initial: float
    monthly: float
    years: int
    goal: float = 0.0
    class_weights: dict | None = None
    accepted_loss: float | None = None
    mu: float | None = None             # rendement annuel hypothétique (None = déduit des classes)
    sigma: float | None = None          # volatilité annuelle (None = celle de l'historique)
    inflation: float = 0.02
    fee_entry: float = 0.0
    fee_annual: float = 0.0
    foreign_share: float = 0.0
    fx_drift: float = 0.0               # variation annuelle supposée de la devise étrangère (+ = s'apprécie)
    withdraw: float = 0.0               # retrait mensuel
    withdraw_from: int = 0              # à partir de l'année…
    n_paths: int = 2000


def class_portfolio_returns(prices: pd.DataFrame, class_of: dict[str, str], class_weights: dict[str, float]) -> pd.Series:
    """Rendements quotidiens d'un portefeuille rééquilibré chaque jour : chaque classe répartie à
    parts égales entre ses placements disponibles. Lève ValueError si une classe pondérée est vide."""
    r = prices.pct_change().dropna(how="all")
    w = pd.Series(0.0, index=r.columns)
    for c, wc in class_weights.items():
        if wc <= 0:
            continue
        members = [t for t in r.columns if class_of.get(t) == c]
        if not members:
            raise ValueError(f"Aucun placement disponible pour la classe « {c} ».")
        w[members] += wc / len(members)
    w = w[w > 0]
    if abs(w.sum() - 1) > 1e-6:
        raise ValueError("La répartition par classe doit totaliser 100 %.")
    return (r[w.index].dropna() * w).sum(axis=1)


def assumed_return(class_weights: dict[str, float]) -> float:
    """Rendement de long terme hypothétique, pondéré par classe (hypothèse prudente documentée)."""
    return float(sum(w * LONG_TERM_RETURN[c] for c, w in class_weights.items()))


def run(p: SimParams, hist: pd.Series) -> dict:
    mu = p.mu if p.mu is not None else assumed_return(p.class_weights or {})
    mu_net = mu + p.foreign_share * p.fx_drift
    sigma = p.sigma if p.sigma is not None else float(hist.std(ddof=1) * np.sqrt(PPY))
    hs = tuple(sorted({5, 10, 20, p.years}))
    args = dict(initial=p.initial, monthly=p.monthly, years=p.years, fee_buy=p.fee_entry, fee_annual=p.fee_annual,
                inflation=p.inflation, n_paths=p.n_paths, horizons=hs, withdraw=p.withdraw,
                withdraw_from=p.withdraw_from)
    normal = project(mu=mu_net, sigma=sigma, **args)
    try:
        boot = bootstrap_project(hist, mu=mu_net, **args)
    except ValueError:
        boot = None
    dd = max_drawdown(hist)
    out = {"mu": mu, "mu_net": mu_net, "sigma": sigma, "normal": normal, "boot": boot, "drawdown_hist": dd,
           "debut": hist.index[0], "fin": hist.index[-1]}
    out["tableau"] = summary(p, normal, boot)
    out["divergence"] = divergence(normal, boot, p.years)
    out["sensibilite"] = sensitivity(p, mu_net, sigma)
    out["perte"] = (None if p.accepted_loss is None else
                    {"historique": -dd, "acceptee": p.accepted_loss, "depasse": -dd > p.accepted_loss + 1e-9})
    return out


def summary(p: SimParams, normal: Projection, boot: Projection | None) -> pd.DataFrame:
    rows = []
    for pj in [normal, boot]:
        if pj is None:
            continue
        r = pj.resume.loc[p.years]
        rows.append({"Méthode": pj.methode, "Total versé": r["Total versé"], "Retraits": pj.retraits,
                     "Frais estimés (médian)": r["Frais payés (médian)"],
                     "Défavorable (10 % des simulations font moins)": r["Pessimiste (10 %)"],
                     "Médian": r["Médian"], "Favorable (10 % font plus)": r["Optimiste (90 %)"],
                     "Médian en pouvoir d'achat": r["Médian en pouvoir d'achat actuel"],
                     "Gain ou perte médian": r["Médian"] + pj.retraits - r["Total versé"],
                     "Probabilité d'atteindre l'objectif": pj.prob_atteindre(p.goal),
                     "Probabilité de finir sous le versé": r["Probabilité de finir sous le total versé"]})
    return pd.DataFrame(rows).set_index("Méthode")


def divergence(normal: Projection, boot: Projection | None, years: int) -> str:
    if boot is None:
        return "Historique trop court pour la méthode de rééchantillonnage : une seule méthode disponible."
    a, b = normal.resume.loc[years, "Pessimiste (10 %)"], boot.resume.loc[years, "Pessimiste (10 %)"]
    gap = (b - a) / a if a else 0.0
    if abs(gap) < 0.03:
        return "Les deux méthodes donnent un cas défavorable proche : le résultat est peu sensible à la méthode."
    if gap < 0:
        return (f"Le rééchantillonnage historique est plus pessimiste ({gap:.0%}) : l'historique contient des chutes "
                "et des enchaînements de mauvais mois que la loi normale ne reproduit pas.")
    return (f"Le rééchantillonnage historique est plus optimiste (+{gap:.0%}) : la période observée a été "
            "relativement calme ; la loi normale suppose des écarts plus fréquents.")


def sensitivity(p: SimParams, mu: float, sigma: float, n_paths: int = 1000) -> pd.DataFrame:
    """Effet d'un changement d'hypothèse sur le médian et la probabilité d'objectif (loi normale)."""
    base = dict(initial=p.initial, monthly=p.monthly, years=p.years, fee_buy=p.fee_entry, fee_annual=p.fee_annual,
                inflation=p.inflation, n_paths=n_paths, horizons=(p.years,), withdraw=p.withdraw,
                withdraw_from=p.withdraw_from)
    cases = [("Hypothèses de base", {}, mu),
             ("Rendement −1 point", {}, mu - 0.01), ("Rendement +1 point", {}, mu + 0.01),
             ("Frais annuels +0,5 point", {"fee_annual": p.fee_annual + 0.005}, mu),
             ("Versement −20 %", {"monthly": p.monthly * 0.8}, mu)]
    if p.years > 3:
        cases.append(("Horizon −3 ans", {"years": p.years - 3, "horizons": (p.years - 3,)}, mu))
    rows = []
    for label, change, m in cases:
        args = {**base, **change}
        pj = project(mu=m, sigma=sigma, **args)
        r = pj.resume.loc[args["years"]]
        rows.append({"Scénario": label, "Médian": r["Médian"], "Défavorable (10 %)": r["Pessimiste (10 %)"],
                     "Probabilité d'atteindre l'objectif": pj.prob_atteindre(p.goal)})
    df = pd.DataFrame(rows).set_index("Scénario")
    df["Écart du médian"] = df["Médian"] - df.loc["Hypothèses de base", "Médian"]
    return df
