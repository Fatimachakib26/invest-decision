"""
Aide au choix des actions (note sur 100), calcul du nombre de titres à acheter
et suivi de l'écart à l'allocation choisie.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

PPY = 252
# Poids des critères selon le profil (somme = 1)
CRITERIA_WEIGHTS = {
    "conservateur": {"Rendement": 0.10, "Risque": 0.30, "Baisse maximale": 0.30, "Valorisation": 0.15, "Diversification": 0.15},
    "modere": {"Rendement": 0.20, "Risque": 0.20, "Baisse maximale": 0.20, "Valorisation": 0.20, "Diversification": 0.20},
    "agressif": {"Rendement": 0.35, "Risque": 0.10, "Baisse maximale": 0.10, "Valorisation": 0.20, "Diversification": 0.25},
}


# Barèmes absolus : (valeur pour 0/100, valeur pour 100/100) — interpolation linéaire, bornée.
ABSOLUTE = {
    "Rendement": ("Rendement annualisé", 0.0, 0.20),
    "Risque": ("Volatilité", 0.50, 0.15),
    "Baisse maximale": ("Plus forte baisse", -0.60, -0.15),
    "Valorisation": ("PER", 40.0, 10.0),
    "Diversification": ("Corrélation avec le cœur", 0.90, 0.30),
}
EXPLAIN = {
    "Rendement": "rendement annualisé : 0/100 à 0 % ou moins, 100/100 à 20 % ou plus",
    "Risque": "volatilité annuelle : 100/100 à 15 % ou moins, 0/100 à 50 % ou plus",
    "Baisse maximale": "plus forte baisse : 100/100 si moins de 15 %, 0/100 au-delà de 60 %",
    "Valorisation": "PER : 100/100 à 10 ou moins, 0/100 à 40 ou plus ; absent ou négatif → non noté",
    "Diversification": "corrélation avec les fonds du portefeuille : 100/100 à 0,3 ou moins, 0/100 à 0,9 ou plus",
}


def _rank(x: pd.Series, higher_is_better: bool) -> pd.Series:
    """Rang de 0 à 100 parmi les candidates (valeur manquante → manquante)."""
    r = x.rank(pct=True, ascending=higher_is_better)
    if x.notna().sum() > 1 and r.max() > r.min():
        r = (r - r.min()) / (r.max() - r.min())
    elif x.notna().sum() >= 1:
        r = r * 0 + 0.5
    return 100 * r


def _absolute(x: pd.Series, zero: float, hundred: float) -> pd.Series:
    return (100 * (x - zero) / (hundred - zero)).clip(0, 100)


def score_stocks(stock_returns: pd.DataFrame, core_returns: pd.Series, pe: dict[str, float | None],
                 profile: str) -> pd.DataFrame:
    """Note de chaque action sur 100 (aide à la COMPARAISON, pas un signal d'achat).

    Pour chaque critère : note RELATIVE (rang parmi les actions proposées) et note ABSOLUE
    (barème fixe, voir ABSOLUTE) ; la sous-note est leur moyenne. La note finale est la moyenne
    des sous-notes pondérée selon le profil, calculée sur les SEULS critères disponibles :
    une donnée manquante n'est jamais remplacée par une note neutre, elle est signalée.
    `df.attrs` contient la période et le nombre d'observations utilisées.
    """
    r = stock_returns.dropna()
    n = len(r)
    raw = pd.DataFrame({
        "Rendement annualisé": (1 + r).prod() ** (PPY / n) - 1,
        "Volatilité": r.std(ddof=1) * np.sqrt(PPY),
        "Plus forte baisse": ((1 + r).cumprod() / (1 + r).cumprod().cummax() - 1).min(),
        "PER": pd.Series({t: (pe.get(t) if pe.get(t) and pe.get(t) > 0 else np.nan) for t in r.columns}, dtype=float),
        "Corrélation avec le cœur": r.corrwith(core_returns.reindex(r.index)),
    })
    better_high = {"Rendement": True, "Risque": False, "Baisse maximale": True, "Valorisation": False,
                   "Diversification": False}
    out = pd.DataFrame(index=raw.index)
    for k, (col, zero, hundred) in ABSOLUTE.items():
        out[f"{k} (relative)"] = _rank(raw[col], better_high[k])
        out[f"{k} (absolue)"] = _absolute(raw[col], zero, hundred)
        out[k] = (out[f"{k} (relative)"] + out[f"{k} (absolue)"]) / 2
    w = pd.Series(CRITERIA_WEIGHTS[profile])
    subs = out[list(w.index)]
    avail = subs.notna()
    out.insert(0, "Note /100", (subs.fillna(0) * w).sum(axis=1) / (avail * w).sum(axis=1))
    out["Données manquantes"] = [", ".join(f"{k} ({ABSOLUTE[k][0]})" for k in w.index if not avail.loc[t, k])
                                 for t in out.index]
    out = pd.concat([out, raw], axis=1).sort_values("Note /100", ascending=False)
    out.attrs.update(debut=r.index[0], fin=r.index[-1], observations=n)
    return out


def criteria_table(row: pd.Series, profile: str) -> pd.DataFrame:
    """Détail d'une action : sous-notes et leurs raisons, AVANT le score total."""
    fmt = {"Rendement": lambda v: f"{v:+.1%}", "Risque": lambda v: f"{v:.1%}", "Baisse maximale": lambda v: f"{v:.1%}",
           "Valorisation": lambda v: f"{v:.1f}", "Diversification": lambda v: f"{v:.2f}"}
    rows = []
    for k, (col, *_r) in ABSOLUTE.items():
        v = row[col]
        rows.append({"Critère": k, "Donnée": col, "Valeur": "manquante" if pd.isna(v) else fmt[k](v).replace(".", ","),
                     "Note relative": row[f"{k} (relative)"], "Note absolue": row[f"{k} (absolue)"],
                     "Sous-note": row[k], "Poids (profil)": CRITERIA_WEIGHTS[profile][k],
                     "Barème absolu": EXPLAIN[k]})
    return pd.DataFrame(rows)


def reasons(row: pd.Series) -> str:
    """Points forts et points faibles d'une action, en clair (sous-notes ≥ 67 ou ≤ 33)."""
    good, bad = [], []
    for k, label_good, label_bad in [
            ("Rendement", "bon rendement passé", "rendement passé faible"),
            ("Risque", "peu volatile", "très volatile"),
            ("Baisse maximale", "baisses limitées", "fortes baisses passées"),
            ("Valorisation", "valorisation raisonnable", "valorisation élevée (PER)"),
            ("Diversification", "diversifie bien le portefeuille", "suit de près le marché")]:
        if pd.isna(row[k]):
            continue
        if row[k] >= 67:
            good.append(label_good)
        elif row[k] <= 33:
            bad.append(label_bad)
    txt = ("Points forts : " + ", ".join(good) + ". ") if good else ""
    txt += ("Points faibles : " + ", ".join(bad) + ". ") if bad else ""
    if row.get("Données manquantes"):
        txt += f"Non noté faute de données : {row['Données manquantes']}."
    return txt.strip()


def allocate(amount: float, weights: pd.Series, prices: pd.Series, fee_buy: float) -> pd.DataFrame:
    """Nombre ENTIER de titres à acheter pour chaque actif, frais d'achat déduits ;
    le reliquat reste en liquidités."""
    if amount <= 0:
        raise ValueError("Le montant à investir doit être positif.")
    budget = amount * weights
    px = prices.reindex(weights.index)
    qty = np.floor(budget * (1 - fee_buy) / px)
    # Reliquat : une part de plus, tour à tour, à l'actif le plus en retard sur sa cible
    # (s'il manque au moins la moitié d'une part et que le reliquat suffit).
    cash = amount - (qty * px).sum() * (1 + fee_buy)
    while True:
        gap = budget * (1 - fee_buy) - qty * px
        ok = (gap >= 0.5 * px) & (px * (1 + fee_buy) <= cash + 1e-9)
        if not ok.any():
            break
        t = (gap / px)[ok].idxmax()
        qty[t] += 1
        cash -= px[t] * (1 + fee_buy)
    cost = qty * px
    df = pd.DataFrame({"Poids cible": weights, "Montant prévu": budget, "Prix d'un titre": px,
                       "Nombre de titres": qty.astype(int), "Coût des titres": cost, "Frais d'achat": cost * fee_buy})
    df["Poids réel"] = df["Coût des titres"] / amount
    return df


def drift(weights: pd.Series, prices_since: pd.DataFrame) -> pd.DataFrame:
    """Poids actuels d'un portefeuille acheté à la première date de `prices_since`
    et conservé sans rééquilibrage : wᵢ × Pᵢ(t)/Pᵢ(0), renormalisé."""
    p = prices_since[weights.index].dropna()
    growth = p.iloc[-1] / p.iloc[0]
    now = weights * growth
    now = now / now.sum()
    return pd.DataFrame({"Poids choisi": weights, "Poids actuel": now, "Écart": now - weights})
