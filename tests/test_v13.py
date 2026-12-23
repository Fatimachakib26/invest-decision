"""Tests V13 — phase 1 : moteur de stratégies, change, plan d'achat, compatibilité, plans versionnés."""
import numpy as np
import pandas as pd
import pytest

from core.investor.data import clean_fx, clean_fx_report, to_currency
from core.investor.plan_update import entry_fee, recompute
from core.investor.profile import PROFILES
from core.investor.selection import allocate
from core.investor.strategies import (InfeasibleConstraints, check_feasibility, optimize, propose, simple_weights,
                                      walk_forward, weights_for)
from core.investor.suitability import (A_ADAPTER, COMPATIBLE, INCOMPATIBLE, NON_VERIFIABLE, assess)

CLASS_OF = {"A1": "actions", "A2": "actions", "B1": "obligations", "B2": "obligations", "M": "monetaire"}


def _returns(n=252 * 7, seed=0):
    rng = np.random.default_rng(seed)
    vols = {"A1": .2, "A2": .25, "B1": .05, "B2": .06, "M": .005}
    mus = {"A1": .08, "A2": .09, "B1": .03, "B2": .035, "M": .02}
    idx = pd.bdate_range("2012-01-02", periods=n)
    return pd.DataFrame({t: rng.normal(mus[t] / 252, vols[t] / np.sqrt(252), n) for t in vols}, index=idx)


# ---------- simple_weights / faisabilité ----------
def test_simple_weights_never_breaks_caps_and_class_bounds():
    p = PROFILES["equilibre"]
    caps = {"A1": .15, "A2": .15, "B1": .30, "B2": .30, "M": .20}   # actions plafonnées à 30 % au total
    bounds = dict(p.bornes)
    bounds["actions"] = (0.0, .60)
    w = simple_weights(list(CLASS_OF), CLASS_OF, bounds, caps)
    assert w.sum() == pytest.approx(1)
    assert all(w[a] <= caps[a] + 1e-9 for a in caps)
    for c, (lo, hi) in bounds.items():
        tot = sum(w[a] for a in w.index if CLASS_OF[a] == c)
        if any(CLASS_OF[a] == c for a in w.index):
            assert lo - 1e-9 <= tot <= hi + 1e-9


def test_infeasible_constraints_detected_before_optimisation():
    caps = {a: .10 for a in CLASS_OF}                 # 5 × 10 % = 50 % < 100 %
    p = PROFILES["equilibre"]
    assert check_feasibility(list(CLASS_OF), CLASS_OF, p.bornes, caps)
    with pytest.raises(InfeasibleConstraints):
        simple_weights(list(CLASS_OF), CLASS_OF, p.bornes, caps)
    r = _returns(600)
    with pytest.raises(InfeasibleConstraints):
        optimize(r.mean() * 252, r.cov() * 252, .02, "min_variance", CLASS_OF, p.bornes, caps)


def test_optimized_weights_respect_caps_without_renormalisation():
    p = PROFILES["equilibre"]
    caps = {"A1": .30, "A2": .30, "B1": .40, "B2": .40, "M": .20}
    r = _returns(800)
    for key in ("securite", "rendement", "simplicite"):
        w, ok = weights_for(key, r, .02, p, CLASS_OF, caps)
        assert w.sum() == pytest.approx(1, abs=1e-6)
        assert all(w[a] <= caps[a] + 1e-6 for a in caps)
        assert isinstance(ok, bool)


def test_simplicite_volatility_is_really_checked():
    p = PROFILES["conservateur"]          # vol max 5 %
    caps = {a: 1.0 for a in CLASS_OF}
    r = _returns(800)
    r[["B1", "B2"]] *= 6                  # obligations très volatiles : la répartition fixe dépasse 5 %
    _, ok = weights_for("simplicite", r, .02, p, CLASS_OF, caps)
    assert ok is False


def test_no_compatible_strategy_is_flagged_and_never_recommended():
    p = PROFILES["conservateur"]
    caps = {a: 1.0 for a in CLASS_OF}
    r = _returns() * 4                    # tout est 4 × plus volatil
    pr = propose(r, .02, p, CLASS_OF, caps)
    assert pr.recommandee is None
    assert pr.aucune_compatible
    assert pr.n_independantes < pr.n_fenetres
    assert "retrecissement" in pr.robustesse


