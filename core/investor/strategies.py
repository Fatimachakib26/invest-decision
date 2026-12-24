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
from core.robust import estimate_cov

PPY = 252
COV_METHOD = "ledoit_wolf"   # covariance rétrécie (Ledoit-Wolf) : moins sensible aux erreurs d'estimation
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


class InfeasibleConstraints(ValueError):
    """Les bornes par classe et les plafonds par actif ne permettent pas d'investir 100 %."""


def check_feasibility(assets: list[str], class_of: dict[str, str], bounds: dict, caps: dict[str, float]) -> list[str]:
    """Problèmes qui rendent les contraintes impossibles (liste vide = faisable).
    Capacité d'une classe = min(maximum de la classe, somme des plafonds de ses actifs)."""
    present = sorted({class_of[a] for a in assets})
    problems = []
    cap_of = {}
    for c in present:
        lo, hi = bounds[c]
        room = sum(caps.get(a, 1.0) for a in assets if class_of[a] == c)
        cap_of[c] = min(hi, room)
        if room + 1e-9 < lo:
            problems.append(f"Classe « {c} » : minimum {lo:.0%} mais les plafonds de ses placements ne permettent "
                            f"que {room:.0%}.")
        if lo > hi + 1e-9:
            problems.append(f"Classe « {c} » : minimum {lo:.0%} supérieur au maximum {hi:.0%}.")
    lo_sum = sum(bounds[c][0] for c in present)
    cap_sum = sum(cap_of.values())
    if lo_sum > 1 + 1e-9:
        problems.append(f"Les minimums par classe totalisent {lo_sum:.0%} (> 100 %).")
    if cap_sum < 1 - 1e-9:
        problems.append(f"Les maximums atteignables totalisent {cap_sum:.0%} (< 100 %) : impossible d'investir "
                        "100 % sans dépasser une limite.")
    return problems


def class_targets(bounds: dict, present: list[str], capacity: dict[str, float] | None = None) -> dict[str, float]:
    """Milieu des bornes de chaque classe présente, ramené à 100 % sans sortir des bornes
    (ni de la capacité de la classe, si elle est fournie)."""
    lo = {c: bounds[c][0] for c in present}
    hi = {c: min(bounds[c][1], (capacity or {}).get(c, bounds[c][1])) for c in present}
    x = {c: min(hi[c], max(lo[c], (lo[c] + hi[c]) / 2)) for c in present}
    for _ in range(200):
        gap = 1 - sum(x.values())
        if abs(gap) < 1e-12:
            return x
        free = [c for c in present if (gap > 0 and x[c] < hi[c] - 1e-12) or (gap < 0 and x[c] > lo[c] + 1e-12)]
        if not free:
            break
        for c in free:
            x[c] = min(hi[c], max(lo[c], x[c] + gap / len(free)))
    if abs(1 - sum(x.values())) > 1e-9:
        raise InfeasibleConstraints("Les bornes par classe ne permettent pas d'investir 100 %.")
    return x


def simple_weights(assets: list[str], class_of: dict[str, str], bounds: dict, caps: dict[str, float]) -> pd.Series:
    """Répartition fixe par classe, poids égaux dans chaque classe, SANS renormalisation finale :
    chaque classe reçoit au plus ce que ses plafonds permettent, et l'excédent va aux autres classes
    dans leurs bornes. Lève InfeasibleConstraints si c'est impossible."""
    problems = check_feasibility(assets, class_of, bounds, caps)
    if problems:
        raise InfeasibleConstraints(" ".join(problems))
    present = sorted({class_of[a] for a in assets})
    capacity = {c: sum(caps.get(a, 1.0) for a in assets if class_of[a] == c) for c in present}
    targets = class_targets(bounds, present, capacity)
    w = pd.Series(0.0, index=assets)
    for c in present:
        alloc, todo = targets[c], [a for a in assets if class_of[a] == c]
        while todo and alloc > 1e-15:  # remplissage égal, plafond par actif respecté
            share = alloc / len(todo)
            capped = [a for a in todo if caps.get(a, 1.0) - w[a] < share - 1e-12]
            if not capped:
                for a in todo:
                    w[a] += share
                break
            for a in capped:
                add = caps.get(a, 1.0) - w[a]
                w[a] += add
                alloc -= add
                todo.remove(a)
    assert abs(w.sum() - 1) < 1e-8, "répartition incomplète"
    return w


def portfolio_vol(w: pd.Series, cov: pd.DataFrame) -> float:
    a = list(w.index)
    return float(np.sqrt(w.to_numpy() @ cov.loc[a, a].to_numpy() @ w.to_numpy()))


def annual_cov(returns: pd.DataFrame, method: str = COV_METHOD) -> pd.DataFrame:
    """Covariance annualisée (rendements quotidiens × 252), empirique ou Ledoit-Wolf."""
    cov, _ = estimate_cov(returns, method)
    return cov * PPY


