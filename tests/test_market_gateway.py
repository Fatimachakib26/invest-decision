"""Passerelle de données : priorité des sources, quotas, ajustements, copies récentes. Aucun réseau."""
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

import core.market_gateway as G
from core import yahoo
from core.data_loader import PriceCache, load_prices

START, END = date(2024, 1, 1), date(2024, 1, 5)
DAYS = ["2024-01-02", "2024-01-03"]


class Resp:
    def __init__(self, data, status=200):
        self._d, self.status_code, self.ok = data, status, status < 400

    def json(self):
        return self._d


@pytest.fixture
def web(monkeypatch):
    """Faux Internet : {hôte: fonction(url, params, headers) → Resp}. Journalise les appels."""
    calls, hosts = [], {}

    def get(url, params, headers, timeout):
        calls.append((url, params, headers))
        return next(f for h, f in hosts.items() if h in url)(url, params, headers)
    monkeypatch.setattr(G.requests, "get", get)
    monkeypatch.setenv("TIINGO_API_KEY", "cle-t")
    monkeypatch.setenv("TWELVE_DATA_API_KEY", "cle-d")
    monkeypatch.setattr(G, "QUOTAS", {})
    hosts["tiingo"] = lambda *a: Resp([{"date": f"{d}T00:00:00.000Z", "close": 200, "adjClose": 100.0 + i}
                                       for i, d in enumerate(DAYS)])
    hosts["twelvedata"] = lambda *a: Resp({"status": "ok", "values": [{"datetime": d, "close": "50.5"}
                                                                      for d in reversed(DAYS)]})
    hosts["frankfurter"] = lambda *a: Resp([{"date": d, "base": "EUR", "quote": "MAD", "rate": 10.8} for d in DAYS])
    return calls, hosts


# ------------------------------------------------------------------ accès direct à Yahoo
def _chart(adj=(90.0, 91.0, None, 92.0), tz="America/New_York"):
    stamps = [int(pd.Timestamp(d + " 09:30", tz=tz).timestamp()) for d in ("2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05")]
    return {"chart": {"result": [{"meta": {"exchangeTimezoneName": tz, "currency": "USD"}, "timestamp": stamps,
                                  "indicators": {"quote": [{"close": [100, 101, 102, 103]}], "adjclose": [{"adjclose": list(adj)}]}}]}}


def test_direct_yahoo_reads_adjusted_closes_on_the_right_day():
    s = yahoo.parse_chart(_chart()["chart"]["result"][0])
    assert list(s) == [90.0, 91.0, 92.0]                             # ajustés, valeur manquante ignorée
    assert list(s.index.strftime("%Y-%m-%d")) == ["2024-01-02", "2024-01-03", "2024-01-05"]
    # Minuit à Londres en été = 23 h la veille en temps universel : la date reste celle de la place
    r = _chart()["chart"]["result"][0] | {"timestamp": [int(pd.Timestamp("2024-07-01", tz="Europe/London").timestamp())],
                                          "meta": {"exchangeTimezoneName": "Europe/London"},
                                          "indicators": {"quote": [{"close": [1.07]}]}}
    assert list(yahoo.parse_chart(r).index.strftime("%Y-%m-%d")) == ["2024-07-01"]


def test_yfinance_is_only_asked_for_what_direct_access_missed(monkeypatch):
    import core.data_loader as L
    asked = []

    def get(path, params):
        if "BAD" in path:
            raise yahoo.requests.ConnectionError("bloqué")
        return _chart()

    def backup(tickers, start, end):
        asked.append(tickers)
        return pd.DataFrame({"BAD": [5.0]}, index=pd.to_datetime(["2024-01-02"]))
    monkeypatch.setattr(yahoo, "_get", get)
    monkeypatch.setattr(L, "yfinance_download", backup)
    df = L.yahoo_download(["SPY", "BAD"], START, END)
    assert asked == [["BAD"]] and list(df.columns) == ["SPY", "BAD"]
    assert df["SPY"].dropna().tolist() == [90.0, 91.0, 92.0] and df["BAD"].dropna().tolist() == [5.0]
    L.yahoo_download(["SPY"], START, END)
    assert len(asked) == 1


def no_yahoo(tickers, start, end):
    raise AssertionError(f"Yahoo ne devait pas être appelé : {tickers}")