def test_walk_forward_has_no_look_ahead():
    p = PROFILES["equilibre"]
    caps = {a: 1.0 for a in CLASS_OF}
    r = _returns()
    base = walk_forward(r, .02, p, CLASS_OF, caps)
    last_start = base["Début"].max()
    r2 = r.copy()
    r2.loc[r2.index >= last_start] *= -3    # on change seulement l'avenir de la dernière fenêtre
    alt = walk_forward(r2, .02, p, CLASS_OF, caps)
    early = base["Fin"] < last_start
    pd.testing.assert_frame_equal(base[early].drop(columns="en_tete"), alt[early].drop(columns="en_tete"))


# ---------- change ----------
def test_clean_fx_uses_past_only_and_logs_corrections():
    idx = pd.bdate_range("2024-01-01", periods=30)
    s = pd.Series(10.0, index=idx)
    s.iloc[15] = 11.0                       # pic isolé
    clean, log = clean_fx_report(s)
    assert clean.iloc[15] == 10.0 and len(log) == 1
    future = s.copy()
    future.iloc[20:] = 50.0                 # changer l'avenir ne modifie pas le passé nettoyé
    assert clean_fx(future).iloc[:20].equals(clean.iloc[:20])


def test_to_currency_limits_forward_fill():
    idx = pd.bdate_range("2024-01-01", periods=20)
    prices = pd.DataFrame({"X": np.arange(20.0) + 1}, index=idx)
    rate = pd.Series(2.0, index=idx[:5])    # plus de change après 5 séances
    out = to_currency(prices, {"X": "USD"}, {"USD": rate}, "MAD")
    assert out.index.max() <= idx[4 + 5]    # au plus 5 séances de report


# ---------- plan d'achat ----------
def test_allocate_never_exceeds_budget_with_fixed_fees():
    w = pd.Series({"X": .4, "Y": .4, "Z": .2})
    px = pd.Series({"X": 99.0, "Y": 47.5, "Z": 10.0})
    for amt in (50, 300, 1_000, 12_345):
        a = allocate(amt, w, px, .005, fee_fixed=15)
        assert a["Montant total"].sum() <= amt + 1e-9
        assert a.attrs["liquidites"] >= -1e-9
        assert (a["Nombre de titres"] == a["Nombre de titres"].round()).all()


def test_allocate_missing_price_and_fractional():
    w = pd.Series({"X": .5, "Y": .5})
    a = allocate(1_000, w, pd.Series({"X": 300.0, "Y": np.nan}), .01)
    assert a.loc["Y", "Nombre de titres"] == 0 and a.loc["Y", "Statut"] == "prix indisponible"
    assert a.loc["X", "Poids réel"] <= .5 + 1e-9      # pas de renormalisation silencieuse
    f = allocate(1_000, w, pd.Series({"X": 3000.0, "Y": 400.0}), .01, fractional=True)
    assert f.loc["X", "Nombre de titres"] > 0 and f["Montant total"].sum() <= 1_000 + 1e-9


def test_allocate_budget_too_small():
    a = allocate(100, pd.Series({"X": 1.0}), pd.Series({"X": 500.0}), .01)
    assert a.loc["X", "Nombre de titres"] == 0 and "budget" in a.loc["X", "Statut"]
    assert a.attrs["liquidites"] == pytest.approx(100)


# ---------- compatibilité ----------
def _base(**kw):
    p = PROFILES["equilibre"]
    args = dict(profile=p, horizon=8, accepted_loss=.15, initial=10_000, available_cash=20_000, emergency_ok=True,
                weights={"A1": .5, "B1": .5}, class_of={"A1": "actions", "B1": "obligations"},
                caps={"A1": 1, "B1": 1}, volatility=.10, hist_drawdown=-.12, entry_fee=.01, annual_fee=.005,
                access={"A1": "disponible", "B1": "disponible"}, data_age_days=1)
    args.update(kw)
    return assess(**args)