def optimize(mu: pd.Series, cov: pd.DataFrame, rf: float, objective: str, class_of: dict[str, str], bounds: dict,
             caps: dict[str, float], vol_max: float | None = None) -> tuple[pd.Series, bool]:
    """SLSQP (dérivées exactes) : Σw = 1, 0 ≤ wᵢ ≤ plafondᵢ, minimum ≤ Σ(classe) ≤ maximum, σ ≤ vol_max (si possible).
    Renvoie (poids, contrainte de volatilité respectée)."""
    assets = list(mu.index)
    m, S = mu.to_numpy(), cov.loc[assets, assets].to_numpy()
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1, "jac": lambda w: np.ones(len(w))}]
    for c in sorted({class_of[a] for a in assets}):
        idx = [i for i, a in enumerate(assets) if class_of[a] == c]
        lo, hi = bounds[c]
        inside = np.zeros(len(assets))
        inside[idx] = 1.0
        cons += [{"type": "ineq", "fun": lambda w, i=idx, v=lo: w[i].sum() - v, "jac": lambda w, g=inside: g},
                 {"type": "ineq", "fun": lambda w, i=idx, v=hi: v - w[i].sum(), "jac": lambda w, g=inside: -g}]
    if objective == "min_variance":
        fun = lambda w: w @ S @ w
        jac = lambda w: 2 * (S @ w)
    else:
        fun = lambda w: -(w @ m - rf) / np.sqrt(w @ S @ w)
        jac = lambda w: -m / np.sqrt(w @ S @ w) + (w @ m - rf) * (S @ w) / (w @ S @ w) ** 1.5
    problems = check_feasibility(assets, class_of, bounds, caps)
    if problems:
        raise InfeasibleConstraints(" ".join(problems))
    x0 = simple_weights(assets, class_of, bounds, caps).to_numpy()
    bnds = [(0.0, caps[a]) for a in assets]
    tries = [cons + [{"type": "ineq", "fun": lambda w: vol_max**2 - w @ S @ w,
                      "jac": lambda w: -2 * (S @ w)}]] if vol_max else []
    for c in [*tries, cons]:
        res = minimize(fun, x0, jac=jac, method="SLSQP", bounds=bnds, constraints=c, options={"ftol": 1e-12, "maxiter": 1000})
        w = np.clip(res.x, 0, None)
        # Vérification stricte, sans renormalisation silencieuse : Σw = 1, plafonds, bornes par classe
        if (res.success and abs(w.sum() - 1) < 1e-6 and all(k["fun"](w) > -1e-6 for k in c)
                and all(w[i] <= caps[a] + 1e-6 for i, a in enumerate(assets))):
            w = pd.Series(w, index=assets)
            return w, vol_max is None or float(np.sqrt(w @ S @ w)) <= vol_max + 1e-6
    raise InfeasibleConstraints("L'optimisation a échoué : aucune répartition trouvée qui respecte à la fois "
                                "les limites du profil et les plafonds par actif.")


def weights_for(key: str, returns: pd.DataFrame, rf: float, profile: ProfileDef, class_of: dict[str, str],
                caps: dict[str, float], cov_method: str = COV_METHOD) -> tuple[pd.Series, bool]:
    """Poids d'une stratégie et respect RÉEL de la volatilité maximale du profil (σ calculée avec la
    même covariance annualisée pour les trois stratégies)."""
    cov = annual_cov(returns, cov_method)
    if key == "simplicite":
        w = simple_weights(list(returns.columns), class_of, profile.bornes, caps)
        return w, portfolio_vol(w, cov) <= profile.vol_max + 1e-6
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
    n_independantes: int = 0         # fenêtres SANS chevauchement (les autres se recouvrent)
    aucune_compatible: bool = False  # aucune stratégie ne respecte le risque du profil
    robustesse: dict = field(default_factory=dict)   # empirique vs Ledoit-Wolf


