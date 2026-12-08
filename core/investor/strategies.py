"""
Stratégies proposées selon le profil.

Trois stratégies, toutes dans les bornes par classe d'actifs du profil :
  1. « Sécurité »   : variance minimale (Markowitz) ;
  2. « Rendement »  : Sharpe maximal avec des rendements espérés MODÉRÉS
                      (50 % historique + 50 % hypothèse de long terme par classe) ;
  3. « Simplicité » : répartition fixe par classe, poids égaux dans chaque classe
                      (le 1/N, difficile à battre hors échantillon : DeMiguel et al., 2009).

Recommandation [sans biais d'anticipation] : tests historiques DÉCALÉS (plusieurs
fenêtres successives). Pour chaque fenêtre, poids estimés sur les données
antérieures, figés, puis appliqués à la fenêtre (frais déduits). On compte la
fréquence à laquelle chaque stratégie arrive en tête et on regarde ses résultats
médians et défavorables. Une stratégie n'est recommandée que si elle domine
clairement ; sinon plusieurs options sont présentées.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from core.investor.markets import LONG_TERM_RETURN
from core.investor.profile import ProfileDef
from core.portfolio import buy_and_hold_returns, max_drawdown

PPY = 252
NAMES = {"securite": "Sécurité", "rendement": "Rendement", "simplicite": "Simplicité"}
# Options simples de comparaison (jamais recommandées : repères)
REFERENCES = {"equipondere": "Part égale dans chaque placement", "sans_risque": "Placement sans risque"}
ALL_NAMES = NAMES | REFERENCES
METHODS = {
    "securite": "Variance minimale de Markowitz : la combinaison la moins volatile possible dans les limites du profil.",
    "rendement": "Sharpe maximal : le meilleur rendement par unité de risque, avec des rendements espérés modérés "
                 "(moitié historique, moitié hypothèse de long terme) pour ne pas surestimer le passé.",
    "simplicite": "Répartition fixe par classe d'actifs, à poids égaux dans chaque classe : simple, robuste, "
                  "sans dépendre d'estimations fragiles.",
}


def expected_returns(hist_mu: pd.Series, class_of: dict[str, str], weight_hist: float = 0.5) -> pd.Series:
    """μ modéré = w × μ historique + (1 − w) × rendement de long terme de la classe."""
    lt = pd.Series({t: LONG_TERM_RETURN[class_of[t]] for t in hist_mu.index})
    return weight_hist * hist_mu + (1 - weight_hist) * lt


def class_targets(bounds: dict, present: list[str]) -> dict[str, float]:
    """Milieu des bornes de chaque classe présente, ramené à 100 % sans sortir des bornes."""
    lo = {c: bounds[c][0] for c in present}
    hi = {c: bounds[c][1] for c in present}
    x = {c: (lo[c] + hi[c]) / 2 for c in present}
    for _ in range(50):
        gap = 1 - sum(x.values())
        if abs(gap) < 1e-12:
            break
        free = [c for c in present if (gap > 0 and x[c] < hi[c] - 1e-12) or (gap < 0 and x[c] > lo[c] + 1e-12)]
        if not free:
            raise ValueError("Les bornes par classe ne permettent pas d'investir 100 %.")
        for c in free:
            x[c] = min(hi[c], max(lo[c], x[c] + gap / len(free)))
    return x


def simple_weights(assets: list[str], class_of: dict[str, str], bounds: dict, caps: dict[str, float]) -> pd.Series:
    present = sorted({class_of[a] for a in assets})
    targets = class_targets(bounds, present)
    w = pd.Series(0.0, index=assets)
    for c in present:
        members = [a for a in assets if class_of[a] == c]
        alloc, todo = targets[c], members[:]
        while todo:  # répartition égale, en respectant le plafond de chaque actif
            share = alloc / len(todo)
            capped = [a for a in todo if caps[a] < share - 1e-12]
            if not capped:
                for a in todo:
                    w[a] += share
                break
            for a in capped:
                w[a] += caps[a]
                alloc -= caps[a]
                todo.remove(a)
    return w / w.sum()


def optimize(mu: pd.Series, cov: pd.DataFrame, rf: float, objective: str, class_of: dict[str, str], bounds: dict,
             caps: dict[str, float], vol_max: float | None = None) -> tuple[pd.Series, bool]:
    """SLSQP : Σw = 1, 0 ≤ wᵢ ≤ plafondᵢ, minimum ≤ Σ(classe) ≤ maximum, σ ≤ vol_max (si possible).
    Renvoie (poids, contrainte de volatilité respectée)."""
    assets = list(mu.index)
    m, S = mu.to_numpy(), cov.loc[assets, assets].to_numpy()
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    for c in sorted({class_of[a] for a in assets}):
        idx = [i for i, a in enumerate(assets) if class_of[a] == c]
        lo, hi = bounds[c]
        cons += [{"type": "ineq", "fun": lambda w, i=idx, v=lo: w[i].sum() - v},
                 {"type": "ineq", "fun": lambda w, i=idx, v=hi: v - w[i].sum()}]
    if objective == "min_variance":
        fun = lambda w: w @ S @ w  # noqa: E731
    else:
        fun = lambda w: -(w @ m - rf) / np.sqrt(w @ S @ w)  # noqa: E731
    x0 = simple_weights(assets, class_of, bounds, caps).to_numpy()
    bnds = [(0.0, caps[a]) for a in assets]
    tries = [cons + [{"type": "ineq", "fun": lambda w: vol_max**2 - w @ S @ w}]] if vol_max else []
    for c in [*tries, cons]:
        res = minimize(fun, x0, method="SLSQP", bounds=bnds, constraints=c, options={"ftol": 1e-12, "maxiter": 1000})
        w = np.clip(res.x, 0, None)
        if res.success and abs(w.sum() - 1) < 1e-6 and all(k["fun"](w) > -1e-6 for k in c):
            w = pd.Series(w / w.sum(), index=assets)
            return w, vol_max is None or float(np.sqrt(w @ S @ w)) <= vol_max + 1e-6
    raise ValueError("Aucune répartition ne respecte à la fois les limites du profil et les plafonds par actif.")


def weights_for(key: str, returns: pd.DataFrame, rf: float, profile: ProfileDef, class_of: dict[str, str],
                caps: dict[str, float]) -> tuple[pd.Series, bool]:
    if key == "simplicite":
        w = simple_weights(list(returns.columns), class_of, profile.bornes, caps)
        return w, True
    cov = returns.cov() * PPY
    mu = expected_returns(returns.mean() * PPY, class_of)
    obj = "min_variance" if key == "securite" else "max_sharpe"
    return optimize(mu, cov, rf, obj, class_of, profile.bornes, caps, profile.vol_max)


def stats(r: pd.Series, rf: float) -> dict:
    n = len(r)
    ann = float((1 + r).prod() ** (PPY / n) - 1) if n else np.nan
    vol = float(r.std(ddof=1) * np.sqrt(PPY))
    return {"rendement": ann, "volatilite": vol, "sharpe": (ann - rf) / vol if vol > 0 else np.nan,
            "drawdown": max_drawdown(r)}


def net_of_costs(r: pd.Series, weights: pd.Series, costs: dict | None, foreign: dict[str, bool] | None) -> pd.Series:
    """Rendements après frais : frais d'achat et de change payés le premier jour sur le montant investi
    (change seulement sur la part en devise étrangère), frais annuels prélevés chaque jour (taux / 252)."""
    if not costs:
        return r
    share_fx = float(sum(w for t, w in weights.items() if (foreign or {}).get(t, False)))
    out = r - costs.get("annuels", 0.0) / PPY
    entry = costs.get("achat", 0.0) + costs.get("change", 0.0) * share_fx
    out.iloc[0] = (1 + out.iloc[0]) * (1 - entry) - 1
    return out


@dataclass
class StrategyResult:
    cle: str
    poids: pd.Series                 # poids à investir (estimés sur les données récentes)
    rendement_attendu: float         # μ modéré du portefeuille (hypothèse)
    volatilite: float                # σ estimée
    vol_respectee: bool
    resume: dict = field(default_factory=dict)     # synthèse des tests historiques décalés

    @property
    def nom(self) -> str:
        return NAMES[self.cle]


@dataclass
class Proposal:
    strategies: list[StrategyResult]
    recommandee: str | None          # None : aucune stratégie ne domine clairement
    options: list[str]               # stratégies présentées (ordre conseillé)
    defaut: str                      # choix présélectionné
    raisons: list[str]
    fenetres: pd.DataFrame           # un résultat par fenêtre de test et par stratégie
    synthese: pd.DataFrame           # une ligne par stratégie
    debut_test: pd.Timestamp
    fin_test: pd.Timestamp
    n_fenetres: int


def walk_forward(returns: pd.DataFrame, rf: float, profile: ProfileDef, class_of: dict[str, str],
                 caps: dict[str, float], est_years: int = 4, test_years: int = 2, step_months: int = 6,
                 costs: dict | None = None, foreign: dict[str, bool] | None = None) -> pd.DataFrame:
    """Tests historiques décalés [no look-ahead] : pour chaque fenêtre, poids estimés sur les
    `est_years` années PRÉCÉDENTES, figés, puis appliqués (achat puis conservation, frais déduits)
    aux `test_years` années suivantes. Les fenêtres avancent de `step_months` mois ; la dernière
    se termine à la dernière date disponible."""
    returns = returns.dropna()
    n_est, n_test, step = est_years * PPY, test_years * PPY, step_months * 21
    if len(returns) < n_est + n_test:
        raise ValueError(f"Historique trop court pour les tests décalés (au moins {est_years + test_years} ans requis).")
    starts = list(range(len(returns) - n_test, n_est - 1, -step))[::-1]
    rows = []
    for k, s0 in enumerate(starts):
        train, test = returns.iloc[s0 - n_est:s0], returns.iloc[s0:s0 + n_test]
        # Repères : part égale dans chaque placement du choix, et taux sans risque
        w_eq = pd.Series(1 / test.shape[1], index=test.columns)
        r_eq = net_of_costs(buy_and_hold_returns(test, w_eq), w_eq, costs, foreign)
        rows.append({"Fenêtre": k + 1, "Début": test.index[0], "Fin": test.index[-1], "Stratégie": "equipondere",
                     **stats(r_eq, rf), "dans_profil": False})
        rows.append({"Fenêtre": k + 1, "Début": test.index[0], "Fin": test.index[-1], "Stratégie": "sans_risque",
                     "rendement": rf, "volatilite": 0.0, "sharpe": 0.0, "drawdown": 0.0, "dans_profil": True})
        for key in NAMES:
            w, _ = weights_for(key, train, rf, profile, class_of, caps)
            r = net_of_costs(buy_and_hold_returns(test, w), w, costs, foreign)
            st_ = stats(r, rf)
            rows.append({"Fenêtre": k + 1, "Début": test.index[0], "Fin": test.index[-1], "Stratégie": key, **st_,
                         "dans_profil": st_["volatilite"] <= profile.vol_max * 1.15
                         and st_["drawdown"] >= -profile.perte_max * 1.25})
    df = pd.DataFrame(rows)
    strat = df[df["Stratégie"].isin(NAMES)]
    best = strat.loc[strat.groupby("Fenêtre")["sharpe"].idxmax(), ["Fenêtre", "Stratégie"]].set_index("Fenêtre")["Stratégie"]
    df["en_tete"] = df["Stratégie"] == df["Fenêtre"].map(best)
    return df


def summarize(windows: pd.DataFrame) -> pd.DataFrame:
    g = windows.groupby("Stratégie", sort=False)
    return pd.DataFrame({
        "en_tete": g["en_tete"].mean(),
        "sharpe_median": g["sharpe"].median(),
        "rendement_median": g["rendement"].median(),
        "rendement_defavorable": g["rendement"].quantile(0.10),
        "pire_rendement": g["rendement"].min(),
        "pire_baisse": g["drawdown"].min(),
        "volatilite_mediane": g["volatilite"].median(),
        "dans_profil": g["dans_profil"].mean(),
    })


def choose(summary: pd.DataFrame, profile: ProfileDef, dominance: float = 0.6) -> tuple[str | None, list[str], str, list[str]]:
    """Recommande une stratégie seulement si elle domine clairement :
    en tête dans au moins `dominance` des fenêtres, meilleur Sharpe médian et cas défavorable
    au moins aussi bon (à 1 point près) que les autres, parmi les stratégies qui restent dans le
    risque du profil dans au moins la moitié des fenêtres. Sinon : plusieurs options.
    Les repères (équipondéré, sans risque) ne sont jamais recommandés."""
    summary = summary[summary.index.isin(NAMES)]
    eligible = summary[summary["dans_profil"] >= 0.5]
    raisons = []
    if eligible.empty:
        safest = summary["volatilite_mediane"].idxmin()
        raisons.append("Aucune stratégie ne reste dans le risque de votre profil dans la majorité des périodes "
                       f"testées : la moins volatile ({NAMES[safest]}) est présélectionnée par prudence.")
        return None, [safest], safest, raisons
    excl = [NAMES[k] for k in summary.index if k not in eligible.index]
    if excl:
        raisons.append(f"Écartée(s) car trop risquée(s) pour votre profil dans la majorité des périodes : {', '.join(excl)}.")
    order = list(eligible.sort_values("sharpe_median", ascending=False).index)
    lead = eligible["en_tete"].idxmax()
    dominant = (eligible.loc[lead, "en_tete"] >= dominance and lead == order[0]
                and all(eligible.loc[lead, "rendement_defavorable"] >= eligible.loc[k, "rendement_defavorable"] - 0.01
                        for k in eligible.index))
    if dominant:
        raisons.append(f"{NAMES[lead]} arrive en tête dans {eligible.loc[lead, 'en_tete']:.0%} des périodes testées, "
                       "avec le meilleur Sharpe médian et un cas défavorable au moins aussi bon que les autres.")
        return lead, [lead] + [k for k in order if k != lead], lead, raisons
    raisons.append("Aucune stratégie ne domine clairement : le classement change selon la période. Les options "
                   "ci-dessous sont comparables ; choisissez selon votre tolérance aux baisses (cas défavorable).")
    return None, order, order[0], raisons


def propose(returns: pd.DataFrame, rf: float, profile: ProfileDef, class_of: dict[str, str],
            caps: dict[str, float], est_years: int = 4, test_years: int = 2, step_months: int = 6,
            costs: dict | None = None, foreign: dict[str, bool] | None = None) -> Proposal:
    """Construit les 3 stratégies, les teste sur plusieurs périodes décalées et conclut prudemment."""
    returns = returns.dropna()
    wf = walk_forward(returns, rf, profile, class_of, caps, est_years, test_years, step_months, costs, foreign)
    summ = summarize(wf)
    reco, options, defaut, raisons = choose(summ, profile)
    raisons.append(f"{wf['Fenêtre'].nunique()} périodes de test de {test_years} ans, décalées de {step_months} mois ; "
                   f"chaque fois, poids calculés avec les {est_years} années précédentes uniquement, puis figés ; "
                   "frais d'achat, de change et annuels déduits.")
    recent = returns.iloc[-5 * PPY:]
    cov = recent.cov() * PPY
    mu = expected_returns(recent.mean() * PPY, class_of)
    results = []
    for key in NAMES:
        w, ok = weights_for(key, recent, rf, profile, class_of, caps)
        results.append(StrategyResult(key, w, float(w @ mu), float(np.sqrt(w @ cov @ w)), ok, summ.loc[key].to_dict()))
    return Proposal(results, reco, options, defaut, raisons, wf, summ, wf["Début"].min(), wf["Fin"].max(),
                    int(wf["Fenêtre"].nunique()))