def test_suitability_compatible_case():
    s = _base()
    assert s.statut == COMPATIBLE, [c for c in s.controles if c.etat != "ok"]


def test_zero_loss_investor_is_incompatible():
    assert _base(accepted_loss=0.0).statut == INCOMPATIBLE


def test_very_short_horizon_with_equities_is_incompatible():
    assert _base(horizon=1).statut == INCOMPATIBLE


def test_insufficient_budget_and_unknown_emergency_fund():
    assert _base(available_cash=5_000).statut == INCOMPATIBLE
    assert _base(emergency_ok=None).statut == NON_VERIFIABLE


def test_profile_strategy_mismatch_and_class_bounds():
    assert _base(volatility=.30).statut == INCOMPATIBLE
    s = _base(weights={"A1": .9, "B1": .1})          # 90 % d'actions > 60 % (Équilibré)
    assert s.statut == INCOMPATIBLE and any(c.code == "classes" for c in s.non_respectees)


def test_unconfirmed_access_blocks_compatible():
    assert _base(access={"A1": "simulation", "B1": "disponible"}).statut == NON_VERIFIABLE
    assert _base(access={"A1": "indisponible", "B1": "disponible"}).statut == INCOMPATIBLE


def test_secondary_issues_give_a_adapter():
    assert _base(entry_fee=.05).statut == A_ADAPTER
    assert _base(data_age_days=30).statut == A_ADAPTER
    assert _base(zero_share_weight=.5).statut == A_ADAPTER


def test_profile_change_after_simulation_changes_status():
    assert _base(profile=PROFILES["conservateur"]).statut == INCOMPATIBLE


def test_suitability_is_serialisable():
    d = _base(accepted_loss=0.0).to_dict()
    assert d["statut"] == INCOMPATIBLE and d["alternatives"] and d["controles"]


# ---------- plans versionnés ----------
def _plan():
    return {"initial": 10_000.0, "mensuel": 500.0, "horizon": 10, "mu": .06, "sigma": .12, "devise": "MAD",
            "inflation": .02, "strategie": "Sécurité", "decision": "Investir 10 000 MAD ...",
            "frais_num": {"achat": .006, "change": .02, "annuels": .005, "entree": .016},
            "resume": {"total_verse": 70_000.0}, "projection": []}


def test_plan_recompute_keeps_versions_and_uses_entry_fee():
    p = _plan()
    assert entry_fee(p) == pytest.approx(.016)
    q = recompute(p, 800, 12)
    assert q["mensuel"] == 800 and q["horizon"] == 12 and q["version"] == 2
    assert q["versions"][0]["mensuel"] == 500
    assert q["resume"]["total_verse"] == pytest.approx(10_000 + 800 * 144)
    assert "800" in q["decision"] and "12 ans" in q["decision"]
    r = recompute(q, 900, 12)
    assert len(r["versions"]) == 2 and "versions" not in r["versions"][1]


# =========================== Phase 2 ===========================
from datetime import date  # noqa: E402

from core.investor.capacity import assess_capacity, combine  # noqa: E402
from core.investor.projection import project  # noqa: E402
from core.investor.review import decisions_to_review, snapshot  # noqa: E402
from core.investor.simulator import SimParams, class_portfolio_returns, run  # noqa: E402


def test_capacity_limits_profile_and_never_assumes_unknowns():
    full = assess_capacity(income=20_000, expenses=8_000, commitments=2_000, emergency=60_000, need_before=0,
                           initial=100_000, monthly=3_000)
    assert full.plafond is None and full.precaution_ok and not full.manquantes
    assert combine("agressif", full) == "agressif"
    low = assess_capacity(income=10_000, expenses=9_000, commitments=0, emergency=5_000, need_before=None,
                          initial=100_000, monthly=3_000)
    assert low.plafond == "modere" and low.precaution_ok is False
    assert combine("agressif", low) == "modere" and combine("conservateur", low) == "conservateur"
    unknown = assess_capacity(income=None, expenses=None, commitments=None, emergency=None, need_before=None,
                              initial=1, monthly=0)
    assert unknown.precaution_ok is None and len(unknown.manquantes) == 3