def test_tiingo_first_uses_adjusted_close_and_header_key(web):
    calls, _ = web
    df = G.download(["SPY", "EURMAD=X"], START, END, yahoo=no_yahoo)
    assert df["SPY"].tolist() == [100.0, 101.0]                      # adjClose, pas close
    assert df.attrs["providers"] == {"SPY": "Tiingo", "EURMAD=X": "Frankfurter"}
    assert all("cle-" not in url + str(params) for url, params, _ in calls)     # clé jamais dans l'adresse
    assert calls[0][2]["Authorization"] == "Token cle-t"


@pytest.mark.parametrize("status", [401, 429, 500])
def test_twelve_data_takes_over_with_dividends_adjusted(web, status):
    calls, hosts = web
    hosts["tiingo"] = lambda *a: Resp({"detail": "x"}, status)
    df = G.download(["IEF"], START, END, yahoo=no_yahoo)
    assert df.attrs["providers"]["IEF"] == "Twelve Data" and df["IEF"].index.is_monotonic_increasing
    assert calls[-1][1]["adjust"] == "all"
    assert df.attrs["notes"][0].startswith("Tiingo")


def test_yahoo_is_last_resort_and_only_for_missing(web):
    _, hosts = web
    hosts["tiingo"] = lambda url, *a: Resp(None, 404) if "KO" in url else Resp([{"date": "2024-01-02", "adjClose": 1.0}])
    hosts["twelvedata"] = lambda *a: Resp({"status": "error", "code": 429, "message": "x"})
    asked = []

    def yahoo(t, s, e):
        asked.extend(t)
        return pd.DataFrame({x: [5.0] for x in t}, index=pd.to_datetime(["2024-01-02"]))
    df = G.download(["SPY", "KO", "MC.PA"], START, END, yahoo=yahoo)
    assert asked == ["KO", "MC.PA"] and df.attrs["providers"]["SPY"] == "Tiingo"


def test_without_keys_uses_yahoo_for_prices(web, monkeypatch):
    calls, _ = web
    monkeypatch.delenv("TIINGO_API_KEY")
    monkeypatch.delenv("TWELVE_DATA_API_KEY")
    df = G.download(["SPY"], START, END, yahoo=lambda t, s, e: pd.DataFrame({"SPY": [1.0]}, index=pd.to_datetime(DAYS[:1])))
    assert calls == [] and df.attrs["providers"] == {"SPY": "Yahoo Finance"}


def test_unreadable_answer_goes_to_next_source(web):
    _, hosts = web
    hosts["tiingo"] = lambda *a: Resp([{"autre": 1}])
    assert G.download(["SPY"], START, END, yahoo=no_yahoo).attrs["providers"]["SPY"] == "Twelve Data"


def test_quota_blocks_before_calling_and_reopens():
    t = [0.0]
    q = G.Quota((2, 60), (3, 3600), clock=lambda: t[0])
    assert [q.take(), q.take(), q.take()] == [True, True, False]
    t[0] = 61
    assert q.take() and not q.take()                                  # la limite horaire reste comptée
    t[0] = 3700
    assert q.take()


# ----------------------------- copies récentes ----------------------------- #
def _down(provider, value, calls):
    def dl(tickers, start, end):
        calls.append(list(tickers))
        df = pd.DataFrame({t: [value, value] for t in tickers}, index=pd.to_datetime(DAYS))
        df.attrs["providers"] = {t: provider for t in tickers}
        return df
    return dl


def _load(tmp, dl, now, start=START, **kw):
    return load_prices(["SPY"], start, END, cache_dir=tmp, downloader=dl, currency_fn=lambda t: "USD", retry_delay=0,
                       fresh_for=timedelta(hours=12), now=lambda: now, **kw)


def test_recent_copy_is_not_downloaded_again(tmp_path):
    calls, t0 = [], datetime(2024, 1, 5, 9)
    dl = _down("Tiingo", 1.0, calls)
    _load(tmp_path, dl, t0)
    md = _load(tmp_path, dl, t0 + timedelta(hours=11))
    assert len(calls) == 1 and md.status == "live" and md.providers["SPY"] == "Tiingo"
    _load(tmp_path, dl, t0 + timedelta(hours=13))
    assert len(calls) == 2
    _load(tmp_path, dl, t0 + timedelta(hours=14), start=date(2020, 1, 1))     # période plus longue demandée
    assert len(calls) == 3


def test_series_from_two_sources_are_never_merged(tmp_path):
    c = PriceCache(tmp_path)
    old = pd.Series([1.0, 1.0], index=pd.to_datetime(["2023-12-01", "2024-01-02"]))
    c.save("SPY", old, datetime(2024, 1, 2), "USD", "Yahoo Finance", START)
    c.save("SPY", pd.Series([9.0], index=pd.to_datetime(["2024-01-02"])), datetime(2024, 1, 3), "USD", "Tiingo", START)
    assert c.load_series("SPY").tolist() == [9.0]


