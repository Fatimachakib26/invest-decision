"""Parcours simple : règle d'adaptation, cohérence avec le moteur détaillé, pages réellement exécutées."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from components.plan_data import strategies
from core.investor import simple_plan as S
from core.investor.demo import demo_prices
from core.investor.formats import money
from core.investor.planner import Planner
from core.investor.profile import ACCEPTED_LOSS, ORDER, QUESTIONS

D = demo_prices("MA", "MAD")


def answers(horizon=10, compromis=1, capacite=2):
    return {"market": "MA", "currency": "MAD", "residence": "MA", "initial": 50_000.0, "monthly": 1_000.0, "horizon": horizon,
            "answers": dict(compromis=compromis, capacite=capacite)}


ALL_C = dict(capacite=2, compromis=2, horizon=20)


def build(**kw):
    inv = answers(**kw)
    S.set_profile(inv)
    return inv, S.build(inv, D, strategies, demo=True)


def test_screens_cover_every_question():
    keys = [k for k, *_ in S.SCREENS]
    assert keys == ["montants"] + ["duree" if k == "horizon" else k for k, *_ in QUESTIONS]
    assert len(keys) <= 4                                     # le questionnaire reste court
    assert len(S.loss_options(10_000, "MAD")) == len(ACCEPTED_LOSS) == 3
    assert "10 %" in S.loss_options(10_000, "MAD")[0] and money(1_000, "MAD") in S.loss_options(10_000, "MAD")[0]


@pytest.mark.parametrize("compromis", [0, 1, 2])
@pytest.mark.parametrize("horizon", [1, 4, 20])
def test_plan_never_exceeds_accepted_loss(compromis, horizon):
    _, p = build(compromis=compromis, horizon=horizon, capacite=2)
    assert p.ok
    assert p.worst * p.share <= p.accepted + 1e-9


# ------------------------------------------------------------------ le profil affiché varie avec les réponses
PEOPLE = {
    "conservateur": dict(compromis=0, horizon=10),
    "modere": dict(horizon=4),
    "modere, sans épargne de précaution": dict(horizon=8, capacite=0),
    "equilibre": dict(horizon=8),
    "agressif": ALL_C,
    # Accepte 35 % de baisse, mais la durée limite le profil
    "equilibre, 6 ans": {**ALL_C, "horizon": 6},
    "modere, 4 ans": {**ALL_C, "horizon": 4},
    "conservateur, 2 ans": {**ALL_C, "horizon": 2},
}


@pytest.mark.parametrize("expected", PEOPLE)
def test_investor_profile_is_kept_when_the_plan_is_made_safer(expected):
    _, p = build(**PEOPLE[expected])
    mine = expected.split(",")[0]
    assert p.investor == mine
    if p.profile != mine:
        assert S.SHORT_PROFILE[mine] in p.adapted and S.SHORT_PROFILE[p.profile] in p.adapted


@pytest.mark.parametrize("expected", PEOPLE)
def test_result_page_title_is_the_investor_profile(app, expected):
    app.session_state["inv"] = answers(**PEOPLE[expected])
    app.run()
    app.switch_page("views/investor/plan.py").run()
    assert not app.exception
    assert any(f"Votre profil\u00a0: {S.SHORT_PROFILE[expected.split(',')[0]]}" in m.value for m in app.markdown)


def test_old_draft_keeps_amounts_but_asks_the_new_questions(tmp_path):
    from backend import store
    from core.investor.accounts import Accounts
    acc = Accounts(tmp_path)
    acc.create("salma", "abcdef12", "abcdef12", "Salma")
    old = {"initial": 20_000, "horizon": 8, "ecran": 8, "profile": "modere", "emergency": "oui",
           "answers": {"perte": 3, "objectif": 3, "reaction": 3, "part": 3, "connaissance": 3}}
    store.save_draft(acc.db, "salma", old)
    d = acc.draft("salma")
    assert d["initial"] == 20_000 and d["horizon"] == 8 and "answers" not in d and "ecran" not in d
    acc.save_draft("salma", answers())
    assert acc.draft("salma")["answers"] == answers()["answers"]


def test_emergency_fund_answer_reaches_the_checks():
    _, p = build(capacite=0)
    assert p.ok and p.investor == "modere"                        # demandée d'abord, sans refuser le plan
    assert any("3 à 6 mois" in c for c in p.checks)
    _, p = build(capacite=1)
    assert not any("3 à 6 mois" in c for c in p.checks)


def test_partial_investment_reduces_amounts_and_is_explained(monkeypatch):
    monkeypatch.setattr("core.investor.profile.ACCEPTED_LOSS", [0.03, 0.20, 0.35])      # baisse acceptée très faible
    _, p = build(compromis=0)
    assert p.share < 1 and p.inv["initial"] == pytest.approx(50_000 * p.share, abs=100)
    assert "placez seulement" in p.adapted


def test_no_loss_accepted_means_no_market_plan(monkeypatch):
    monkeypatch.setattr("core.investor.profile.ACCEPTED_LOSS", [0.0, 0.20, 0.35])
    _, p = build(compromis=0, horizon=2)
    assert not p.ok


def test_less_risk_never_raises_risk():
    inv, p = build(**ALL_C)
    i = ORDER.index(p.profile)
    assert i > 0
    q = S.build(inv, D, strategies, True, ORDER[i - 1])
    assert q.worst <= p.worst + 1e-9


def test_same_numbers_as_detailed_engine():
    inv, p = build(**ALL_C)
    engine = Planner(inv, True)
    res = engine.results(strategies(engine, D["prix"]), D)
    assert res["pj"].resume.loc[20, "Médian"] == pytest.approx(p.res["pj"].resume.loc[20, "Médian"])
    assert engine.build_plan(res)["resume"]["median"] == pytest.approx(p.res["pj"].resume.loc[20, "Médian"])


def test_incomplete_answers():
    inv = answers()
    assert S.complete(inv)
    del inv["answers"]["capacite"]
    assert not S.complete(inv)


def test_money_has_no_negative_zero():
    assert money(-0.2, "MAD") == money(0, "MAD")


# ------------------------------------------------------------------ pages (données fictives, base temporaire)
PAGES = ["home", "plan", "assets", "account", "tools", "follow", "portfolio", "simulator", "compare", "journey",
         "decision_help", "explorer", "dashboard", "markets_page", "glossary", "example", "method", "presentation"]


@pytest.fixture
def app(tmp_path, monkeypatch):
    from backend import db
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "LOCAL_FILE", tmp_path / "accounts.db")
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=60)
    at.session_state["authenticated"] = True
    at.session_state["demo"] = True
    at.session_state["user"] = None
    at.session_state["user_name"] = "Invité"
    return at


@pytest.mark.parametrize("page", PAGES)
def test_page_runs_without_error(app, page):
    app.run()
    app.switch_page(f"views/investor/{page}.py").run()
    assert not app.exception, app.exception[0].value


@pytest.mark.parametrize("page", ["journey", "simulator", "compare", "decision_help", "explorer", "dashboard"])
def test_expert_pages_open_right_after_the_four_questions(app, page):
    app.session_state["inv"] = answers()                    # réponses de « Mon plan », sans numéro d'étape
    app.run()
    app.switch_page(f"views/investor/{page}.py").run()
    assert not app.exception, app.exception[0].value


def test_new_account_receives_a_recovery_code_that_works(app):
    from backend import auth
    from core.investor.accounts import Accounts
    app.session_state["inv"] = answers()
    app.run()
    app.switch_page("views/investor/account.py").run()
    for label, value in (("Votre prénom", "Salma"), ("Identifiant", "salma"), ("Mot de passe", "abcdef12"), ("Le même, une deuxième fois", "abcdef12")):
        next(w for w in app.text_input if w.label == label).set_value(value)
    next(b for b in app.button if b.label == "Créer mon compte").click().run()
    assert not app.exception and app.session_state["user"] == "salma"
    code = app.session_state["recovery_code"]
    assert any(code in c.value for c in app.code)           # affiché tout de suite
    acc = Accounts()
    assert acc.reset_password("salma", code, "nouveau123", "nouveau123") == [] and auth.login(acc.db, "salma", "nouveau123").ok


def test_purchase_uses_the_price_of_its_day_and_is_deleted_whole(app):
    app.run()
    app.switch_page("views/investor/portfolio.py").run()
    price = lambda: next(w for w in app.number_input if w.label.startswith("Prix d'une part, frais")).value
    today = price()
    next(b for b in app.selectbox if b.label.startswith("Qu'avez")).select_index(1).run()
    next(w for w in app.date_input if w.label == "Quand ?").set_value(date(2020, 3, 2)).run()
    old = price()
    assert old != today
    next(b for b in app.button if b.key == "buy_save").click().run()
    assert not app.exception and any("Achat enregistré" in s.value for s in app.success)
    txs = app.session_state["guest_tx"]
    assert [t["type"] for t in txs] == ["versement", "achat"] and txs[1]["prix"] == old and txs[1]["date"] == "2020-03-02"
    next(b for b in app.button if b.key == "tx_drop").click().run()
    assert not app.exception and app.session_state["guest_tx"] == []


def test_similar_plans_have_different_names():
    from components.investor_ui import plan_names
    p = {"enregistre_le": "2026-12-24T10:00", "profil": "Modéré", "initial": 1000, "devise": "MAD"}
    names = list(plan_names([{**p, "id": k} for k in "abc"] + [{**p, "id": "d", "profil": "Prudent"}]).values())
    assert len(set(names)) == 4 and names[1].endswith("n° 2") and names[2].endswith("n° 3") and names[3].endswith("MAD")


def test_result_page_shows_plan(app):
    app.session_state["inv"] = answers()
    app.run()
    app.switch_page("views/investor/plan.py").run()
    assert not app.exception
    assert any("Votre profil" in m.value for m in app.markdown)


def test_unaffordable_share_is_explained_in_plain_words():
    from types import SimpleNamespace as N

    from core.investor.simple_plan import _result
    suit = N(controles=[N(code="achetable", etat="echec", libelle="Budget", detail="45 % ne peut pas être achetée (0 part).")])
    text = _result({"profile": "modere"}, True, {}, suit, .1, .15).checks[0]
    assert "fractions de part" in text and "0 part" not in text


def test_returning_user_is_told_when_the_database_is_down(monkeypatch):
    from pathlib import Path

    import streamlit as st
    from streamlit.testing.v1 import AppTest

    from backend.db import BackendUnavailable
    from components import session
    from core.investor.accounts import Accounts

    def down(self, token):
        raise BackendUnavailable("Base injoignable.")
    monkeypatch.setattr(Accounts, "resume_session", down)
    monkeypatch.setattr(session, "st", type("S", (), {"session_state": st.session_state,
                                                       "context": type("C", (), {"cookies": {session.COOKIE: "x"}})})())
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    assert not at.exception and "momentanément inaccessible" in at.error[0].value


def test_small_lines_join_the_main_fund_of_the_same_class():
    import pandas as pd

    from core.investor.planner import group_small
    kind = {"SPY": "actions", "VEA": "actions", "GLD": "or", "SHY": "obligations", "KO": "actions"}
    caps = {"SPY": .5, "VEA": .5, "GLD": .2, "SHY": .6, "KO": .1}
    funds = {"SPY", "VEA", "GLD", "SHY"}
    w = pd.Series({"SPY": .40, "VEA": .01, "GLD": .01, "SHY": .57, "KO": .01})
    out = group_small(w, kind, caps, funds)
    assert out.sum() == pytest.approx(1) and out["SPY"] == pytest.approx(.41)
    assert "VEA" not in out and out["GLD"] == .01 and out["KO"] == .01      # seul de sa classe, ou choisi par la personne
    full = group_small(pd.Series({"SPY": .50, "VEA": .01, "SHY": .49}), kind, caps, funds)
    assert full["SPY"] == .50 and full["VEA"] == .01                         # le plafond passe avant


def test_answer_cards_follow_the_questionnaire():
    for key, _, options in QUESTIONS:
        if key == "horizon":
            continue
        cards = S.answer_cards(key, 10_000, "MAD")
        assert len(cards) == len(options) and len({big for big, _ in cards}) == len(cards)
    assert [big for big, _ in S.answer_cards("compromis", 10_000, "MAD")] == [f"−{money(10_000 * x, 'MAD')}" for x in ACCEPTED_LOSS]


def test_optimizer_slopes_are_exact(monkeypatch):
    """Les dérivées fournies à l'optimiseur sont celles des fonctions, à la précision du calcul numérique."""
    import numpy as np
    from scipy.optimize import approx_fprime

    from core.investor import strategies as T
    seen = []
    real = T.minimize

    def spy(fun, x0, **kw):
        x = np.full(len(x0), 1 / len(x0))
        for f, g in [(fun, kw["jac"]), *((c["fun"], c["jac"]) for c in kw["constraints"])]:
            seen.append(float(np.abs(approx_fprime(x, f, 1e-7) - g(x)).max()))
        return real(fun, x0, **kw)
    monkeypatch.setattr(T, "minimize", spy)
    from core.investor.markets import MARKETS
    from core.investor.profile import PROFILES
    m = MARKETS["MA"]
    r = D["prix"].pct_change().dropna()
    r = r[[t for t in m.etfs() if t in r.columns]].iloc[-1008:]
    for key in ("securite", "rendement"):
        T.weights_for(key, r, .025, PROFILES["equilibre"], {a.ticker: a.classe for a in m.assets}, {a.ticker: a.plafond for a in m.assets})
    assert seen and max(seen) < 1e-4


