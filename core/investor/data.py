"""Nettoyage des cours de change et conversion des prix dans la devise de l'investisseur.

Règles [sans information future] :
- un point de change aberrant est repéré par rapport à la médiane des séances PRÉCÉDENTES
  uniquement, puis remplacé par la dernière valeur valide (report vers l'avant) ;
- le report vers l'avant est limité (MAX_FILL séances) : au-delà, la donnée reste manquante ;
- aucune interpolation entre deux dates ;
- chaque correction est tracée (date, valeur d'origine, valeur retenue, motif).
"""
from __future__ import annotations

import pandas as pd

MAX_FILL = 5   # séances au plus de report d'un cours (jours fériés différents, retards de cotation)


def clean_fx_report(s: pd.Series, threshold: float = 0.015, window: int = 5) -> tuple[pd.Series, pd.DataFrame]:
    """Cours nettoyé et journal des corrections. Un point qui s'écarte de plus de `threshold` de la
    médiane des `window` séances précédentes (non nettoyées) est remplacé par la dernière valeur
    retenue. Une vraie rupture durable (dévaluation) est acceptée dès que la médiane passée la rejoint."""
    s = s.dropna().sort_index()
    ref = s.shift(1).rolling(window, min_periods=3).median()
    bad = ((s / ref - 1).abs() > threshold) & ref.notna()
    clean = s.mask(bad).ffill(limit=MAX_FILL)
    log = pd.DataFrame({"Date": s.index[bad], "Valeur d'origine": s[bad].values, "Valeur retenue": clean[bad].values,
                        "Motif": f"écart > {threshold:.1%} à la médiane des {window} séances précédentes"})
    return clean.dropna(), log


def clean_fx(s: pd.Series, threshold: float = 0.015) -> pd.Series:
    return clean_fx_report(s, threshold)[0]


def fx_rate(legs: tuple[tuple[str, int], ...], quotes: pd.DataFrame, official: frozenset = frozenset()) -> pd.Series:
    """Cours de conversion = Π cours^puissance (dates communes).

    Les cours de Yahoo sont nettoyés de leurs pics erronés ; ceux des banques centrales (`official`) sont gardés
    tels quels : un filtre y effacerait de vrais mouvements (ex. euro, 23 janvier 2015)."""
    parts = [(quotes[tk].dropna() if tk in official else clean_fx(quotes[tk])) ** power for tk, power in legs]
    df = pd.concat(parts, axis=1).sort_index().ffill(limit=MAX_FILL).dropna()
    return df.prod(axis=1)


def to_currency(prices: pd.DataFrame, asset_ccy: dict[str, str], rates: dict[str, pd.Series],
                target: str) -> pd.DataFrame:
    """Exprime chaque série de prix dans `target` : prix × cours (devise de l'actif → cible).
    Le cours est reporté vers l'avant au plus MAX_FILL séances, jamais vers l'arrière ;
    les dates sans cours de change récent sont écartées (pas de conversion inventée)."""
    out = {}
    for t in prices.columns:
        ccy = asset_ccy.get(t, target)
        s = prices[t]
        if ccy != target:
            if ccy not in rates:
                raise ValueError(f"Cours de change {ccy} → {target} manquant pour {t}.")
            rate = rates[ccy]
            s = s * rate.reindex(s.index.union(rate.index)).sort_index().ffill(limit=MAX_FILL).reindex(s.index)
        out[t] = s
    return pd.DataFrame(out).dropna(how="any")


def money_market(index: pd.DatetimeIndex, rate: float, start: float = 100.0) -> pd.Series:
    """HYPOTHÈSE de placement monétaire (pas un produit réel) : valeur = 100 × (1 + taux)^(jours / 365).
    Le taux utilisé est une hypothèse de rendement, pas le rendement garanti d'un produit disponible."""
    days = (index - index[0]).days.to_numpy()
    return pd.Series(start * (1 + rate) ** (days / 365), index=index)
