"""Parcours simple : règle d'adaptation, cohérence avec le moteur détaillé, pages réellement exécutées."""
from __future__ import annotations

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


def answers(horizon=10, objectif=1, reaction=1, capacite=1, connaissance=1, compromis=1, liquidite=1):
    return {"market": "MA", "currency": "MAD", "residence": "MA", "initial": 50_000.0, "monthly": 1_000.0, "horizon": horizon,
            "answers": dict(objectif=objectif, reaction=reaction, capacite=capacite, connaissance=connaissance,
                            compromis=compromis, liquidite=liquidite)}


ALL_C = dict(objectif=2, reaction=2, capacite=2, connaissance=2, compromis=2, liquidite=2, horizon=20)


def build(**kw):
    inv = answers(**kw)
    S.set_profile(inv)
    return inv, S.build(inv, D, strategies, demo=True)


def test_screens_cover_every_question():
    keys = [k for k, *_ in S.SCREENS]
    assert keys == ["montants"] + ["duree" if k == "horizon" else k for k, *_ in QUESTIONS]
    assert len(S.loss_options(10_000, "MAD")) == len(ACCEPTED_LOSS) == 3
    assert "10 %" in S.loss_options(10_000, "MAD")[0] and money(1_000, "MAD") in S.loss_options(10_000, "MAD")[0]


@pytest.mark.parametrize("compromis", [0, 1, 2])
@pytest.mark.parametrize("goal", [0, 2])
def test_plan_never_exceeds_accepted_loss(compromis, goal):
    _, p = build(compromis=compromis, objectif=goal, reaction=2, connaissance=2, capacite=2)
    assert p.ok
    assert p.worst * p.share <= p.accepted + 1e-9


# ------------------------------------------------------------------ le profil affiché varie avec les réponses
PEOPLE = {
    "conservateur": dict(objectif=0, reaction=0, connaissance=0, compromis=0, horizon=4),
    "equilibre": dict(horizon=8),
    "agressif": ALL_C,
    # Dynamique, mais n'accepte que 20 % de baisse : le profil reste Dynamique, seul le plan est plus prudent
    "agressif, plan prudent": {**ALL_C, "compromis": 1},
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
    assert p.ok and p.profile == p.investor == "equilibre"        # demandée d'abord, sans dégrader ni refuser le plan
    assert any("3 à 6 mois" in c for c in p.checks)
    _, p = build(capacite=1)
    assert not any("3 à 6 mois" in c for c in p.checks)


def test_partial_investment_reduces_amounts_and_is_explained(monkeypatch):
    monkeypatch.setattr("core.investor.profile.ACCEPTED_LOSS", [0.03, 0.20, 0.35])      # baisse acceptée très faible
    _, p = build(objectif=0, reaction=0, connaissance=0, compromis=0)
    assert p.share < 1 and p.inv["initial"] == pytest.approx(50_000 * p.share, abs=100)
    assert "placez seulement" in p.adapted


def test_no_loss_accepted_means_no_market_plan(monkeypatch):
    monkeypatch.setattr("core.investor.profile.ACCEPTED_LOSS", [0.0, 0.20, 0.35])
    _, p = build(objectif=0, reaction=0, connaissance=0, compromis=0, horizon=2)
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
    del inv["answers"]["liquidite"]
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
