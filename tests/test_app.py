"""Application : pages du laboratoire accessibles, données rafraîchies, imports, textes échappés, lanceur."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.data_loader import MarketData
from core.fundamentals import FIELDS
from core.investor import providers as P
from core.investor import transactions as T
from core.investor.formats import parse_date
from tests.synthetic import make_prices

ROOT = Path(__file__).resolve().parents[1]
LAB = ["dashboard", "optimization", "backtesting", "risk_analysis", "portfolios", "comparator", "indicators",
       "asset_analysis", "settings", "sources"]


@pytest.fixture
def lab(tmp_path, monkeypatch):
    """Application en visiteur, avec des cours synthétiques à la place des sources en ligne."""
    import components.data_service as ds
    from backend import db
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "LOCAL_FILE", tmp_path / "accounts.db")
    monkeypatch.setattr("core.fundamentals.get_profile", lambda t: dict.fromkeys(FIELDS) | {
        "currency": "USD", "eps": 5.0, "shares": 1e9, "revenue": 5e10, "netIncome": 5e9, "revenueGrowth": .1,
        "mostRecentQuarter": "2026-09-30", "_source": "Essai", "_date": "2026-12-01T10:00",
        "annual": [{"exercice": "2025-12-31", "revenue": 4e10, "netIncome": 4e9, "eps": None}],
        "facts": [{"chiffre": "Bénéfice net", "du": "2025-01-01", "au": "2025-12-31", "valeur": 4e9, "unite": "USD",
                   "ligne": "NetIncomeLoss", "rapport": "10-K", "publie": "2026-02-01", "lien": "https://www.sec.gov/"}],
        "filing": {"form": "10-K", "filed": "2026-02-01", "url": "https://www.sec.gov/"}})
    calls = []

    def fake(tickers, start, end, nonce):
        calls.append((tickers, nonce))
        px = make_prices(list(tickers), start=str(start), end=str(end))
        return MarketData(prices=px, source=dict.fromkeys(tickers, "live"), fetched_at=dict.fromkeys(tickers, datetime.now()),
                          currencies=dict.fromkeys(tickers, "USD"), providers=dict.fromkeys(tickers, "Tiingo"))
    monkeypatch.setattr(ds, "_cached_load", fake)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90)
    at.session_state["authenticated"] = True
    at.session_state["user"] = None
    at.session_state["user_name"] = "Invité"
    at.calls = calls
    return at


@pytest.mark.parametrize("page", LAB)
def test_lab_page_is_reachable_and_runs(lab, page):
    lab.run()
    lab.switch_page(f"views/{page}.py").run()
    assert not lab.exception, lab.exception[0].value


def test_custom_portfolio_is_normalized_then_saved(lab):
    lab.run()
    lab.switch_page("views/portfolios.py").run()
    boxes = [w for w in lab.number_input if str(w.key).startswith("cb_")]
    boxes[0].set_value(70.0).run()
    next(b for b in lab.button if b.key == "cb_norm").click().run()
    assert not lab.exception
    assert sum(w.value for w in lab.number_input if str(w.key).startswith("cb_")) == pytest.approx(100)
    assert any("Somme : 100,0" in m.value and "✅" in m.value for m in lab.markdown)


def test_every_lab_page_is_listed_in_tools():
    text = (ROOT / "views" / "investor" / "tools.py").read_text(encoding="utf-8")
    assert all(f'L + "{p}.py"' in text for p in LAB)


def test_refresh_and_new_settings_reload_the_market(lab):
    """Ancien défaut : les cours du premier chargement restaient affichés toute la session."""
    lab.run()
    lab.switch_page("views/risk_analysis.py").run()
    lab.run()
    assert len(lab.calls) == 1                                     # rien n'a changé : pas de nouveau chargement
    lab.session_state["refresh_nonce"] = 1
    lab.run()
    assert len(lab.calls) == 2
    lab.session_state["params"].tickers = ["AAPL", "MSFT"]
    lab.run()
    assert len(lab.calls) == 3 and lab.calls[-1][0] == ("AAPL", "MSFT", "SPY")


# ------------------------------------------------------------------ dates importées
@pytest.mark.parametrize("text,iso", [("03/04/2026", "2026-04-03"), ("2026-03-04", "2026-03-04"), ("13.12.2025", "2025-12-13"),
                                      ("2026-03-04 00:00:00", "2026-03-04"), ("3/4/2026", "2026-04-03")])
def test_dates_are_read_the_french_way(text, iso):
    assert f"{parse_date(text):%Y-%m-%d}" == iso


@pytest.mark.parametrize("bad", ["", None, "abc", float("nan")])
def test_unreadable_date_is_an_error(bad):
    with pytest.raises(ValueError):
        parse_date(bad)


def test_import_keeps_good_rows_and_reports_the_others():
    raw = "date;type;montant\n;versement;100\n03/04/2026;versement;100,5\n".encode()
    good, errs = T.parse_import(raw, "a.csv", "MAD")
    assert [(g["date"], g["montant"]) for g in good] == [("2026-04-03", 100.5)]
    assert len(errs) == 1 and errs[0].startswith("Ligne 2")
    assert T.parse_import(b"", "a.csv", "MAD") == ([], ["Le fichier est vide."])


@pytest.mark.parametrize("first,second", [("2026-03-04", "2026-03-05"), ("04/03/2026", "05/03/2026")])
def test_imported_prices_keep_day_and_month(first, second):
    s, errs, _ = P.import_prices(f"date;prix\n{first};10\n{second};11\n".encode(), "p.csv", "ATW", "Bourse", "MAD")
    assert not errs and list(s.index.strftime("%Y-%m-%d")) == ["2026-03-04", "2026-03-05"]


# ------------------------------------------------------------------ textes extérieurs
def test_external_text_is_escaped(monkeypatch):
    import components.investor_ui as ui
    out = []
    monkeypatch.setattr(ui, "html", out.append)
    ui.show_news([{"titre": "<img src=x>", "editeur": "A<b>", "lien": "javascript:alert(1)", "date": None, "tickers": ["<i>"]}])
    assert "<img" not in out[0] and "javascript:" not in out[0] and "<i>" not in out[0] and "&lt;img" in out[0]


def test_display_name_is_escaped_on_the_home_page(lab, monkeypatch):
    from core.investor.accounts import Accounts
    assert Accounts().create("salma", "abcdef12", "abcdef12", "<u>Salma</u>") == []
    lab.session_state["user"], lab.session_state["user_name"] = "salma", "<u>Salma</u>"
    lab.run()
    text = " ".join(m.value for m in lab.markdown)
    assert not lab.exception and "Bonjour &lt;u&gt;Salma" in text and "<u>Salma" not in text


# ------------------------------------------------------------------ application installable et lanceur
def test_manifest_icons_exist():
    m = json.loads((ROOT / "static" / "manifest.json").read_text(encoding="utf-8"))
    assert m["display"] == "standalone" and {i["sizes"] for i in m["icons"]} == {"192x192", "512x512"}
    assert all((ROOT / "static" / i["src"].rsplit("/", 1)[1]).exists() for i in m["icons"])


def test_launcher_finds_a_free_port_and_ignores_a_stale_one(tmp_path, monkeypatch):
    import socket

    import lancer
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        busy = s.getsockname()[1]
        monkeypatch.setattr(lancer, "range", lambda *a: [busy, 65000], raising=False)
        assert lancer.free_port() == 65000
    monkeypatch.setattr(lancer, "PORT_FILE", tmp_path / "port")
    assert lancer.running_port() is None
    (tmp_path / "port").write_text("1")                            # ancien port, plus rien n'écoute
    assert lancer.running_port() is None
