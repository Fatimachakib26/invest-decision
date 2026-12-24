"""
Lecture de marché : performances par période, indicateurs techniques simples,
synthèse par classe d'actifs et phrases de lecture.

Fonctions pures (sans Streamlit) sur des cours de clôture quotidiens, déjà convertis
dans la devise de l'investisseur. Les données ne contiennent que des clôtures :
pas de chandeliers (ouverture, plus haut, plus bas) ni de volumes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

PPY = 252
ONE_YEAR = pd.DateOffset(years=1)
# Périodes d'affichage : libellé → décalage calendaire (None = tout l'historique)
RANGES = {"1M": pd.DateOffset(months=1), "3M": pd.DateOffset(months=3), "6M": pd.DateOffset(months=6),
          "YTD": "ytd", "1A": pd.DateOffset(years=1), "3A": pd.DateOffset(years=3), "5A": pd.DateOffset(years=5),
          "Max": None}
PERF_COLUMNS = {"1J": pd.DateOffset(days=1), "1S": pd.DateOffset(weeks=1), "1M": pd.DateOffset(months=1),
                "YTD": "ytd", "1A": pd.DateOffset(years=1), "5A": pd.DateOffset(years=5)}


def start_of(index: pd.DatetimeIndex, period) -> pd.Timestamp:
    """Première date de la période demandée (« YTD » : dernier cours de l'année précédente)."""
    last = index[-1]
    if period is None:
        return index[0]
    if period == "ytd":
        prev = index[index < pd.Timestamp(year=last.year, month=1, day=1)]
        return prev[-1] if len(prev) else index[0]
    target = last - period
    before = index[index <= target]
    return before[-1] if len(before) else index[0]


def window(prices: pd.DataFrame | pd.Series, label: str):
    """Cours restreints à une période de RANGES."""
    return prices.loc[start_of(prices.index, RANGES[label]):]


def change(series: pd.Series, period) -> float:
    s = series.dropna()
    if len(s) < 2:
        return float("nan")
    base = s.loc[start_of(s.index, period)]
    return float(s.iloc[-1] / base - 1)


def performance_table(prices: pd.DataFrame) -> pd.DataFrame:
    """Dernier cours, variations par période, volatilité et pire baisse sur un an."""
    rows = {}
    for t in prices.columns:
        s = prices[t].dropna()
        if len(s) < 2:
            continue
        one_year = s.loc[start_of(s.index, pd.DateOffset(years=1)):]
        r = one_year.pct_change().dropna()
        row = {"Dernier": float(s.iloc[-1])}
        row.update({k: change(s, p) for k, p in PERF_COLUMNS.items()})
        row["Volatilité 1A"] = float(r.std() * np.sqrt(PPY)) if len(r) > 5 else float("nan")
        row["Pire baisse 1A"] = float(drawdown(one_year).min())
        rows[t] = row
    return pd.DataFrame(rows).T


def rebase(prices: pd.DataFrame | pd.Series, base: float = 100.0):
    """Base 100 à la première date (pour comparer des actifs de prix différents)."""
    first = prices.bfill().iloc[0]
    return prices / first * base


def sma(series: pd.Series, n: int) -> pd.Series:
    return series.rolling(n, min_periods=n).mean()


def drawdown(series: pd.Series) -> pd.Series:
    """Baisse depuis le plus haut précédent (0 au sommet, négatif sinon)."""
    s = series.dropna()
    return s / s.cummax() - 1


def rolling_volatility(series: pd.Series, n: int = 63) -> pd.Series:
    return series.pct_change().rolling(n, min_periods=n).std() * np.sqrt(PPY)


def correlation(prices: pd.DataFrame, period=ONE_YEAR) -> pd.DataFrame:
    p = prices.loc[start_of(prices.index, period):]
    return p.pct_change().dropna(how="all").corr()


def trend_state(series: pd.Series) -> str:
    """État de tendance simple d'après les moyennes mobiles 50 et 200 jours."""
    s = series.dropna()
    if len(s) < 200:
        return "Historique court"
    last, m50, m200 = s.iloc[-1], sma(s, 50).iloc[-1], sma(s, 200).iloc[-1]
    if last > m50 > m200:
        return "Tendance haussière"
    if last < m50 < m200:
        return "Tendance baissière"
    return "Sans tendance nette"


def class_summary(perf: pd.DataFrame, classes: dict[str, str], period: str = "1A") -> pd.Series:
    """Variation moyenne par classe d'actifs (classe → moyenne des actifs de la classe)."""
    s = perf[period].dropna()
    groups = pd.Series({t: classes.get(t) for t in s.index}).dropna()
    return s[groups.index].groupby(groups).mean().sort_values(ascending=False)


def _p(x: float, d: int = 1) -> str:
    return f"{x * 100:+.{d}f}".replace(".", ",").replace("-", "−") + " %"


def market_reading(perf: pd.DataFrame, classes: dict[str, str], class_names: dict[str, str],
                   names: dict[str, str]) -> list[str]:
    """Quelques phrases de lecture du marché, tirées uniquement des chiffres affichés."""
    out = []
    cs = class_summary(perf, classes, "1A")
    if len(cs) >= 2:
        out.append(f"Sur un an, la famille au meilleur rendement est « {class_names.get(cs.index[0], cs.index[0])} » "
                   f"({_p(cs.iloc[0])} en moyenne), la plus faible « {class_names.get(cs.index[-1], cs.index[-1])} » "
                   f"({_p(cs.iloc[-1])}).")
    m = perf["1M"].dropna()
    if len(m):
        up = int((m > 0).sum())
        out.append(f"Sur un mois, {up} placement{'s' if up > 1 else ''} sur {len(m)} "
                   f"{'sont' if up > 1 else 'est'} en hausse.")
        best, worst = m.idxmax(), m.idxmin()
        out.append(f"Plus forte hausse sur un mois : {names.get(best, best)} ({_p(m[best])}) ; "
                   f"plus forte baisse : {names.get(worst, worst)} ({_p(m[worst])}).")
    dd = perf["Pire baisse 1A"].dropna()
    if len(dd) and dd.min() < -0.15:
        t = dd.idxmin()
        out.append(f"Attention : {names.get(t, t)} a perdu jusqu'à {_p(dd[t])} depuis son plus haut de l'année.")
    return out


def portfolio_value(weights: dict[str, float], prices: pd.DataFrame, start, amount: float) -> pd.Series:
    """Valeur d'un portefeuille acheté à `start` et conservé sans rééquilibrage."""
    w = pd.Series(weights, dtype=float)
    w = w[w.index.isin(prices.columns)]
    if w.empty:
        return pd.Series(dtype=float)
    w = w / w.sum()
    p = prices.loc[pd.Timestamp(start):, w.index].dropna()
    if p.empty:
        return pd.Series(dtype=float)
    return (p / p.iloc[0] * w).sum(axis=1) * amount


def trim_incomplete(prices: pd.DataFrame, natives: pd.DataFrame | None, share: float = 0.6) -> pd.DataFrame:
    """Retire les dernières séances où la plupart des cours d'origine n'ont pas encore été publiés
    (cours reportés de la veille) : sinon la variation « 1 jour » ne mesurerait que le change."""
    if natives is None or len(prices) < 3:
        return prices
    nat = natives.reindex(prices.index)
    end = len(prices)
    while end > 2:
        same = (nat.iloc[end - 1] == nat.iloc[end - 2]).mean()
        if same < share:
            break
        end -= 1
    return prices.iloc[:end]
