"""Tests du parcours investisseur (données synthétiques, sans Internet)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from core.investor.accounts import Accounts
from core.investor.data import clean_fx, fx_rate, money_market, to_currency
from core.investor.decision import build_sheet
from core.investor.markets import (
    INTERNATIONAL,
    MAROC,
    MODEL,
    SIMULATION,
    availability,
    entry_cost,
    fx_needed,
    fx_tickers,
)
from core.investor.profile import (
    ACCEPTED_LOSS,
    DONT_KNOW,
    ORDER,
    PROFILES,
    QUESTIONS,
    coherence_alerts,
    compute_profile,
    horizon_answer,
    influence,
)
from core.investor.projection import (
    bootstrap_project,
    fx_effect,
    one_year_scenarios,
    project,
    risk_report,
)
from core.investor.selection import allocate, drift, score_stocks
from core.investor.strategies import (
    NAMES,
    choose,
    class_targets,
    net_of_costs,
    optimize,
    propose,
    simple_weights,
    walk_forward,
)

CLASS_OF = {"A1": "actions", "A2": "actions", "A3": "actions", "B1": "obligations", "B2": "obligations",
            "G": "or", "R": "immobilier"}
CAPS = {"A1": .15, "A2": .5, "A3": .35, "B1": .6, "B2": .5, "G": .15, "R": .15}


@pytest.fixture(scope="module")
def rets() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    idx = pd.bdate_range("2015-01-01", periods=252 * 9)
    vols = {"A1": .30, "A2": .18, "A3": .20, "B1": .04, "B2": .09, "G": .15, "R": .21}
    mus = {"A1": .12, "A2": .09, "A3": .08, "B1": .02, "B2": .03, "G": .04, "R": .06}
    m = rng.normal(0, 1, len(idx))
    data = {}
    for t, vol in vols.items():
        beta = .8 if CLASS_OF[t] == "actions" else .1
        e = rng.normal(0, 1, len(idx))
        z = beta * m + np.sqrt(1 - beta**2) * e
        data[t] = mus[t] / 252 + vol / np.sqrt(252) * z
    return pd.DataFrame(data, index=idx)


def answers(i: int) -> dict:
    return {q: len(opts) - 1 if i >= 2 else i for q, _, opts in QUESTIONS}          # 2 : la réponse la plus favorable


# --------------------------------------------------------------------------- #
# Profil
# --------------------------------------------------------------------------- #
def test_questionnaire_is_short():
    assert [q for q, *_ in QUESTIONS] == ["horizon", "compromis", "capacite"]
    assert [len(o) for *_, o in QUESTIONS] == [4, 3, 3]


def test_accepted_loss_gives_the_profile():
    for i, key in enumerate(("conservateur", "equilibre", "agressif")):
        a = best_answers()
        a["compromis"] = i
        r = compute_profile(a)
        assert r.profil == r.profil_brut == key and not r.plafonds
        assert r.detail == f"baisse acceptée de {ACCEPTED_LOSS[i]:.0%}".replace("%", " %")


def best_answers() -> dict:
    return answers(2)


@pytest.mark.parametrize("key,choice,limit", [("horizon", 0, "conservateur"), ("horizon", 1, "modere"),
                                              ("horizon", 2, "equilibre"), ("capacite", 0, "modere"),
                                              ("capacite", 1, "equilibre")])
def test_profile_prudence_rules_only_lower(key, choice, limit):
    a = best_answers()
    a[key] = choice
    r = compute_profile(a)
    assert r.profil_brut == "agressif" and r.profil == limit and len(r.plafonds) == 1


def test_no_answer_ever_raises_the_profile():
    for h in range(4):
        for loss in range(3):
            for c in range(3):
                r = compute_profile({"horizon": h, "compromis": loss, "capacite": c})
                assert ORDER.index(r.profil) <= ORDER.index(r.profil_brut)
                assert PROFILES[r.profil].perte_max <= ACCEPTED_LOSS[loss] + 1e-9
                assert bool(r.plafonds) == (r.profil != r.profil_brut)


def test_the_most_prudent_rule_wins():
    r = compute_profile({"horizon": 0, "compromis": 2, "capacite": 0})
    assert r.profil == "conservateur" and len(r.plafonds) == 2


# baisse acceptée → durée → profil selon l'épargne de précaution (pas encore, oui mais, oui)
# P Prudent, M Modéré, E Équilibré, D Dynamique
GRID = {.10: {1: "PPP", 2: "PPP", 3: "PPP", 4: "PPP", 5: "PPP", 7: "PPP", 8: "PPP", 20: "PPP"},
        .20: {1: "PPP", 2: "PPP", 3: "MMM", 4: "MMM", 5: "MEE", 7: "MEE", 8: "MEE", 20: "MEE"},
        .35: {1: "PPP", 2: "PPP", 3: "MMM", 4: "MMM", 5: "MEE", 7: "MEE", 8: "MED", 20: "MED"}}


@pytest.mark.parametrize("loss", GRID)
def test_every_person_gets_the_right_title(loss):
    for years, row in GRID[loss].items():
        for saving, letter in enumerate(row):
            a = {"horizon": horizon_answer(years), "compromis": ACCEPTED_LOSS.index(loss), "capacite": saving}
            p = PROFILES[compute_profile(a).profil]
            assert p.cle == dict(zip("PMED", ORDER))[letter], (years, loss, saving)
            assert p.perte_max <= loss                                             # jamais plus de risque que ce qui est accepté
            assert p.horizon_conseille <= years or p.cle == ORDER[0]               # la durée suffit pour ce profil
            higher = ORDER[ORDER.index(p.cle) + 1:]                                # et aucun profil plus élevé ne convient
            ok = [k for k in higher if PROFILES[k].perte_max <= loss and PROFILES[k].horizon_conseille <= years
                  and ORDER.index(k) <= (1, 2, 3)[saving]]
            assert not ok, (years, loss, saving, ok)


def test_profile_missing_answer():
    a = answers(1)
    del a["capacite"]
    with pytest.raises(ValueError, match="capacite"):
        compute_profile(a)


# --------------------------------------------------------------------------- #
# Stratégies
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("key", list(PROFILES))
def test_class_targets_within_bounds(key):
    b = PROFILES[key].bornes
    present = ["actions", "obligations", "or", "immobilier"]
    x = class_targets(b, present)
    assert abs(sum(x.values()) - 1) < 1e-9
    assert all(b[c][0] - 1e-9 <= x[c] <= b[c][1] + 1e-9 for c in present)


@pytest.mark.parametrize("key", list(PROFILES))
def test_simple_and_optimized_respect_constraints(rets, key):
    p = PROFILES[key]
    assets = list(rets.columns)
    for w in [simple_weights(assets, CLASS_OF, p.bornes, CAPS),
              optimize(rets.mean() * 252, rets.cov() * 252, .02, "min_variance", CLASS_OF, p.bornes, CAPS)[0],
              optimize(rets.mean() * 252, rets.cov() * 252, .02, "max_sharpe", CLASS_OF, p.bornes, CAPS)[0]]:
        assert abs(w.sum() - 1) < 1e-6 and (w >= -1e-9).all()
        assert all(w[a] <= CAPS[a] + 1e-6 for a in assets)
        by_class = w.groupby(CLASS_OF).sum()
        for c, v in by_class.items():
            assert p.bornes[c][0] - 1e-6 <= v <= p.bornes[c][1] + 1e-6, (c, v)


def test_walk_forward_no_look_ahead(rets):
    p = PROFILES["modere"]
    wf = walk_forward(rets, .02, p, CLASS_OF, CAPS)
    assert wf["Fenêtre"].nunique() >= 5 and wf.groupby("Fenêtre")["en_tete"].sum().eq(1).all()
    # [no look-ahead] bouleverser les données APRÈS une fenêtre ne change pas le résultat de cette fenêtre
    first_end = wf.loc[wf["Fenêtre"] == 1, "Fin"].iloc[0]
    shocked = rets.copy()
    shocked.loc[shocked.index > first_end] *= -3
    wf2 = walk_forward(shocked, .02, p, CLASS_OF, CAPS)
    start = wf.loc[wf["Fenêtre"] == 1, "Début"].iloc[0]
    a_ = wf[wf["Début"] == start].set_index("Stratégie")["rendement"]
    b_ = wf2[wf2["Début"] == start].set_index("Stratégie")["rendement"]
    pd.testing.assert_series_equal(a_.sort_index(), b_.sort_index())


def test_propose_structure_and_costs_lower_returns(rets):
    p = PROFILES["modere"]
    pr = propose(rets, .02, p, CLASS_OF, CAPS)
    assert set(pr.synthese.index) == set(NAMES) | {"equipondere", "sans_risque"} and pr.defaut in pr.options and pr.raisons
    assert pr.recommandee is None or pr.recommandee == pr.options[0]
    assert pr.fin_test == rets.index[-1] and pr.n_fenetres == pr.fenetres["Fenêtre"].nunique()
    costly = propose(rets, .02, p, CLASS_OF, CAPS, costs={"achat": .01, "change": .01, "annuels": .01},
                     foreign={t: True for t in rets})
    k = list(NAMES) + ["equipondere"]
    assert (costly.synthese.loc[k, "rendement_median"] < pr.synthese.loc[k, "rendement_median"]).all()


def test_choose_dominance_and_options():
    p = PROFILES["modere"]
    base = dict(sharpe_median=[.5, .4, .3], rendement_median=[.05] * 3, rendement_defavorable=[0., -.02, -.03],
                pire_rendement=[-.1] * 3, pire_baisse=[-.1] * 3, volatilite_mediane=[.08, .1, .12],
                dans_profil=[1., 1., 1.])
    dom = pd.DataFrame({"en_tete": [.8, .1, .1], **base}, index=list(NAMES))
    reco, options, defaut, _ = choose(dom, p)
    assert reco == list(NAMES)[0] == options[0] == defaut
    split = pd.DataFrame({"en_tete": [.4, .35, .25], **base}, index=list(NAMES))
    reco, options, defaut, raisons = choose(split, p)
    assert reco is None and len(options) == 3 and "ne domine" in raisons[-1]


def test_net_of_costs():
    r = pd.Series([0.0] * 252, index=pd.bdate_range("2020-01-01", periods=252))
    w = pd.Series({"X": .5, "Y": .5})
    out = net_of_costs(r, w, {"achat": .01, "change": .02, "annuels": .0252}, {"X": True, "Y": False})
    assert out.iloc[0] == pytest.approx((1 - .0001) * (1 - (.01 + .02 * .5)) - 1)
    assert out.iloc[1] == pytest.approx(-.0001)
    assert net_of_costs(r, w, None, None).equals(r)


def test_propose_needs_history(rets):
    with pytest.raises(ValueError, match="Historique"):
        propose(rets.iloc[:500], .02, PROFILES["modere"], CLASS_OF, CAPS)


# --------------------------------------------------------------------------- #
# Projection, scénarios, risques
# --------------------------------------------------------------------------- #
def test_projection_matches_closed_form_without_volatility():
    pj = project(1000, 100, 5, .06, 0.0, horizons=(5,))
    g = np.exp(.06 / 12)
    expected = 1000 * g**60 + 100 * sum(g**k for k in range(60))
    assert pj.resume.loc[5, "Médian"] == pytest.approx(expected, rel=1e-9)
    assert pj.resume.loc[5, "Total versé"] == 1000 + 100 * 60
    assert pj.resume.loc[5, "Probabilité de finir sous le total versé"] == 0


def test_projection_fan_is_ordered_and_fees_reduce_value():
    a = project(10_000, 200, 10, .06, .15)
    b = project(10_000, 200, 10, .06, .15, fee_buy=.01, fee_annual=.01)
    assert (a.mensuel["P10"] <= a.mensuel["P50"]).all() and (a.mensuel["P50"] <= a.mensuel["P90"]).all()
    assert b.resume.loc[10, "Médian"] < a.resume.loc[10, "Médian"]
    assert b.frais_achat == pytest.approx(.01 * (10_000 + 200 * 120))


def test_projection_rejects_bad_inputs():
    with pytest.raises(ValueError):
        project(-1, 0, 5, .05, .1)


def test_scenarios_and_risk_report(rets):
    r = rets.mean(axis=1)
    sc = one_year_scenarios(r, 10_000)
    assert sc["Variation"].is_monotonic_increasing
    assert sc["Gain ou perte"].iloc[0] == pytest.approx(10_000 * sc["Variation"].iloc[0])
    rk = risk_report(r, 10_000)
    assert rk["pire_mois"] <= rk["var_mois"] <= 0 and rk["drawdown"] < 0


# --------------------------------------------------------------------------- #
# Actions, allocation, suivi
# --------------------------------------------------------------------------- #
def test_scores_between_0_and_100(rets):
    sc = score_stocks(rets[["A1", "A2", "A3"]], rets["B1"], {"A1": 30.0, "A2": None, "A3": -5.0}, "modere")
    assert sc["Note /100"].between(0, 100).all()
    # PER absent ou négatif : pas de note neutre, critère signalé et exclu du total
    assert pd.isna(sc.loc["A2", "Valorisation"]) and pd.isna(sc.loc["A3", "Valorisation"])
    assert "Valorisation" in sc.loc["A2", "Données manquantes"] and not sc.loc["A1", "Données manquantes"]
    for k in ["Rendement", "Risque"]:
        assert sc[f"{k} (absolue)"].between(0, 100).all()
        assert np.allclose(sc[k], (sc[f"{k} (relative)"] + sc[f"{k} (absolue)"]) / 2)
    assert {"debut", "fin", "observations"} <= set(sc.attrs)


def test_allocate_whole_shares_within_budget():
    w = pd.Series({"X": .5, "Y": .3, "Z": .2})
    px = pd.Series({"X": 123.0, "Y": 7000.0, "Z": 55.5})
    a = allocate(10_000, w, px, .006)
    spent = (a["Coût des titres"] + a["Frais d'achat"]).sum()
    assert spent <= 10_000 + 1e-9
    assert (a["Nombre de titres"] == a["Nombre de titres"].round()).all()
    assert a.loc["Y", "Nombre de titres"] == 0  # une part coûte plus que le montant prévu


def test_drift_zero_when_prices_flat_and_positive_for_winner():
    idx = pd.bdate_range("2024-01-01", periods=3)
    w = pd.Series({"X": .5, "Y": .5})
    flat = pd.DataFrame({"X": [1, 1, 1.0], "Y": [2, 2, 2.0]}, index=idx)
    assert drift(w, flat)["Écart"].abs().max() < 1e-12
    up = pd.DataFrame({"X": [1, 1.5, 2.0], "Y": [2, 2, 2.0]}, index=idx)
    d = drift(w, up)
    assert d.loc["X", "Poids actuel"] == pytest.approx(2 / 3) and d["Écart"].sum() == pytest.approx(0)


# --------------------------------------------------------------------------- #
# Devises et marchés
# --------------------------------------------------------------------------- #
def test_clean_fx_removes_isolated_spike():
    s = pd.Series([10.0] * 5 + [10.6] + [10.0] * 5, index=pd.bdate_range("2024-01-01", periods=11))
    assert clean_fx(s).max() == 10.0


def test_cross_rate_and_conversion():
    idx = pd.bdate_range("2024-01-01", periods=4)
    q = pd.DataFrame({"EURMAD=X": [10.8] * 4, "EURUSD=X": [1.08] * 4}, index=idx)
    rate = fx_rate((("EURMAD=X", 1), ("EURUSD=X", -1)), q)
    assert rate.iloc[0] == pytest.approx(10.0)
    prices = pd.DataFrame({"SPY": [500.0] * 4, "LOC": [100.0] * 4}, index=idx)
    conv = to_currency(prices, {"SPY": "USD", "LOC": "MAD"}, {"USD": rate}, "MAD")
    assert conv["SPY"].iloc[-1] == pytest.approx(5000) and conv["LOC"].iloc[-1] == 100


def test_markets_definitions():
    assert MAROC.taux_sans_risque == pytest.approx(.0225) and MAROC.devises == ("MAD",)
    assert "MONE.MA" not in MAROC.tickers and "MONE.MA" in MAROC.etfs()  # synthétique : pas téléchargé
    assert fx_tickers(fx_needed(MAROC, "MAD")) == ["EURMAD=X", "EURUSD=X"]
    assert fx_needed(INTERNATIONAL, "USD") == {}
    mm = money_market(pd.bdate_range("2024-01-01", "2025-01-01"), .0225)
    assert mm.iloc[-1] / mm.iloc[0] == pytest.approx(1.0225, rel=1e-3)


# --------------------------------------------------------------------------- #
# Comptes et fiche de décision
# --------------------------------------------------------------------------- #
def test_accounts_create_authenticate_and_plans(tmp_path):
    acc = Accounts(tmp_path)
    assert acc.create("Fatima.C", "motdepasse1", "motdepasse1", "Fatima") == []
    stored = (tmp_path / "accounts.db").read_bytes().decode("utf-8", "ignore")
    assert "motdepasse1" not in stored
    assert acc.authenticate("fatima.c", "motdepasse1") and not acc.authenticate("fatima.c", "mauvais1")
    assert acc.create("fatima.c", "autre1234", "autre1234")  # identifiant déjà pris
    acc.save_plan("fatima.c", {"mensuel": 100.0})
    acc.update_plan("fatima.c", 0, mensuel=200.0)
    assert acc.plans("fatima.c")[0]["mensuel"] == 200.0
    acc.delete_plan("fatima.c", 0)
    assert acc.plans("fatima.c") == []


def test_accounts_validation_messages(tmp_path):
    errs = Accounts(tmp_path).create("a", "court", "autre")
    assert len(errs) == 3


def test_decision_sheet_escapes_and_contains_plan():
    plan = {"devise": "MAD", "date": "01/01/2026", "investisseur": "<script>x</script>", "decision": "Investir",
            "strategie": "Rendement", "methode": "Sharpe", "profil": "Modéré", "score": 55.0, "profil_desc": "d",
            "marche": "Maroc", "horizon": 10, "initial": 50000, "mensuel": 1000, "reliquat": 12.0,
            "allocation": [{"nom": "S&P 500", "ticker": "SPY", "classe": "Actions", "poids": .5, "montant": 25000,
                            "titres": 3}],
            "frais": ["f"], "projection": [{"horizon": 10, "verse": 1, "p10": 1, "p50": 2, "p90": 3}],
            "risques": ["r"], "hypotheses": ["h"], "suivi": ["s"]}
    html = build_sheet(plan)
    assert "<script>x" not in html and "&lt;script&gt;" in html
    assert "50 000 MAD" in html and "S&amp;P 500" in html


# --------------------------------------------------------------------------- #
# Rééchantillonnage, change, accès, cohérence du profil
# --------------------------------------------------------------------------- #
def test_bootstrap_ordered_and_recentered(rets):
    r = rets.mean(axis=1)
    b = bootstrap_project(r, 10_000, 200, 10, .05, fee_buy=.005, fee_annual=.004)
    assert b.methode.startswith("Rééchantillonnage")
    assert (b.mensuel["P10"] <= b.mensuel["P50"]).all() and (b.mensuel["P50"] <= b.mensuel["P90"]).all()
    n = project(10_000, 200, 10, .05, float(r.std() * np.sqrt(252)), fee_buy=.005, fee_annual=.004)
    # même centre (recentrage sur μ) → médianes proches
    assert b.resume.loc[10, "Médian"] == pytest.approx(n.resume.loc[10, "Médian"], rel=.08)
    assert b.resume.loc[10, "Frais payés (médian)"] > 0
    assert b.resume.loc[10, "Médian en pouvoir d'achat actuel"] <= b.resume.loc[10, "Médian"]
    with pytest.raises(ValueError):
        bootstrap_project(r.iloc[:100], 1000, 0, 5, .05)


def test_fx_effect():
    rate = pd.Series(np.linspace(10, 11, 600), index=pd.bdate_range("2020-01-01", periods=600))
    fe = fx_effect(rate, .4, 10_000)
    assert fe["Effet sur le portefeuille"].iloc[0] == pytest.approx(-.04)
    assert fe["Montant"].iloc[-1] == pytest.approx(400)
    assert fe["Variation du cours"].iloc[1] <= fe["Variation du cours"].iloc[2] <= fe["Variation du cours"].iloc[3]


def test_availability_and_entry_cost():
    spy = MAROC.asset("SPY")
    assert availability(spy, "MA", "MA")[0] == SIMULATION
    assert availability(MAROC.asset("MONE.MA"), "MA", "MA")[0] == MODEL
    fees = {"achat": .006, "change": .005, "annuels": .004}
    assert entry_cost(spy, MAROC, "MAD", fees) == pytest.approx(.011)
    assert entry_cost(MAROC.asset("MONE.MA"), MAROC, "MAD", fees) == pytest.approx(.006)


def test_coherence_alerts_and_influence():
    a = answers(2)
    a["compromis"] = 0      # n'accepte que 10 % de perte
    alerts = coherence_alerts(a, "agressif", 50_000, 2, reserve=0, expenses=1000, ccy="MAD")
    text = " ".join(alerts)
    assert len(alerts) >= 3 and "10%" in text.replace(" ", "")
    assert coherence_alerts(answers(2), "conservateur", 1000, 20, reserve=10_000, expenses=1000) == []
    assert coherence_alerts(answers(0), "conservateur", 1000, 20) == []     # 10 % acceptés, 8 % possibles
    a = answers(2) | {"capacite": 0}
    inf = influence(compute_profile(a))
    assert [e for *_, e in inf] == ["permet le profil Dynamique / Agressif", "limite le profil à Modéré"]


# --------------------------------------------------------------------------- #
# Prise en main : parcours court, « Je ne sais pas », repères, démo, sauvegarde, avis
# --------------------------------------------------------------------------- #
def test_horizon_answer_and_short_horizon_rule():
    assert [horizon_answer(y) for y in (1, 2, 3, 4, 5, 7, 8, 30)] == [0, 0, 1, 1, 2, 2, 3, 3]
    a = best_answers()
    a["horizon"] = 0
    r = compute_profile(a)
    assert r.profil == "conservateur" and any("3 ans" in c for c in r.plafonds)


def test_dont_know_suggests_the_most_prudent_answers():
    qs = {k: opts for k, _, opts in QUESTIONS}
    for key, (text, idx) in DONT_KNOW.items():
        assert text and key in qs
        assert idx == 0                             # réponse A : la plus prudente


def test_references_are_compared_but_never_recommended(rets):
    pr = propose(rets, .02, PROFILES["modere"], CLASS_OF, CAPS)
    assert {"equipondere", "sans_risque"} <= set(pr.synthese.index)
    assert pr.synthese.loc["sans_risque", "rendement_median"] == pytest.approx(.02)
    assert pr.synthese.loc["sans_risque", "pire_baisse"] == 0
    assert pr.defaut in NAMES and set(pr.options) <= set(NAMES)
    wf = pr.fenetres
    assert not wf.loc[~wf["Stratégie"].isin(NAMES), "en_tete"].any()
    assert wf.groupby("Fenêtre")["en_tete"].sum().eq(1).all()


def test_demo_prices_are_fictitious_and_complete():
    from core.investor.demo import demo_prices
    d = demo_prices("MA", "MAD")
    a = demo_prices("MA", "MAD")
    pd.testing.assert_frame_equal(d["prix"], a["prix"])            # graine fixe
    assert set(d["sources"].values()) == {"demo"} and "MONE.MA" in d["prix"]
    assert d["prix"].notna().all().all() and (d["prix"] > 0).all().all() and "USD" in d["taux"]
    assert len(d["prix"]) > 252 * 8                                  # assez long pour les tests décalés


def test_draft_autosave_roundtrip(tmp_path):
    acc = Accounts(tmp_path)
    acc.create("salma", "abcdef12", "abcdef12", "Salma")
    assert acc.draft("salma") is None
    acc.save_draft("salma", {"step": 3, "answers": {"age": 1}})
    d = acc.draft("salma")
    assert d["step"] == 3 and d["answers"] == {"age": 1} and "sauve_le" in d
    acc.clear_draft("salma")
    assert acc.draft("salma") is None
    acc.save_draft("inconnu", {"step": 1})                          # sans effet, sans erreur


def test_feedback_is_anonymous_and_counted(tmp_path):
    from core.investor.feedback import difficult_screens, load_feedback, save_feedback
    f = tmp_path
    save_feedback(4, ["Stratégies"], "  clair  ", f)
    save_feedback(2, ["Stratégies", "Résultats"], "", f)
    rows = load_feedback(f)
    assert len(rows) == 2 and rows[0]["commentaire"] == "clair" and "user" not in rows[0]
    assert difficult_screens(rows)["Stratégies"] == 2


def test_glossary_define():
    from core.investor.glossary import define
    assert "pourcentage" in define("rendement") and define("Risque") and define("PER")
    with pytest.raises(KeyError):
        define("inexistant")


# ---------- Résumé de décision, « À retenir », qualité des données ----------
def test_risk_level_thresholds():
    from core.investor.insights import risk_level
    assert risk_level(0.03) == "Faible" and risk_level(0.08) == "Moyen" and risk_level(0.2) == "Élevé"


def test_data_status_four_cases():
    from core.investor.insights import data_status
    f, last, today = pd.Timestamp("2015-01-01"), pd.Timestamp("2026-12-01"), pd.Timestamp("2026-12-03")
    assert data_status({"A": "live"}, f, last, today)["kind"] == "ok"
    assert data_status({"A": "live"}, f, last, pd.Timestamp("2026-12-30"))["label"] == "Données anciennes"
    assert data_status({"A": "cache"}, f, last, today)["kind"] == "old"
    d = data_status({"A": "demo"}, f, last, today)
    assert d["kind"] == "demo" and d["age"] == 2 and round(d["years"]) == 12


def test_strategy_takeaway_sentences():
    from core.investor.insights import strategy_takeaway
    keys = list(NAMES)
    sm = pd.DataFrame({"rendement_median": [0.08, 0.05, 0.03], "pire_baisse": [-0.30, -0.10, -0.20]}, index=keys)
    assert "meilleur rendement habituel" in strategy_takeaway(keys[0], sm)
    assert "mieux résisté" in strategy_takeaway(keys[1], sm)
    sm.loc["equipondere"] = [0.09, -0.2]
    assert "parts égales a fait mieux" in strategy_takeaway(keys[2], sm)


def test_results_and_risk_takeaways():
    from core.investor.insights import results_takeaway, risk_takeaway
    t = results_takeaway(10_000, 15_000, 8_000, 0.12, 10, "MAD")
    assert "10 000 MAD" in t and "moins de 8 000 MAD" in t and "12 %" in t
    assert "rendement de 50 %" in t and "pas une perte maximale" in t
    assert "plus que" in risk_takeaway(-0.30, -3_000, 0.20, "MAD")
    assert "reste dans" in risk_takeaway(-0.10, -1_000, 0.20, "MAD")


# ---------- Concentration, scénarios de baisse, frais ----------
def test_concentration_alerts_stock_and_sector():
    from core.investor.insights import concentration_alerts
    names = {"AAPL": "Apple", "MSFT": "Microsoft", "SPY": "S&P 500", "KO": "Coca-Cola"}
    a = concentration_alerts({"AAPL": 0.15, "MSFT": 0.10, "SPY": 0.60, "KO": 0.05}, names)
    kinds = [(x["type"], x["nom"]) for x in a]
    assert ("action", "Apple") in kinds and ("secteur", "Technologie") in kinds
    assert ("action", "S&P 500") not in kinds          # un ETF n'est pas une action individuelle
    assert not concentration_alerts({"SPY": 0.9, "KO": 0.1}, names)


def test_drop_scenarios_amounts_and_recovery():
    from core.investor.insights import drop_scenarios
    d = drop_scenarios(100_000, accepted=0.20)
    assert list(d["Perte"]) == [-10_000, -20_000, -30_000]
    assert d["Hausse nécessaire pour revenir"].iloc[2] == pytest.approx(0.3 / 0.7)
    assert list(d["Au-delà de votre limite"]) == [False, False, True]


def test_fee_impact_and_projection_gap():
    from core.investor.insights import fee_impact, fee_takeaway
    gross = project(10_000, 500, 10, 0.06, 0.12, horizons=(10,)).resume.loc[10]
    net = project(10_000, 500, 10, 0.06, 0.12, fee_buy=0.006, fee_annual=0.004, horizons=(10,)).resume.loc[10]
    fi = fee_impact(gross["Médian"], net["Médian"], net["Total versé"])
    assert fi["ecart"] > 0 and 0 < fi["part_du_resultat"] < 0.1 and fi["part_du_gain"] > fi["part_du_resultat"]
    assert "réduisent le résultat estimé" in fee_takeaway(fi, 10, "MAD")


# ---------- Alertes par e-mail ----------
def _alert_plan():
    return {"poids": {"SPY": 0.5, "SHY": 0.5}, "initial": 10_000, "devise": "MAD", "strategie": "Sécurité",
            "enregistre_le": "2026-01-02T10:00", "date_prix": "2026-01-02", "perte_acceptee": 0.10,
            "marche_code": "MA"}


def _alert_prices(spy_end: float, shy_end: float = 100.0):
    idx = pd.date_range("2026-01-02", periods=3, freq="B")
    return pd.DataFrame({"SPY": [100, 100, spy_end], "SHY": [100, 100, shy_end]}, index=idx)


def test_smtp_config_from_env_and_presets():
    from core.investor.notify import smtp_config
    assert smtp_config({}) is None
    c = smtp_config({"QI_SMTP_HOST": "gmail", "QI_SMTP_USER": "a@b.co", "QI_SMTP_PASSWORD": "x"})
    assert (c.host, c.port, c.sender) == ("smtp.gmail.com", 587, "a@b.co")
    c = smtp_config({"QI_SMTP_HOST": "mail.x.org", "QI_SMTP_PORT": "465", "QI_SMTP_USER": "u",
                     "QI_SMTP_PASSWORD": "p", "QI_SMTP_FROM": "alertes@x.org"})
    assert (c.host, c.port, c.sender) == ("mail.x.org", 465, "alertes@x.org")


def test_plan_alerts_drift_and_loss():
    from core.investor.notify import plan_alerts
    assert plan_alerts(_alert_plan(), _alert_prices(102)) == []
    ids = {a["id"] for a in plan_alerts(_alert_plan(), _alert_prices(150))}
    assert any(i.startswith("reequilibrage") for i in ids) and "perte" not in ids
    ids = {a["id"] for a in plan_alerts(_alert_plan(), _alert_prices(60))}   # −20 % > 10 % accepté
    assert "perte" in ids


def test_alert_log_sends_once_and_again_after_reset(tmp_path):
    from core.investor.notify import AlertLog
    log, a = AlertLog(tmp_path), [{"id": "perte"}]
    assert log.new_alerts("k", a) == a
    log.record("k", a)
    assert log.new_alerts("k", a) == []          # pas de doublon la minute suivante
    log.record("k", [])                           # l'alerte a disparu…
    assert log.new_alerts("k", a) == a            # … puis revient : nouvel e-mail


def test_watcher_cycle_sends_one_email(tmp_path, monkeypatch):
    import scripts.alert_watcher as w
    from core.investor.notify import AlertLog
    acc = Accounts(tmp_path)
    acc.create("salma", "abcdef12", "abcdef12", "Salma")
    acc.save_plan("salma", _alert_plan())
    assert acc.set_alerts("salma", "pas-un-email", True) == ["Adresse e-mail invalide."]
    acc.set_alerts("salma", "salma@exemple.com", True)
    p = acc.plans("salma")[0]
    p["date_prix"] = "2026-01-02"
    sent = []
    monkeypatch.setattr(w, "load_prices", lambda *a: _alert_prices(60))
    monkeypatch.setattr(w, "send_email", lambda to, subj, body: sent.append((to, subj, body)))
    log = AlertLog(tmp_path)
    assert w.check_once(log=log, accounts=acc) == 1
    assert sent[0][0] == "salma@exemple.com" and "Salma" in sent[0][2]
    assert w.check_once(log=log, accounts=acc) == 0   # même situation : pas de second e-mail
    acc.save_plan("salma", _alert_plan())              # second plan, enregistré dans la même minute
    assert w.check_once(log=log, accounts=acc) == 1   # il a ses propres alertes


def test_send_email_uses_starttls_and_login(monkeypatch):
    import core.investor.notify as n
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None): calls.append(("connect", host, port))
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): calls.append(("starttls",))
        def login(self, u, p): calls.append(("login", u))
        def send_message(self, m): calls.append(("send", m["To"], m["Subject"]))
    monkeypatch.setattr(n.smtplib, "SMTP", FakeSMTP)
    cfg = n.SmtpConfig("smtp.gmail.com", 587, "u@x.co", "pw", "u@x.co")
    n.send_email("dest@x.co", "Sujet", "Corps", cfg)
    assert [c[0] for c in calls] == ["connect", "starttls", "login", "send"] and calls[-1][1] == "dest@x.co"
    monkeypatch.delenv("QI_SMTP_HOST", raising=False)
    with pytest.raises(RuntimeError):
        n.send_email("dest@x.co", "s", "b", None)


# ---------- Lecture de marché (tableau de bord, page Marchés) ----------
def _mv_prices():
    idx = pd.bdate_range("2020-01-01", "2026-12-04")
    n = len(idx)
    up = pd.Series(np.linspace(100, 200, n), index=idx)
    down = pd.Series(np.linspace(100, 50, n), index=idx)
    return pd.DataFrame({"SPY": up, "TLT": down, "GLD": up * 0 + 100})


def test_start_of_and_window():
    from core.investor.market_view import RANGES, start_of, window
    p = _mv_prices()
    s = start_of(p.index, RANGES["1A"])
    assert s <= p.index[-1] - pd.DateOffset(years=1) and (p.index[-1] - s).days < 370
    ytd = start_of(p.index, "ytd")
    assert ytd.year == 2025 and ytd.month == 12
    assert window(p, "Max").index[0] == p.index[0]


def test_performance_table_signs_and_columns():
    from core.investor.market_view import performance_table
    t = performance_table(_mv_prices())
    assert {"Dernier", "1J", "1M", "YTD", "1A", "5A", "Volatilité 1A", "Pire baisse 1A"} <= set(t.columns)
    assert t.loc["SPY", "1A"] > 0 > t.loc["TLT", "1A"] and t.loc["GLD", "1A"] == 0
    assert t.loc["SPY", "Pire baisse 1A"] == 0 and t.loc["TLT", "Pire baisse 1A"] < 0


def test_indicators_rebase_sma_drawdown_trend():
    from core.investor.market_view import drawdown, rebase, sma, trend_state
    p = _mv_prices()
    assert (rebase(p).iloc[0] == 100).all()
    assert sma(p["SPY"], 50).iloc[:49].isna().all() and sma(p["SPY"], 50).notna().iloc[49]
    s = pd.Series([100, 120, 90, 130.0])
    assert list(drawdown(s).round(3)) == [0, 0, -0.25, 0]
    assert trend_state(p["SPY"]) == "Tendance haussière" and trend_state(p["TLT"]) == "Tendance baissière"
    assert trend_state(p["SPY"].iloc[:50]) == "Historique court"


def test_market_reading_uses_real_figures():
    from core.investor.market_view import (
        class_summary,
        market_reading,
        performance_table,
    )
    t = performance_table(_mv_prices())
    classes = {"SPY": "actions", "TLT": "obligations", "GLD": "or"}
    cs = class_summary(t, classes)
    assert cs.index[0] == "actions" and cs.index[-1] == "obligations"
    lines = market_reading(t, classes, {"actions": "Actions", "obligations": "Obligations", "or": "Or"}, {})
    assert "Actions" in lines[0] and "1 placement sur 3" in lines[1]


def test_portfolio_value_buy_and_hold():
    from core.investor.market_view import portfolio_value
    p = _mv_prices()
    v = portfolio_value({"SPY": 0.5, "GLD": 0.5, "XXX": 0.2}, p, "2020-01-01", 1000)
    assert v.iloc[0] == pytest.approx(1000) and v.iloc[-1] == pytest.approx(1500)
    assert portfolio_value({"XXX": 1}, p, "2020-01-01", 1000).empty


def test_trim_incomplete_drops_stale_last_session():
    from core.investor.market_view import trim_incomplete
    idx = pd.bdate_range("2026-01-01", periods=5)
    nat = pd.DataFrame({"A": [1, 2, 3, 4, 4], "B": [1, 2, 3, 4, 4], "C": [1, 2, 3, 4, 5]}, index=idx, dtype=float)
    conv = nat * 1.01
    assert trim_incomplete(conv, nat).index[-1] == idx[3]
    assert len(trim_incomplete(conv, None)) == 5
    assert len(trim_incomplete(conv.iloc[:4], nat)) == 4


def test_official_rates_keep_real_moves_while_yahoo_spikes_are_removed():
    idx = pd.bdate_range("2015-01-19", periods=7)
    q = pd.DataFrame({"EURUSD=X": [1.16, 1.158, 1.159, 1.162, 1.12, 1.124, 1.131]}, index=idx)
    legs = (("EURUSD=X", 1),)
    assert fx_rate(legs, q, frozenset({"EURUSD=X"})).iloc[4] == pytest.approx(1.12)
    assert fx_rate(legs, q).iloc[4] == pytest.approx(1.162)
