"""
Projection de l'épargne (Monte-Carlo), scénarios de hausse ou de baisse,
et vérification des risques, en montant dans la devise de l'investisseur.

Aucun résultat n'est une promesse : on montre une FOURCHETTE (10 % des cas
pires, cas médian, 10 % des cas meilleurs) selon deux méthodes (loi normale et
rééchantillonnage historique), et des baisses réellement observées.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import CRISES
from core.portfolio import max_drawdown

PPY = 252


@dataclass
class Projection:
    methode: str
    mensuel: pd.DataFrame            # par mois : Versé, P10, P50, P90, Frais (médian)
    resume: pd.DataFrame             # par horizon : versé, frais, pessimiste, médian, optimiste, réel, P(perte)
    frais_achat: float               # frais d'achat sur tout le plan (certains)
    frais_annuels: float             # frais annuels cumulés (trajectoire médiane), sur l'horizon choisi
    finales: np.ndarray | None = None    # valeur de chaque trajectoire à l'horizon choisi
    retraits: float = 0.0                # total retiré sur l'horizon choisi (si retraits)

    def prob_atteindre(self, objectif: float) -> float:
        """Part des trajectoires SIMULÉES qui atteignent l'objectif : probabilité conditionnelle au modèle."""
        return float((self.finales >= objectif).mean()) if self.finales is not None and objectif > 0 else float("nan")


def _simulate(log_r: np.ndarray, methode: str, initial: float, monthly: float, years: int, fee_buy: float,
              fee_annual: float, inflation: float, horizons: tuple[int, ...], withdraw: float = 0.0,
              withdraw_from: int = 0) -> Projection:
    """Chaque mois : V ← V × exp(r) ; frais annuels V × taux/12 prélevés ; versement × (1 − frais d'achat) ;
    puis retrait mensuel (à partir de l'année `withdraw_from`), limité à la valeur disponible."""
    n_paths, n = log_r.shape
    v = np.full(n_paths, initial * (1 - fee_buy))
    fees = np.full(n_paths, initial * fee_buy)
    out = np.zeros(n_paths)
    paths, fee_paths = np.empty((n_paths, n)), np.empty((n_paths, n))
    for k in range(n):
        v = v * np.exp(log_r[:, k])
        f = v * fee_annual / 12
        v = v - f + monthly * (1 - fee_buy)
        fees = fees + f + monthly * fee_buy
        if withdraw > 0 and k >= 12 * withdraw_from:
            take = np.minimum(withdraw, np.maximum(v, 0))
            v, out = v - take, out + take
        paths[:, k], fee_paths[:, k] = v, fees
    months = np.arange(1, n + 1)
    paid = initial + monthly * months
    df = pd.DataFrame({"Versé": paid, "P10": np.percentile(paths, 10, axis=0), "P50": np.percentile(paths, 50, axis=0),
                       "P90": np.percentile(paths, 90, axis=0), "Frais": np.median(fee_paths, axis=0)},
                      index=pd.Index(months, name="Mois"))
    rows = []
    for h in sorted({*horizons, years}):
        k = 12 * h - 1
        rows.append({"Horizon (années)": h, "Total versé": paid[k], "Frais payés (médian)": df["Frais"].iloc[k],
                     "Pessimiste (10 %)": df["P10"].iloc[k], "Médian": df["P50"].iloc[k],
                     "Optimiste (90 %)": df["P90"].iloc[k],
                     "Médian en pouvoir d'achat actuel": df["P50"].iloc[k] / (1 + inflation) ** h,
                     "Probabilité de finir sous le total versé": float((paths[:, k] < paid[k]).mean())})
    total_paid = initial + monthly * 12 * years
    annual = float(df["Frais"].iloc[12 * years - 1] - fee_buy * total_paid)
    withdrawn = float(withdraw * max(0, 12 * years - 12 * withdraw_from)) if withdraw > 0 else 0.0
    return Projection(methode, df, pd.DataFrame(rows).set_index("Horizon (années)"), fee_buy * total_paid, annual,
                      paths[:, 12 * years - 1].copy(), withdrawn)


def _check(initial: float, monthly: float, years: int) -> None:
    if initial < 0 or monthly < 0 or years < 1:
        raise ValueError("Montants positifs et horizon d'au moins 1 an requis.")


def project(initial: float, monthly: float, years: int, mu: float, sigma: float, fee_buy: float = 0.0,
            fee_annual: float = 0.0, inflation: float = 0.0, n_paths: int = 2000, seed: int = 42,
            horizons: tuple[int, ...] = (5, 10, 20), withdraw: float = 0.0, withdraw_from: int = 0) -> Projection:
    """Méthode 1 — loi normale : rendements logarithmiques mensuels indépendants,
    r ~ N((μ − σ²/2)/12, σ/√12). Limite : sous-estime les chutes extrêmes et les périodes agitées."""
    _check(initial, monthly, years)
    n = 12 * max(years, *horizons)
    rng = np.random.default_rng(seed)
    r = rng.normal((mu - sigma**2 / 2) / 12, sigma / np.sqrt(12), size=(n_paths, n))
    return _simulate(r, "Loi normale", initial, monthly, years, fee_buy, fee_annual, inflation, horizons,
                     withdraw, withdraw_from)


def monthly_log_returns(daily: pd.Series) -> pd.Series:
    return np.log((1 + daily).resample("ME").prod()).iloc[:-1] if len(daily) else pd.Series(dtype=float)


