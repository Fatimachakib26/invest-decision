"""Nettoyage des cours de change et conversion des prix dans la devise de l'investisseur."""
from __future__ import annotations

import pandas as pd


def clean_fx(s: pd.Series, threshold: float = 0.015) -> pd.Series:
    """Supprime les pics isolés d'un cours de change (erreurs de cotation) :
    un point qui s'écarte de plus de `threshold` de la médiane centrée sur 5 séances
    est remplacé par la dernière valeur valide (report vers l'avant uniquement)."""
    s = s.dropna()
    med = s.rolling(5, center=True, min_periods=1).median()
    return s.mask((s / med - 1).abs() > threshold).ffill().dropna()


def fx_rate(legs: tuple[tuple[str, int], ...], quotes: pd.DataFrame) -> pd.Series:
    """Cours de conversion = Π cours^puissance (cours nettoyés, dates communes)."""
    parts = [clean_fx(quotes[tk]) ** power for tk, power in legs]
    df = pd.concat(parts, axis=1).sort_index().ffill(limit=3).dropna()
    return df.prod(axis=1)


def to_currency(prices: pd.DataFrame, asset_ccy: dict[str, str], rates: dict[str, pd.Series],
                target: str) -> pd.DataFrame:
    """Exprime chaque série de prix dans `target` : prix × cours (devise de l'actif → cible).
    Le cours est reporté vers l'avant (jours fériés différents), jamais vers l'arrière."""
    out = {}
    for t in prices.columns:
        ccy = asset_ccy.get(t, target)
        s = prices[t]
        if ccy != target:
            if ccy not in rates:
                raise ValueError(f"Cours de change {ccy} → {target} manquant pour {t}.")
            rate = rates[ccy]
            s = s * rate.reindex(s.index.union(rate.index)).sort_index().ffill().reindex(s.index)
        out[t] = s
    return pd.DataFrame(out).dropna(how="any")


def money_market(index: pd.DatetimeIndex, rate: float, start: float = 100.0) -> pd.Series:
    """Placement monétaire synthétique : valeur = 100 × (1 + taux)^(jours / 365)."""
    days = (index - index[0]).days.to_numpy()
    return pd.Series(start * (1 + rate) ** (days / 365), index=index)