def test_projection_withdrawals_and_goal_probability():
    a = project(10_000, 500, 10, .05, .10, n_paths=500, horizons=(10,))
    b = project(10_000, 500, 10, .05, .10, n_paths=500, horizons=(10,), withdraw=200, withdraw_from=5)
    assert b.retraits == 200 * 60
    assert b.resume.loc[10, "Médian"] < a.resume.loc[10, "Médian"]
    assert 0 <= a.prob_atteindre(70_000) <= 1
    assert a.prob_atteindre(1) == 1.0


def test_simulator_two_methods_sensitivity_and_speed():
    import time
    idx = pd.bdate_range("2015-01-01", periods=2500)
    rng = np.random.default_rng(3)
    prices = pd.DataFrame({"A": 100 * np.cumprod(1 + rng.normal(.0004, .01, 2500)),
                           "B": 100 * np.cumprod(1 + rng.normal(.0001, .003, 2500))}, index=idx)
    hist = class_portfolio_returns(prices, {"A": "actions", "B": "obligations"}, {"actions": .6, "obligations": .4})
    t = time.perf_counter()
    out = run(SimParams(10_000, 500, 15, goal=150_000, class_weights={"actions": .6, "obligations": .4},
                        accepted_loss=.10), hist)
    assert time.perf_counter() - t < 2.0          # recalcul courant < 2 s (mesuré)
    assert len(out["tableau"]) == 2 and "Hypothèses de base" in out["sensibilite"].index
    assert out["perte"]["depasse"] in (True, False)
    with pytest.raises(ValueError):
        class_portfolio_returns(prices, {"A": "actions"}, {"or": 1.0})


def _saved_plan():
    return {"poids": {"X": .5, "Y": .5}, "initial": 10_000.0, "reliquat": 100.0, "sigma": .1, "mensuel": 500.0,
            "enregistre_le": "2024-01-02T10:00", "date_prix": "2024-01-02", "devise": "MAD", "strategie": "S",
            "perte_acceptee": .05, "objectif_montant": 20_000.0,
            "compatibilite": {"statut": "non_verifiable", "libelle": "Non vérifiable",
                              "controles": [{"libelle": "Accès", "detail": "non confirmé", "etat": "inconnu"}],
                              "alternatives": [], "verifications": ["Confirmer l'accès."]}}


def test_snapshot_and_decisions_to_review():
    idx = pd.bdate_range("2024-01-02", periods=60)
    prices = pd.DataFrame({"X": np.linspace(100, 160, 60), "Y": np.linspace(100, 70, 60)}, index=idx)
    snap = snapshot(_saved_plan(), prices, today=idx[-1].date())
    assert snap["capital_investi"] == 9_900 and snap["liquidites"] == 100
    assert snap["valeur"] == pytest.approx(9_900 * (.5 * 1.6 + .5 * .7) + 100)
    assert snap["gain_net"] == pytest.approx(snap["valeur"] - 10_000)
    assert snap["progression"] == pytest.approx(snap["valeur"] / 20_000)
    items = decisions_to_review(_saved_plan(), prices, today=date(2030, 1, 1))
    titles = [i["titre"] for i in items]
    assert any("répartition" in t for t in titles)            # écart à la cible
    assert any("Non vérifiable" in t for t in titles)         # statut du plan
    assert any("anciennes" in t for t in titles)              # données vieilles
    for i in items:
        assert {"faits", "importance", "conditions", "options", "consequences"} <= set(i)
    flat = prices.copy()
    flat[:] = 100.0
    assert not [i for i in decisions_to_review(_saved_plan(), flat, today=idx[-1].date())
                if "répartition" in i["titre"] or "Perte" in i["titre"]]


def test_snapshot_does_not_renormalise_when_price_missing():
    idx = pd.bdate_range("2024-01-02", periods=10)
    snap = snapshot(_saved_plan(), pd.DataFrame({"X": 100.0}, index=idx), today=idx[-1].date())
    assert snap["valeur"] is None and snap["prix_manquants"] == ["Y"]


# =========================== Phase 3 ===========================
from core.investor import transactions as T  # noqa: E402


