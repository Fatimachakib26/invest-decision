"""Accès direct à Yahoo Finance : cours ajustés, divisions d'actions, devise de cotation, actualités.

yfinance se connecte en imitant Chrome. Certains réseaux (box, pare-feu d'entreprise ou d'école) bloquent ces
connexions sans répondre : chaque ticker attendait alors 10 secondes avant d'échouer, et aucun plan ne pouvait être
calculé. Ici, de simples requêtes HTTP suffisent. yfinance reste utilisé en secours. Les comptes des sociétés viennent de la SEC (core/sec.py).
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from urllib.parse import quote

import pandas as pd
import requests

log = logging.getLogger(__name__)
HOST = "https://query1.finance.yahoo.com"
HEADERS = {"User-Agent": "portfolio-tool/1.0", "Accept": "application/json"}     # refus (429) sans nom de client
TIMEOUT = (5, 15)                          # connexion, lecture


def _get(path: str, params: dict) -> dict:
    r = requests.get(HOST + path, params=params, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _chart(symbol: str, params: dict) -> dict:
    return _get(f"/v8/finance/chart/{quote(symbol, safe='')}", params)["chart"]["result"][0]


def parse_chart(result: dict) -> pd.Series:
    """Clôtures ajustées (dividendes et divisions), datées dans le fuseau de la place de cotation."""
    stamps = result.get("timestamp") or []
    if not stamps:
        return pd.Series(dtype=float)
    found = result["indicators"]
    values = (found["adjclose"][0]["adjclose"] if found.get("adjclose") else found["quote"][0]["close"])
    idx = pd.to_datetime(stamps, unit="s", utc=True).tz_convert(result["meta"]["exchangeTimezoneName"])
    s = pd.Series(pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(), index=idx.tz_localize(None).normalize(), dtype=float)
    s = s[s > 0].sort_index()
    return s[~s.index.duplicated(keep="last")]


def history(symbol: str, start: date, end: date) -> pd.Series:
    """Cours quotidiens ajustés sur [start, end], `end` inclus."""
    def stamp(d: date) -> int:
        return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
    s = parse_chart(_chart(symbol, {"period1": stamp(start), "period2": stamp(end + timedelta(days=1)), "interval": "1d",
                                    "events": "div,splits"}))
    return s.loc[pd.Timestamp(start):pd.Timestamp(end)]


def histories(symbols: list[str], start: date, end: date) -> dict[str, pd.Series]:
    """Séries obtenues, 6 symboles à la fois. Un symbole absent du résultat n'a pas répondu."""
    def one(symbol: str) -> pd.Series | None:
        try:
            return history(symbol, start, end)
        except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
            log.warning("Yahoo Finance, %s : %s", symbol, type(exc).__name__)
            return None
    with ThreadPoolExecutor(6) as pool:
        found = dict(zip(symbols, pool.map(one, symbols)))
    return {t: s for t, s in found.items() if s is not None and len(s)}


def quote_currency(symbol: str) -> str | None:
    return _chart(symbol, {"range": "5d", "interval": "1d"})["meta"].get("currency")


def splits(symbol: str) -> list[tuple[date, float]]:
    """Divisions d'actions des dix dernières années : (date, nombre d'actions nouvelles pour une ancienne)."""
    found = _chart(symbol, {"range": "10y", "interval": "1mo", "events": "splits"}).get("events", {}).get("splits", {})
    return sorted((datetime.fromtimestamp(x["date"], timezone.utc).date(), x["numerator"] / x["denominator"])
                  for x in found.values())


def news(query: str, n: int) -> list[dict]:
    """Articles, du plus récent au plus ancien : title, publisher, link, providerPublishTime, relatedTickers.
    Sans `newsQueryId`, Yahoo ne renvoie que quelques articles, parfois vieux de plusieurs mois."""
    found = _get("/v1/finance/search", {"q": query, "newsCount": n, "quotesCount": 0, "enableFuzzyQuery": "false",
                                        "newsQueryId": "news_cie_vespa"}).get("news") or []
    unique = {a.get("title"): a for a in reversed(found)}       # une même dépêche arrive souvent plusieurs fois
    return sorted(unique.values(), key=lambda a: a.get("providerPublishTime") or 0, reverse=True)


@lru_cache(maxsize=1)
def session():
    """Session pour yfinance : imitation de Chrome si le réseau la laisse passer, connexion ordinaire sinon.
    Testé une seule fois par processus."""
    from curl_cffi import requests as curl
    chrome = curl.Session(impersonate="chrome")
    try:
        chrome.get(HOST, timeout=4)
        return chrome
    except curl.RequestsError:
        log.warning("Connexion imitant Chrome bloquée par le réseau : connexion ordinaire pour yfinance.")
        return curl.Session()
