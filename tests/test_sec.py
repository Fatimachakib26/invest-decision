"""Comptes officiels (SEC) : 12 derniers mois, divisions d'actions, lignes abandonnées, source de secours, sans réseau."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from core import fundamentals as F
from core import sec

COMPANY = {"name": "Essai Inc", "sic": "3571", "sicDescription": "Electronic Computers",
           "addresses": {"business": {"stateOrCountry": "CA", "isForeignLocation": None}}}


def fact(start, end, val, form="10-Q", filed=None):
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed or end, "accn": "0000000001-26-000001"} \
        if start else {"end": end, "val": val, "form": form, "filed": filed or end, "accn": "0000000001-26-000001"}


def flow(year, q3, before, year0=None, before0=None):
    """Exercice 2025, neuf mois de 2026 et les mêmes neuf mois de 2025 (et l'année d'avant)."""
    out = [fact("2025-01-01", "2025-12-31", year, "10-K", "2026-02-01"), fact("2026-01-01", "2026-09-30", q3, filed="2026-10-20"),
           fact("2025-01-01", "2025-09-30", before, filed="2026-10-20")]
    if year0:
        out += [fact("2024-01-01", "2024-12-31", year0, "10-K", "2025-02-01"), fact("2024-01-01", "2024-09-30", before0, filed="2025-10-20")]
    return out


def source(cik=1, **tags):
    units = {"EarningsPerShareDiluted": "USD/shares", "CommonStockDividendsPerShareDeclared": "USD/shares",
             "WeightedAverageNumberOfDilutedSharesOutstanding": "shares"}
    return {"cik": cik, "facts": {"us-gaap": {t: {"units": {units.get(t, "USD"): v}} for t, v in tags.items()}}}


def base(**more):
    return source(**{"NetIncomeLoss": flow(100, 90, 70, 80, 60), "Revenues": flow(1000, 900, 700, 800, 600),
                     "EarningsPerShareDiluted": flow(10, 9, 7), "WeightedAverageNumberOfDilutedSharesOutstanding":
                     [fact("2026-07-01", "2026-09-30", 10, filed="2026-10-20")],
                     "StockholdersEquity": [fact(None, "2026-09-30", 500), fact(None, "2025-09-30", 300)], **more})


def test_last_twelve_months_growth_and_ratios():
    p = sec.analyse("ESSAI", [base()], COMPANY)
    assert p["revenue"] == 1000 + 900 - 700 and p["netIncome"] == 100 + 90 - 70 and p["eps"] == 12
    assert p["profitMargins"] == pytest.approx(120 / 1200)
    assert p["revenueGrowth"] == pytest.approx(1200 / (800 + 700 - 600) - 1)
    assert p["returnOnEquity"] == pytest.approx(120 / 400)                      # moyenne de 500 et 300
    assert p["mostRecentQuarter"] == "2026-09-30" and p["sector"] == "Technology" and p["country"] == "États-Unis"
    assert [a["exercice"] for a in p["annual"]] == ["2024-12-31", "2025-12-31"]
    assert all(f["lien"].startswith("https://www.sec.gov/Archives/edgar/data/1/") for f in p["facts"])


def test_share_split_is_corrected_before_and_after_the_report():
    # Division par 10 en juin 2026 : le rapport annuel de février est ancien, celui d'octobre est déjà corrigé
    eps = [fact("2025-01-01", "2025-12-31", 100, "10-K", "2026-02-01"), *flow(10, 9, 7)[1:]]
    p = sec.analyse("ESSAI", [base(EarningsPerShareDiluted=eps)], COMPANY, [(date(2026, 6, 10), 10.0)])
    assert p["eps"] == 12 and p["annual"][-1]["eps"] == 10
    # Division après le dernier rapport : le bénéfice par action et le nombre d'actions suivent le nouveau cours
    p = sec.analyse("ESSAI", [base()], COMPANY, [(date(2026, 11, 2), 2.0)])
    assert p["eps"] == 6 and p["shares"] == 20


def test_abandoned_lines_and_other_documents_are_never_used():
    old = [fact(None, "2011-09-30", 9), fact(None, "2010-09-30", 9)]
    p = sec.analyse("ESSAI", [base(StockholdersEquity=old)], COMPANY)
    assert p["returnOnEquity"] is None
    income = [*flow(100, 90, 70), fact("2026-01-01", "2026-09-30", 5, "DEF 14A", "2026-12-09")]
    assert sec.analyse("ESSAI", [base(NetIncomeLoss=income)], COMPANY)["netIncome"] == 120
    with pytest.raises(sec.Unavailable):
        sec.analyse("ESSAI", [source()], COMPANY)


def test_unverifiable_figures_stay_empty():
    wrong = sec.analyse("ESSAI", [base(EarningsPerShareDiluted=flow(50, 45, 35))], COMPANY)
    assert wrong["eps"] is None and wrong["netIncome"] == 120
    dividend = dict(CommonStockDividendsPerShareDeclared=flow(1, .9, .7), PaymentsOfDividends=flow(10, 9, 7))
    assert sec.analyse("ESSAI", [base(**dividend)], COMPANY)["dividend"] == pytest.approx(1.2)
    dividend["PaymentsOfDividends"] = flow(100, 90, 70)
    assert sec.analyse("ESSAI", [base(**dividend)], COMPANY)["dividend"] is None


def test_company_with_a_new_sec_number_keeps_its_history():
    new = source(2, NetIncomeLoss=flow(0, 90, 70)[1:], Revenues=flow(0, 900, 700)[1:])
    old = source(1, NetIncomeLoss=flow(100, 0, 0)[:1], Revenues=flow(1000, 0, 0)[:1])
    p = sec.analyse("ESSAI", [new, old], COMPANY)
    assert p["netIncome"] == 120 and {f["lien"].split("/data/")[1][0] for f in p["facts"]} == {"1", "2"}


def test_contact_goes_only_in_the_sec_header(monkeypatch):
    seen = []

    class Answer:
        def raise_for_status(self): ...
        def json(self): return {"0": {"ticker": "ABC", "cik_str": 7}}
    monkeypatch.setattr(sec.requests, "get", lambda url, headers, timeout: seen.append((url, headers["User-Agent"])) or Answer())
    monkeypatch.delenv("SEC_CONTACT", raising=False)
    monkeypatch.setattr(sec.settings, "get", lambda name, default="": "")
    sec._directory.cache_clear()
    with pytest.raises(sec.Unavailable):
        sec.ciks("ABC")
    assert not seen                                             # sans contact, l'annuaire n'est pas demandé
    monkeypatch.setattr(sec.settings, "get", lambda name, default="": "moi@exemple.test")
    assert sec.ciks("ABC") == (7,) and sec.ciks("AAPL") == (320193,)
    sec._directory.cache_clear()
    assert [u for u, _ in seen] == [sec.TICKERS] and seen[0][1].endswith("moi@exemple.test") and "moi" not in seen[0][0]


def test_profile_is_read_once_a_day_then_falls_back(tmp_path, monkeypatch):
    calls = []

    def good(t):
        calls.append(t)
        return {"longName": "Abc", "eps": 2.0, "currency": "USD"}

    def down(t):
        raise ConnectionError("hors ligne")
    assert F.get_profile("ABC", [("SEC", down), ("Yahoo", good)], tmp_path)["_source"] == "Yahoo"
    assert F.get_profile("ABC", [("SEC", good)], tmp_path)["longName"] == "Abc" and calls == ["ABC"]    # copie du jour

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(days=2)
    monkeypatch.setattr(F, "datetime", Later)
    old = F.get_profile("ABC", [("SEC", down)], tmp_path)
    assert old["eps"] == 2.0 and "copie locale du" in old["_source"]


def test_price_ratios():
    p = dict.fromkeys(F.FIELDS) | {"currency": "USD", "eps": 5.0, "shares": 10.0, "dividend": 2.0}
    q = F.with_price(p, 100.0)
    assert (q["trailingPE"], q["marketCap"], q["dividendYield"]) == (20.0, 1000.0, 0.02)
    assert F.with_price(p | {"eps": -1.0}, 100.0)["trailingPE"] is None         # perte : pas de PER
    assert F.with_price(p, 100.0, "MAD")["trailingPE"] is None                  # cours et comptes dans deux devises