@pytest.mark.parametrize(("compromis", "years", "title"), [(0, 8, "Prudent"), (1, 4, "Modéré"), (1, 6, "Équilibré"), (2, 9, "Dynamique")])
def test_what_if_page_starts_from_the_plan_of_the_person(app, compromis, years, title):
    """« Et si… ? » affiche le titre de la personne et exactement le montant de « Mon plan »."""
    app.session_state["inv"] = answers(horizon=years, compromis=compromis)
    app.run()
    app.switch_page("views/investor/plan.py").run()
    shown = lambda: next(m.value for m in app.markdown if "m-big-v" in m.value)
    amount = re.search(r"m-big-v[^>]*>([^<]+)<", shown()).group(1)
    app.switch_page("views/investor/simulator.py").run()
    assert not app.exception
    assert app.session_state["sim_risk"] == S.SHORT_PROFILE[app.session_state["inv"]["profile"]]
    assert S.SHORT_PROFILE[app.session_state["inv"]["profile_calc"]] == title
    assert re.search(r"m-big-v[^>]*>([^<]+)<", shown()).group(1) == amount
    assert sum(app.session_state[f"sim_w_{c}"] for c in ("actions", "obligations", "monetaire", "or", "immobilier")) == 100


def test_more_risk_gives_more_shares_in_the_what_if_page():
    from core.investor.markets import MARKETS
    kind = {a.ticker: a.classe for a in MARKETS["MA"].assets}
    share = [sum(w for t, w in S.level_plan(k, {}, "MA", "MAD", D, strategies, True).res["w"].items() if kind[t] == "actions") for k in ORDER]
    assert share == sorted(share) and share[0] < share[-1]