def bootstrap_project(daily_returns: pd.Series, initial: float, monthly: float, years: int, mu: float,
                      fee_buy: float = 0.0, fee_annual: float = 0.0, inflation: float = 0.0, block: int = 6,
                      n_paths: int = 2000, seed: int = 42, horizons: tuple[int, ...] = (5, 10, 20),
                      recenter: bool = True, withdraw: float = 0.0, withdraw_from: int = 0) -> Projection:
    """Méthode 2 — rééchantillonnage historique par blocs : on tire au hasard des BLOCS de `block`
    mois consécutifs de l'historique réel du portefeuille. Les chutes extrêmes et l'enchaînement de
    mauvais mois (dépendance) observés sont conservés.
    `recenter` : la moyenne est ramenée au rendement espéré modéré μ (même centre que la méthode 1),
    pour ne pas projeter dans l'avenir la seule moyenne de la période passée.
    Limite : ne contient que ce qui s'est déjà produit dans l'historique disponible."""
    _check(initial, monthly, years)
    m = monthly_log_returns(daily_returns).to_numpy()
    if len(m) < 2 * block:
        raise ValueError("Historique trop court pour le rééchantillonnage.")
    if recenter:
        sigma = m.std(ddof=1) * np.sqrt(12)
        m = m - m.mean() + (mu - sigma**2 / 2) / 12
    n = 12 * max(years, *horizons)
    rng = np.random.default_rng(seed)
    n_blocks = -(-n // block)
    starts = rng.integers(0, len(m), size=(n_paths, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % len(m)   # blocs circulaires
    r = m[idx.reshape(n_paths, -1)[:, :n]]
    return _simulate(r, "Rééchantillonnage historique", initial, monthly, years, fee_buy, fee_annual, inflation,
                     horizons, withdraw, withdraw_from)


def fx_effect(rate: pd.Series, foreign_share: float, amount: float) -> pd.DataFrame:
    """Effet sur le portefeuille d'une variation du cours de change (devise étrangère → devise de
    l'investisseur) : variation × part en devise étrangère. Scénarios ±10 % et variations sur 12 mois
    observées dans l'historique du cours."""
    y = (rate / rate.shift(252) - 1).dropna()
    rows = [("Le dirham (ou votre devise) se renforce de 10 %", -0.10),
            ("Variation défavorable observée (1 année sur 20)", float(y.quantile(0.05))),
            ("Variation médiane observée", float(y.median())),
            ("Variation favorable observée (1 année sur 20)", float(y.quantile(0.95))),
            ("Le dirham (ou votre devise) s'affaiblit de 10 %", 0.10)]
    return pd.DataFrame([{"Scénario": s, "Variation du cours": v, "Effet sur le portefeuille": v * foreign_share,
                          "Montant": amount * v * foreign_share} for s, v in rows]).set_index("Scénario")


def one_year_scenarios(r: pd.Series, amount: float) -> pd.DataFrame:
    """Gains ou pertes sur 12 mois observés dans l'historique du portefeuille (fenêtres glissantes)."""
    y = ((1 + r).rolling(PPY).apply(np.prod, raw=True) - 1).dropna()
    if y.empty:
        raise ValueError("Historique inférieur à un an.")
    rows = [("Pire année observée", y.min(), y.idxmin()),
            ("Mauvaise année (1 année sur 10 fait pire)", y.quantile(0.10), None),
            ("Année ordinaire (médiane)", y.median(), None),
            ("Bonne année (1 année sur 10 fait mieux)", y.quantile(0.90), None),
            ("Meilleure année observée", y.max(), y.idxmax())]
    return pd.DataFrame([{"Scénario": s, "Variation": v, "Gain ou perte": amount * v,
                          "Fin de la période": d} for s, v, d in rows]).set_index("Scénario")


def risk_report(r: pd.Series, amount: float) -> dict:
    """Baisses observées, converties en montant pour l'investissement prévu."""
    m = ((1 + r).rolling(21).apply(np.prod, raw=True) - 1).dropna()
    crises = []
    for label, a, b in CRISES:
        seg = r.loc[a:b]
        if len(seg) > 3:
            v = float((1 + seg).prod() - 1)
            crises.append({"Période": label, "Du": pd.Timestamp(a), "Au": pd.Timestamp(b), "Variation": v,
                           "Gain ou perte": amount * v})
    dd = max_drawdown(r)
    return {"var_mois": float(m.quantile(0.05)), "pire_mois": float(m.min()), "date_pire_mois": m.idxmin(),
            "drawdown": dd, "perte_drawdown": amount * dd, "crises": pd.DataFrame(crises),
            "debut": r.index[0], "fin": r.index[-1]}


def annual_rate(initial: float, monthly: float, years: int, final: float) -> float:
    """Rendement annuel équivalent : le taux qui mène des versements à la valeur finale.

    Chaque versement ne travaille qu'à partir de sa date : diviser le gain total par la durée le sous-estimerait."""
    def value(rate: float) -> float:
        g = (1 + rate) ** (1 / 12)
        return initial * g ** (12 * years) + monthly * sum(g ** (12 * years - k) for k in range(12 * years))
    low, high = -0.95, 1.0
    for _ in range(60):
        mid = (low + high) / 2
        low, high = (mid, high) if value(mid) < final else (low, mid)
    return (low + high) / 2