def _tx(**kw):
    return T.normalize(kw, "MAD")


def test_ledger_positions_cash_realised_and_dividends():
    txs = [_tx(date="2024-01-02", type="versement", montant=10_000),
           _tx(date="2024-01-03", type="achat", ticker="X", quantite=10, prix=100, frais=10),
           _tx(date="2024-02-01", type="achat", ticker="X", quantite=10, prix=200, frais=10),
           _tx(date="2024-03-01", type="dividende", ticker="X", montant=50),
           _tx(date="2024-04-01", type="vente", ticker="X", quantite=5, prix=300, frais=5)]
    lg = T.build(txs, "MAD")
    assert lg.positions.loc["X", "quantite"] == 15
    assert lg.positions.loc["X", "cout_moyen"] == pytest.approx(3020 / 20)
    assert lg.realise == pytest.approx(1495 - 5 * 151)
    assert lg.dividendes == 50 and lg.apports == 10_000
    assert lg.liquidites == pytest.approx(10_000 - 1010 - 2010 + 50 + 1495)
    v = T.valuation(lg, pd.Series({"X": 250.0}))
    assert v["valeur"] == pytest.approx(15 * 250 + lg.liquidites)
    assert v["latent"] == pytest.approx(15 * 250 - 15 * 151)


def test_split_does_not_change_cost_and_dividend_not_double_counted():
    txs = [_tx(date="2024-01-02", type="versement", montant=1_000),
           _tx(date="2024-01-03", type="achat", ticker="X", quantite=4, prix=200),
           _tx(date="2024-02-01", type="split", ticker="X", ratio=2),
           _tx(date="2024-03-01", type="dividende", ticker="X", montant=8)]
    lg = T.build(txs, "MAD")
    assert lg.positions.loc["X", "quantite"] == 8 and lg.positions.loc["X", "cout_total"] == 800
    assert lg.liquidites == pytest.approx(208)


def test_foreign_currency_needs_rate_and_is_converted():
    assert T.validate({"date": "2024-01-02", "type": "achat", "ticker": "SPY", "quantite": 1, "prix": 500,
                       "devise": "USD"}, "MAD")
    txs = [_tx(date="2024-01-02", type="versement", montant=10_000),
           _tx(date="2024-01-03", type="achat", ticker="SPY", quantite=1, prix=500, devise="USD", taux=10)]
    assert T.build(txs, "MAD").liquidites == pytest.approx(5_000)


def test_missing_price_blocks_valuation_and_rebalance():
    txs = [_tx(date="2024-01-02", type="versement", montant=1_000),
           _tx(date="2024-01-03", type="achat", ticker="X", quantite=1, prix=100)]
    lg = T.build(txs, "MAD")
    v = T.valuation(lg, pd.Series({"Y": 1.0}))
    assert v["valeur"] is None and v["manquants"] == ["X"]
    r = T.rebalance(lg.positions, lg.liquidites, pd.Series({"Y": 10.0}), pd.Series({"X": .5, "Y": .5}), .01)
    assert r["bloque"] and r["manquants"] == ["X"]


def test_rebalance_without_sell_uses_cash_and_contribution_only():
    pos = pd.DataFrame({"quantite": [10.0]}, index=["X"])
    r = T.rebalance(pos, 100.0, pd.Series({"X": 100.0, "Y": 50.0}), pd.Series({"X": .5, "Y": .5}), .01,
                    next_contribution=400)
    o = r["ordres"]
    assert (o["Ordre"] >= 0).all() and o.loc["Y", "Ordre"] > 0
    assert r["liquidites_restantes"] >= -1e-9
    r2 = T.rebalance(pos, 0.0, pd.Series({"X": 100.0, "Y": 50.0}), pd.Series({"X": .5, "Y": .5}), .01, allow_sell=True)
    assert r2["ordres"].loc["X", "Ordre"] < 0


