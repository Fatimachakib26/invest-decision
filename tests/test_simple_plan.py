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


def answers(horizon=10, objectif=2, connaissance=1, part=2, reaction=2, perte=2, reserve="oui"):
    return {"market": "MA", "currency": "MAD", "residence": "MA", "initial": 50_000.0, "monthly": 1_000.0,
            "horizon": horizon, "emergency": reserve,
            "answers": dict(objectif=objectif, connaissance=connaissance, part=part, reaction=reaction, perte=perte)}


def build(**kw):
    inv = answers(**kw)
    S.set_profile(inv)
    return inv, S.build(inv, D, strategies, demo=True)


def test_screens_cover_every_question_with_same_number_of_choices():
    opts = {k: o for k, _, _, o in S.SCREENS}
    for key, _, choices, *_ in QUESTIONS:
        if key == "horizon":
            assert "duree" in opts
        elif key == "perte":
            assert len(S.LOSS_LABELS) == len(choices) == len(ACCEPTED_LOSS)
        else:
            assert len(opts[key]) == len(choices)


@pytest.mark.parametrize("perte", [1, 2, 3])
@pytest.mark.parametrize("goal", [0, 3])
def test_plan_never_exceeds_accepted_loss(perte, goal):
    _, p = build(perte=perte, objectif=goal, reaction=max(1, perte), part=2)
    assert p.ok
    assert p.worst * p.share <= p.accepted + 1e-9


def test_partial_investment_reduces_amounts_and_is_explained():
    _, p = build(perte=1)
    assert p.share < 1 and p.inv["initial"] == pytest.approx(50_000 * p.share, abs=100)
    assert "placez seulement" in p.adapted


def test_no_loss_accepted_means_no_market_plan():
    _, p = build(perte=0, objectif=0, reaction=0, horizon=2)
    assert not p.ok


def test_less_risk_never_raises_risk():
    inv, p = build(perte=3, objectif=3, reaction=3, part=3, connaissance=3, horizon=20)
    i = ORDER.index(p.profile)
    assert i > 0
    q = S.build(inv, D, strategies, True, ORDER[i - 1])
    assert q.worst <= p.worst + 1e-9


def test_same_numbers_as_detailed_engine():
    inv, p = build(perte=3, objectif=3, reaction=3, part=3, connaissance=3, horizon=20)
    engine = Planner(inv, True)
    res = engine.results(strategies(engine, D["prix"]), D)
    assert res["pj"].resume.loc[20, "Médian"] == pytest.approx(p.res["pj"].resume.loc[20, "Médian"])
    assert engine.build_plan(res)["resume"]["median"] == pytest.approx(p.res["pj"].resume.loc[20, "Médian"])


def test_incomplete_answers():
    inv = answers()
    assert S.complete(inv)
    del inv["answers"]["part"]
    assert not S.complete(inv)


def test_money_has_no_negative_zero():
    assert money(-0.2, "MAD") == money(0, "MAD")


# ------------------------------------------------------------------ pages (données fictives, base temporaire)
PAGES = ["home", "plan", "assets", "account", "tools", "follow", "portfolio", "simulator", "compare", "journey",
         "decision_help", "explorer", "dashboard", "markets_page", "glossary", "example", "method", "presentation"]


@pytest.fixture
def app(tmp_path, monkeypatch):
    import backend.db as db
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
    assert any("Votre plan" in m.value for m in app.markdown)


def test_unaffordable_share_is_explained_in_plain_words():
    from types import SimpleNamespace as N
    from core.investor.simple_plan import _result
    suit = N(controles=[N(code="achetable", etat="echec", libelle="Budget", detail="45 % ne peut pas être achetée (0 part).")])
    text = _result({"profile": "modere"}, True, {}, suit, .1, .15).checks[0]
    assert "fractions de part" in text and "0 part" not in text


def test_returning_user_is_told_when_the_database_is_down(monkeypatch):
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    from backend.db import BackendUnavailable
    from core.investor.accounts import Accounts
    from components import session

    def down(self, token):
        raise BackendUnavailable("Base injoignable.")
    monkeypatch.setattr(Accounts, "resume_session", down)
    monkeypatch.setattr(session, "st", type("S", (), {"session_state": st.session_state,
                                                       "context": type("C", (), {"cookies": {session.COOKIE: "x"}})})())
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    assert not at.exception and "momentanément inaccessible" in at.error[0].value