def test_copy_is_restored_from_the_database_after_restart(tmp_path):
    from backend.db import Database
    db = Database(path=tmp_path / "b" / "accounts.db")
    s = pd.Series([1.0, 2.0], index=pd.to_datetime(DAYS))
    PriceCache(tmp_path / "x", mirror=db).save("SPY", s, datetime(2024, 1, 3), "USD", "Tiingo", START)
    c = PriceCache(tmp_path / "neuf", mirror=db)                       # disque vide, comme après un redémarrage
    c.restore("SPY")
    assert c.load_series("SPY").tolist() == [1.0, 2.0] and c.provider("SPY") == "Tiingo"


def test_dirham_uses_bank_al_maghrib_then_blend_and_drops_weekends(web):
    calls, hosts = web
    rows = [{"date": d, "quote": "MAD", "rate": r} for d, r in
            (("2026-12-18", 11.08), ("2026-12-19", 11.09), ("2026-12-20", 11.09), ("2026-12-21", 11.07))]
    hosts["frankfurter"] = lambda *a: Resp(rows)
    s = G.frankfurter("EURMAD=X", date(2026, 12, 18), date(2026, 12, 21))
    assert calls[-1][1]["providers"] == "BAM" and list(s) == [11.08, 11.07]
    hosts["frankfurter"] = lambda *a: Resp({}, 503) if "providers" in calls[-1][1] else Resp(rows)
    assert len(G.frankfurter("EURMAD=X", date(2026, 12, 18), date(2026, 12, 21))) == 2
    assert "providers" not in calls[-1][1]


def test_recent_official_rate_preferred_to_yahoo(tmp_path):
    days = pd.bdate_range("2026-12-01", "2026-12-18")

    def source(name, value):
        def fetch(tickers, start, end):
            df = pd.DataFrame({t: value for t in tickers}, index=days)
            df.attrs.update(providers={t: name for t in tickers}, notes=[])
            return df
        return fetch
    kw = dict(cache_dir=tmp_path, currency_fn=lambda t: "MAD", retry_delay=0)
    load_prices(["EURMAD=X"], date(2026, 12, 1), date(2026, 12, 18), downloader=source("Frankfurter", 11.06), **kw)
    md = load_prices(["EURMAD=X"], date(2026, 12, 1), date(2026, 12, 21), downloader=source("Yahoo Finance", 10.7), **kw)
    assert md.prices["EURMAD=X"].iloc[-1] == 11.06 and md.providers["EURMAD=X"] == "Frankfurter"
    late = load_prices(["EURMAD=X"], date(2026, 12, 1), date(2027, 1, 20), downloader=source("Yahoo Finance", 10.7), **kw)
    assert late.providers["EURMAD=X"] == "Yahoo Finance"


# ------------------------------------------------------------------ actualités
RSS = """<?xml version="1.0"?><rss><channel>
<item><title> Taux : ce qui change </title><link>https://exemple.ma/a</link><pubDate>Wed, 23 Dec 2026 10:00:00 +0100</pubDate></item>
<item><title>Sans date</title><link>https://exemple.ma/b</link></item>
<item><title>Lien dangereux</title><link>javascript:alert(1)</link><pubDate>Wed, 23 Dec 2026 10:00:00 GMT</pubDate></item>
</channel></rss>"""


def test_news_feed_keeps_only_complete_and_safe_articles():
    from core.investor.news import parse
    items = parse(RSS.encode(), "Exemple")
    assert [(x["titre"], x["lien"], str(x["date"])) for x in items] == [
        ("Taux : ce qui change", "https://exemple.ma/a", "2026-12-23 09:00:00")]
    with pytest.raises(ValueError):
        parse(b'<!DOCTYPE r [<!ENTITY a "x">]><rss/>', "Exemple")


def test_news_survives_a_silent_newspaper(monkeypatch):
    import requests

    from core.investor import news

    def get(url, **kw):
        if "hespress" in url:
            raise requests.ConnectionError("hors ligne")
        r = requests.Response()
        r.status_code, r._content = 200, RSS.encode()
        return r
    monkeypatch.setattr(news.requests, "get", get)
    assert {x["editeur"] for x in news.latest("Économie au Maroc")} == {"Médias24", "Challenge"}