def test_twr_neutralises_contributions_and_xirr():
    idx = pd.bdate_range("2024-01-01", periods=3)
    values = pd.Series([100.0, 220.0, 242.0], index=idx)            # +100 versé le 2e jour, +10 % chaque jour
    flows = pd.Series({idx[0]: 100.0, idx[1]: 100.0})
    assert T.twr(values, flows) == pytest.approx(1.1 * 1.1 - 1, rel=1e-6)
    r = T.xirr([(pd.Timestamp("2023-01-01"), -1000.0), (pd.Timestamp("2024-01-01"), 1100.0)])
    assert r == pytest.approx(0.1, abs=2e-3)
    assert T.xirr([(pd.Timestamp("2023-01-01"), -1000.0)]) is None


def test_daily_values_with_deposits_and_withdrawals():
    idx = pd.bdate_range("2024-01-01", periods=5)
    prices = pd.DataFrame({"X": [10, 11, 12, 13, 14.0]}, index=idx)
    txs = [_tx(date="2024-01-01", type="versement", montant=100),
           _tx(date="2024-01-01", type="achat", ticker="X", quantite=10, prix=10),
           _tx(date="2024-01-03", type="versement", montant=50),
           _tx(date="2024-01-04", type="retrait", montant=20)]
    lg = T.build(txs, "MAD")
    v = T.daily_values(lg, txs, prices)
    assert list(v) == [100, 110, 170, 160, 170]
    expected = 110 / 100 * 170 / (110 + 50) * 160 / (170 - 20) * 170 / 160 - 1   # flux neutralisés chaque jour
    assert T.twr(v, lg.flux_externes) == pytest.approx(expected, rel=1e-9)


def test_import_csv_semicolon_and_errors():
    raw = ("Date;Opération;Code;Quantité;Prix;Frais;Montant\n"
           "2024-01-02;versement;;;;;1000\n"
           "2024-01-03;achat;X;2;100,5;1;\n"
           "2024-01-04;vente;X;0;10;;\n"
           "2024-01-05;cadeau;X;1;1;;\n").encode()
    good, errs = T.parse_import(raw, "journal.csv", "MAD")
    assert len(good) == 2 and good[1]["prix"] == 100.5
    assert len(errs) == 2 and errs[0].startswith("Ligne 4")
    _, errs2 = T.parse_import(b"a,b\n1,2\n", "x.csv", "MAD")
    assert "obligatoires" in errs2[0]


def test_transactions_are_isolated_between_users(tmp_path):
    from core.investor.accounts import Accounts
    acc = Accounts(tmp_path)
    assert acc.create("alice", "Secret123", "Secret123") == [] and acc.create("bob", "Secret123", "Secret123") == []
    acc.add_transactions("alice", [_tx(date="2024-01-02", type="versement", montant=100)])
    assert len(acc.transactions("alice")) == 1 and acc.transactions("bob") == []
    tid = acc.transactions("alice")[0]["id"]
    acc.delete_transaction("bob", tid)                     # ne touche pas Alice
    assert len(acc.transactions("alice")) == 1
    acc.delete_transaction("alice", tid)
    assert acc.transactions("alice") == []


def test_allocate_with_per_line_fees_never_exceeds_budget():
    w = pd.Series({"MAD1": .5, "USD1": .5})
    fees = pd.Series({"MAD1": .006, "USD1": .006 + .02})      # la ligne étrangère paie aussi le change
    a = allocate(10_000, w, pd.Series({"MAD1": 95.0, "USD1": 480.0}), fees, fee_fixed=10)
    assert a["Montant total"].sum() <= 10_000 + 1e-9
    assert a.loc["USD1", "Frais d'achat"] == pytest.approx(a.loc["USD1", "Coût des titres"] * .026 + 10)


# =========================== Phase 4 ===========================
from core.investor import providers as P  # noqa: E402