def walk_forward(returns: pd.DataFrame, rf: float, profile: ProfileDef, class_of: dict[str, str],
                 caps: dict[str, float], est_years: int = 4, test_years: int = 2, step_months: int = 6,
                 costs: dict | None = None, foreign: dict[str, bool] | None = None,
                 stock_rule: tuple[list[str], int, str] | None = None) -> pd.DataFrame:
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
    pool, n_pick, prof_key = stock_rule if stock_rule else ([], 0, "")
    pool = [t for t in pool if t in returns.columns]
    core = [t for t in returns.columns if t not in pool]
    for k, s0 in enumerate(starts):
        train, test = returns.iloc[s0 - n_est:s0], returns.iloc[s0:s0 + n_test]
        if pool and n_pick > 0:
            # Sélection des actions À LA DATE SIMULÉE : même règle de notation, données passées
            # uniquement, sans PER (non disponible de façon datée) → aucune information future.
            from core.investor.selection import score_stocks
            hist = train.iloc[-3 * PPY:]
            sc = score_stocks(hist[pool], hist[core].mean(axis=1), {}, prof_key)
            keep = core + list(sc.index[:n_pick])
            train, test = train[keep], test[keep]
        elif pool:
            train, test = train[core], test[core]
        # Repères : part égale dans chaque placement du choix, et taux sans risque
        w_eq = pd.Series(1 / test.shape[1], index=test.columns)
        r_eq = net_of_costs(buy_and_hold_returns(test, w_eq), w_eq, costs, foreign)
        rows.append({"Fenêtre": k + 1, "Début": test.index[0], "Fin": test.index[-1], "Stratégie": "equipondere",
                     **stats(r_eq, rf), "dans_profil": False})
        rows.append({"Fenêtre": k + 1, "Début": test.index[0], "Fin": test.index[-1], "Stratégie": "sans_risque",
                     "rendement": rf, "volatilite": 0.0, "sharpe": 0.0, "drawdown": 0.0, "dans_profil": True})
        for key in NAMES:
            w, _ = weights_for(key, train, rf, profile, class_of, caps)   # données ANTÉRIEURES uniquement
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
                       f"testées : aucune n'est compatible. La moins volatile ({NAMES[safest]}) est montrée pour "
                       "information seulement ; réduisez le risque (profil, placements) avant d'investir.")
        return None, [], safest, raisons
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
            costs: dict | None = None, foreign: dict[str, bool] | None = None,
            stock_rule: tuple[list[str], int, str] | None = None, final_assets: list[str] | None = None) -> Proposal:
    """Construit les 3 stratégies, les teste sur plusieurs périodes décalées et conclut prudemment.
    `stock_rule` (actions candidates, nombre, profil) : les actions sont resélectionnées à chaque date
    simulée ; `final_assets` : placements des poids proposés aujourd'hui (choix de l'utilisateur)."""
    returns = returns.dropna()
    wf = walk_forward(returns, rf, profile, class_of, caps, est_years, test_years, step_months, costs, foreign,
                      stock_rule)
    summ = summarize(wf)
    reco, options, defaut, raisons = choose(summ, profile)
    raisons.append(f"{wf['Fenêtre'].nunique()} périodes de test de {test_years} ans, décalées de {step_months} mois ; "
                   f"chaque fois, poids calculés avec les {est_years} années précédentes uniquement, puis figés ; "
                   "frais d'achat, de change et annuels déduits.")
    span_days = (wf["Fin"].max() - wf["Début"].min()).days
    n_indep = max(1, int(span_days // (365.25 * test_years)))
    n_win = int(wf["Fenêtre"].nunique())
    if n_win > n_indep:
        raisons.append(f"Les {n_win} périodes se chevauchent : elles ne valent qu'environ {n_indep} observations "
                       "indépendantes. Une différence de quelques points entre stratégies n'est pas concluante.")
    if stock_rule and stock_rule[1] > 0:
        raisons.append("Actions resélectionnées à chaque date simulée avec la même règle, sur les seules données "
                       "passées. Biais du survivant : la liste de départ est celle d'aujourd'hui (entreprises encore "
                       "cotées), ce qui peut embellir le passé.")
    recent = returns[final_assets].iloc[-5 * PPY:] if final_assets else returns.iloc[-5 * PPY:]
    cov = annual_cov(recent)
    mu = expected_returns(recent.mean() * PPY, class_of)
    results = []
    for key in NAMES:
        w, ok = weights_for(key, recent, rf, profile, class_of, caps)
        results.append(StrategyResult(key, w, float(w @ mu), portfolio_vol(w, cov), ok, summ.loc[key].to_dict()))
    by_key = {r.cle: r for r in results}
    if reco is not None and not by_key[reco].vol_respectee:
        raisons.append(f"{NAMES[reco]} dominait les tests, mais ses poids actuels dépassent la volatilité maximale "
                       "du profil : elle n'est donc pas recommandée.")
        reco = None
    options = [k for k in options if by_key[k].vol_respectee] or options
    none_ok = not options or not any(by_key[k].vol_respectee for k in options)
    if none_ok and not any("aucune n'est compatible" in r for r in raisons):
        raisons.append("Aucune stratégie ne respecte la volatilité maximale du profil avec les données récentes : "
                       "aucune n'est compatible.")
    return Proposal(results, reco, options, defaut if defaut in by_key else options[0], raisons, wf, summ,
                    wf["Début"].min(), wf["Fin"].max(), n_win, n_indep, none_ok,
                    covariance_robustness(recent, rf, profile, class_of, caps))


def covariance_robustness(returns: pd.DataFrame, rf: float, profile: ProfileDef, class_of: dict[str, str],
                          caps: dict[str, float]) -> dict:
    """Compare les poids obtenus avec la covariance empirique et avec Ledoit-Wolf :
    écart total de poids (somme des |Δw| / 2) et volatilités. Un grand écart signale des
    poids fragiles, très dépendants de l'estimation."""
    _, delta = estimate_cov(returns, "ledoit_wolf")
    out = {"retrecissement": delta}
    for key in ("securite", "rendement"):
        try:
            ws, _ = weights_for(key, returns, rf, profile, class_of, caps, "sample")
            wl, _ = weights_for(key, returns, rf, profile, class_of, caps, "ledoit_wolf")
        except InfeasibleConstraints:
            continue
        out[key] = {"ecart_poids": float((ws - wl).abs().sum() / 2),
                    "vol_empirique": portfolio_vol(ws, annual_cov(returns, "sample")),
                    "vol_ledoit_wolf": portfolio_vol(wl, annual_cov(returns, "ledoit_wolf"))}
    return out