def test_stock_selection_in_backtest_uses_past_only():
    p = PROFILES["agressif"]
    r = _returns()
    rng = np.random.default_rng(9)
    for k in ("S1", "S2", "S3"):
        r[k] = rng.normal(.0004, .02, len(r))
    class_of = CLASS_OF | {"S1": "actions", "S2": "actions", "S3": "actions"}
    caps = {a: 1.0 for a in class_of}
    rule = (["S1", "S2", "S3"], 1, "agressif")
    base = walk_forward(r, .02, p, class_of, caps, stock_rule=rule)
    last_start = base["Début"].max()
    r2 = r.copy()
    r2.loc[r2.index >= last_start, "S3"] += 0.05           # S3 explose dans le futur seulement
    alt = walk_forward(r2, .02, p, class_of, caps, stock_rule=rule)
    early = base["Fin"] < last_start
    pd.testing.assert_frame_equal(base[early].drop(columns="en_tete"), alt[early].drop(columns="en_tete"))
    pr = propose(r, .02, p, class_of, caps, stock_rule=rule, final_assets=list(CLASS_OF) + ["S2"])
    assert set(pr.strategies[0].poids.index) == set(CLASS_OF) | {"S2"}
    assert any("survivant" in x for x in pr.raisons)


def test_verified_price_import_and_no_fabrication():
    raw = "Date;Cours\n02/01/2024;100,5\n03/01/2024;101\n04/01/2024;-3\n".encode()
    s, errs, _ = P.import_prices(raw, "iam.csv", "IAM", "Export Bourse de Casablanca", "MAD")
    assert s is None and any("Ligne 4" in e for e in errs)
    ok = "Date;Cours\n02/01/2024;100,5\n03/01/2024;101\n".encode()
    s, errs, meta = P.import_prices(ok, "iam.csv", "IAM", "Export Bourse de Casablanca", "MAD")
    assert errs == [] and len(s) == 2 and meta["source"] == "Export Bourse de Casablanca"
    assert P.import_prices(ok, "iam.csv", "IAM", " ", "MAD")[0] is None          # source obligatoire


def test_opcvm_catalog_requires_source_and_keeps_unknown_fees_unknown():
    raw = ("code,nom,gestionnaire,categorie,devise,source,verifie_le,frais_gestion\n"
           "F1,Fonds A,Gestion X,Monétaire,MAD,Site AMMC,2026-11-30,\n"
           "F2,Fonds B,Gestion Y,Actions,MAD,,2026-11-30,0.015\n").encode()
    recs, errs = P.import_opcvm(raw, "opcvm.csv")
    assert len(recs) == 1 and recs[0].classe == "monetaire"
    assert recs[0].caracteristiques["frais_gestion"] is None
    assert errs and "Ligne 3" in errs[0]


def test_references_and_exchange_control_are_documented_not_asserted():
    ref = P.REFERENCES["taux_directeur_ma"]
    assert ref.source and "revérifier" in P.reference_status(ref)
    assert P.exchange_control_note("MA", "USD", "MAD") and P.exchange_control_note("MA", "MAD", "MAD") is None


def test_data_quality_is_informative():
    idx = pd.bdate_range("2015-01-01", "2024-12-31")
    q = P.data_quality(pd.Series(1.0, index=idx), today=pd.Timestamp("2025-01-02"))
    assert q["score"] >= 90 and q["trous"] == 0
    assert P.data_quality(pd.Series(dtype=float))["score"] == 0


# --------------------------------------------------------------------------- #
# Phase 5 : stockage SQLite
# --------------------------------------------------------------------------- #
def test_accounts_migrate_from_json_to_sqlite(tmp_path):
    import json as _json
    import hashlib
    from core.investor.accounts import Accounts
    salt = bytes(range(16))                                 # format écrit par les anciennes versions
    data = {"ancien": {"salt": salt.hex(), "nom": "Ancien", "cree_le": "2026-01-02T10:00", "plans": [], "reglages": {},
                       "hash": hashlib.pbkdf2_hmac("sha256", b"motdepasse1", salt, 200_000).hex()}}
    (tmp_path / "users.json").write_text(_json.dumps(data), encoding="utf-8")
    acc = Accounts(tmp_path)
    assert acc.authenticate("ancien", "motdepasse1")
    assert not (tmp_path / "users.json").exists() and (tmp_path / "users.json.migre").exists()
    acc.save_plan("ancien", {"mensuel": 50.0})
    acc.set_watchlist("ancien", ["SPY", "GLD", "SPY"])
    again = Accounts(tmp_path)
    assert again.plans("ancien")[0]["mensuel"] == 50.0
    assert again.watchlist("ancien") == ["GLD", "SPY"]
