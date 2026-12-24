"""Comptes officiels des sociétés américaines : base EDGAR de la SEC, le régulateur des marchés aux États-Unis.

Gratuit, sans clé. Chaque chiffre vient d'un rapport déposé par la société (10-K annuel, 10-Q trimestriel) et garde le
lien vers ce rapport. Règles suivies :
- seuls les rapports comptables comptent ; pour une même période, le dernier chiffre publié remplace les précédents ;
- « 12 derniers mois » = dernier exercice + trimestres publiés depuis − mêmes trimestres de l'année précédente ;
- tous les chiffres d'un profil portent sur la même période : une ligne abandonnée par la société n'est jamais reprise ;
- par action, les divisions d'actions postérieures au rapport sont corrigées ;
- un chiffre qui ne peut pas être vérifié reste vide.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import date, timedelta
from functools import lru_cache
from typing import NamedTuple

import requests

from backend import settings

log = logging.getLogger(__name__)
SOURCE = "SEC (comptes officiels déposés par la société)"
FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK{:010d}.json"
COMPANY = "https://data.sec.gov/submissions/CIK{:010d}.json"
TICKERS = "https://www.sec.gov/files/company_tickers.json"
FILING = "https://www.sec.gov/Archives/edgar/data/{}/{}/{}-index.htm"
TIMEOUT = (5, 30)
GAP = 0.15                                 # la SEC accepte 10 demandes par seconde au plus
ANNUAL = {"10-K", "10-K/A", "10-KT", "20-F", "40-F"}
REPORTS = ANNUAL | {"10-Q", "10-Q/A"}

REVENUE = ("Revenues", "RevenuesNetOfInterestExpense", "RevenueFromContractWithCustomerExcludingAssessedTax",
           "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet")
INCOME = ("NetIncomeLoss", "ProfitLoss")
EQUITY = ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")
EPS = ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "EarningsPerShareBasic")
DIVIDEND = ("CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid")
PAID = ("PaymentsOfDividendsCommonStock", "PaymentsOfDividends")
WEIGHTED = ("WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic")


class Company(NamedTuple):
    ciks: tuple[int, ...]                  # numéros SEC ; plusieurs si la société a changé d'entité cotée
    sector: str
    activity: str


COMPANIES = {
    "AAPL": Company((320193,), "Technology", "iPhone, Mac, iPad et services : App Store, iCloud, paiements."),
    "MSFT": Company((789019,), "Technology", "Logiciels (Windows, Office), cloud Azure, jeux vidéo et LinkedIn."),
    "NVDA": Company((1045810,), "Technology", "Processeurs pour l'intelligence artificielle, les centres de données et le jeu vidéo."),
    "AMZN": Company((1018724,), "Consumer Cyclical", "Commerce en ligne, cloud (AWS), publicité et abonnements Prime."),
    "GOOGL": Company((1652044,), "Communication Services", "Recherche Google, YouTube, publicité en ligne, Android et cloud."),
    "META": Company((1326801,), "Communication Services", "Facebook, Instagram et WhatsApp, financés par la publicité."),
    "TSLA": Company((1318605,), "Consumer Cyclical", "Voitures électriques, batteries et équipements solaires."),
    "JPM": Company((19617,), "Financial Services", "Banque de détail, banque d'investissement et gestion d'actifs."),
    "V": Company((1403161,), "Financial Services", "Réseau mondial de paiement par carte."),
    "JNJ": Company((200406,), "Healthcare", "Médicaments et matériel médical."),
    "XOM": Company((2115436, 34088), "Energy", "Extraction, raffinage et vente de pétrole, de gaz et de produits chimiques."),
    "KO": Company((21344,), "Consumer Defensive", "Boissons sans alcool : Coca-Cola, Fanta, Sprite, eaux et jus."),
}
# Code d'activité (SIC) → secteur, pour les sociétés hors de la liste ci-dessus. Première plage qui convient.
SIC = [((1300, 1389), "Energy"), ((2900, 2999), "Energy"), ((1000, 1499), "Basic Materials"), ((1500, 1799), "Industrials"),
       ((2000, 2199), "Consumer Defensive"), ((2830, 2836), "Healthcare"), ((2800, 2899), "Basic Materials"),
       ((3570, 3579), "Technology"), ((3660, 3679), "Technology"), ((3710, 3716), "Consumer Cyclical"),
       ((3840, 3851), "Healthcare"), ((3400, 3999), "Industrials"), ((4000, 4799), "Industrials"),
       ((4800, 4899), "Communication Services"), ((4900, 4999), "Utilities"), ((5400, 5499), "Consumer Defensive"),
       ((5000, 5999), "Consumer Cyclical"), ((6500, 6599), "Real Estate"), ((6798, 6798), "Real Estate"),
       ((6000, 6799), "Financial Services"), ((7370, 7379), "Technology"), ((8000, 8099), "Healthcare")]


class Unavailable(LookupError):
    """Société inconnue de la SEC, ou comptes absents."""


_lock, _last = threading.Lock(), [0.0]


def _get(url: str) -> dict:
    with _lock:                            # une demande à la fois, espacées
        time.sleep(max(0.0, _last[0] + GAP - time.monotonic()))
        _last[0] = time.monotonic()
    contact = settings.get("SEC_CONTACT")
    r = requests.get(url, headers={"User-Agent": f"portfolio-tool/1.0 {contact}".strip()}, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


@lru_cache(maxsize=1)
def _directory() -> dict[str, int]:
    return {str(c["ticker"]).upper(): int(c["cik_str"]) for c in _get(TICKERS).values()}


def ciks(ticker: str) -> tuple[int, ...]:
    """Numéros SEC. Hors de la liste connue, l'annuaire de la SEC n'est ouvert qu'aux clients qui donnent un contact."""
    if ticker in COMPANIES:
        return COMPANIES[ticker].ciks
    if settings.get("SEC_CONTACT") and (cik := _directory().get(ticker.upper())):
        return (cik,)
    raise Unavailable(ticker)


def sector(ticker: str, sic: str | None) -> str | None:
    if ticker in COMPANIES:
        return COMPANIES[ticker].sector
    code = int(sic) if str(sic or "").isdigit() else 0
    return next((name for (lo, hi), name in SIC if lo <= code <= hi), None)


# --------------------------------------------------------------------------- #
# Lecture des comptes
# --------------------------------------------------------------------------- #
def _day(x: str) -> date:
    return date.fromisoformat(x)


def _length(row: dict) -> int:
    return (_day(row["end"]) - _day(row["start"])).days if row.get("start") else 0


def rows(facts: list[dict], tag: str, unit: str, space: str = "us-gaap") -> dict[tuple, dict]:
    """{(début, fin): ligne}. Une période republiée garde sa valeur la plus récente."""
    out: dict[tuple, dict] = {}
    for source in facts:
        for x in source["facts"].get(space, {}).get(tag, {}).get("units", {}).get(unit, []):
            key = (x.get("start"), x["end"])
            if x["form"] in REPORTS and (key not in out or x["filed"] >= out[key]["filed"]):
                out[key] = x | {"tag": tag, "unit": unit, "cik": source["cik"]}
    return out


def split_adjusted(table: dict[tuple, dict], splits: list[tuple[date, float]], shares: bool = False) -> dict[tuple, dict]:
    """Ramène un chiffre par action (ou un nombre d'actions) aux actions d'aujourd'hui."""
    out = {}
    for key, x in table.items():
        factor = 1.0
        for when, ratio in splits:
            if _day(x["filed"]) < when:
                factor *= ratio
        out[key] = x | {"val": x["val"] * factor if shares else x["val"] / factor}
    return out


def _near(table: dict, end: str, days: int, length: int) -> dict | None:
    """Ligne de même durée (à 8 jours près) finissant `days` jours avant `end` (exercices de 52 ou 53 semaines)."""
    found = [x for x in table.values() if x.get("start") and abs(_length(x) - length) <= 8
             and abs((_day(end) - _day(x["end"])).days - days) <= 10]
    return max(found, key=lambda x: x["filed"], default=None)


def last_year(table: dict, end: str) -> tuple[float, list[dict]] | None:
    """(valeur sur les 12 mois finissant à `end`, lignes utilisées)."""
    here = [x for x in table.values() if x["end"] == end and x.get("start")]
    if full := next((x for x in here if 350 <= _length(x) <= 380), None):
        return float(full["val"]), [full]
    if ytd := max((x for x in here if _length(x) < 350), key=_length, default=None):
        year = _near(table, ytd["start"], 1, 365)
        before = _near(table, end, 365, _length(ytd))
        if year and before:
            return float(year["val"]) + ytd["val"] - before["val"], [year, ytd, before]
    return None


def _first(facts: list[dict], tags: tuple[str, ...], unit: str, end: str, fix=lambda t: t):
    """Première ligne comptable renseignée jusqu'à `end` : (12 mois, lignes utilisées, table), sinon None."""
    for tag in tags:
        table = fix(rows(facts, tag, unit))
        if found := last_year(table, end):
            return *found, table
    return None


def _instant(facts: list[dict], tags: tuple[str, ...], unit: str, end: str, space: str = "us-gaap", late: int = 0) -> dict | None:
    """Dernier solde daté de `end` (ou au plus `late` jours après)."""
    for tag in tags:
        found = [x for x in rows(facts, tag, unit, space).values()
                 if not x.get("start") and 0 <= (_day(x["end"]) - _day(end)).days <= late]
        if found:
            return max(found, key=lambda x: (x["end"], x["filed"]))
    return None


def link(row: dict) -> str:
    return FILING.format(row["cik"], row["accn"].replace("-", ""), row["accn"])


def analyse(ticker: str, facts: list[dict], company: dict, splits: list[tuple[date, float]] = ()) -> dict:
    """Profil calculé à partir des comptes bruts. Montants en dollars, taux en fraction."""
    splits = list(splits)
    per_share = lambda t: split_adjusted(t, splits)
    income_rows = next((t for tag in INCOME if (t := rows(facts, tag, "USD"))), None)
    if not income_rows:
        raise Unavailable(ticker)
    end = max(x["end"] for x in income_rows.values() if x.get("start"))
    used: list[tuple[str, dict]] = []

    def keep(label: str, found):
        if found:
            used.extend((label, x) for x in found[1])
        return found

    income = keep("Bénéfice net", _first(facts, INCOME, "USD", end))
    sales = keep("Chiffre d'affaires", _first(facts, REVENUE, "USD", end))
    eps = _first(facts, EPS, "USD/shares", end, per_share)
    dividend = _first(facts, DIVIDEND, "USD/shares", end, per_share)
    weighted = None
    for tag in WEIGHTED:
        table = split_adjusted(rows(facts, tag, "shares"), splits, shares=True)
        here = [x for x in table.values() if x["end"] == end and x.get("start")]
        if here:
            weighted = min(here, key=_length)                  # moyenne du dernier trimestre publié
            break
    # Contrôle : bénéfice net ÷ nombre d'actions doit retrouver le bénéfice par action publié
    if eps and eps[0] and weighted and income and abs(income[0] / weighted["val"] / eps[0] - 1) > 0.25:
        log.warning("%s : bénéfice par action incohérent avec le bénéfice net, écarté", ticker)
        eps = None
    # Contrôle : dividende par action × actions doit retrouver le total versé. Sans nombre d'actions, rien n'est affiché
    paid = _first(facts, PAID, "USD", end)
    if dividend and (weighted is None or (paid and dividend[0] and abs(paid[0] / weighted["val"] / dividend[0] - 1) > 0.25)):
        log.warning("%s : dividende par action non vérifiable, écarté", ticker)
        dividend = None
    keep("Bénéfice par action", eps)
    keep("Dividende par action", dividend)

    shares = (_instant(facts, ("EntityCommonStockSharesOutstanding",), "shares", end, "dei", late=130)
              or _instant(facts, ("CommonStockSharesOutstanding",), "shares", end) or weighted)
    if shares:
        if shares is not weighted:
            shares = next(iter(split_adjusted({0: shares}, splits, shares=True).values()))
        used.append(("Nombre d'actions", shares))

    roe = None
    if now := _instant(facts, EQUITY, "USD", end):
        used.append(("Capitaux propres", now))
        before = [x for x in rows(facts, now["tag"], "USD").values()
                  if not x.get("start") and abs((_day(end) - _day(x["end"])).days - 365) <= 10]
        if before and income:
            old = max(before, key=lambda x: x["filed"])
            used.append(("Capitaux propres", old))
            mean = (now["val"] + old["val"]) / 2
            roe = income[0] / mean if mean > 0 else None

    growth = None
    if sales:
        ends = [x["end"] for x in sales[2].values() if abs((_day(end) - _day(x["end"])).days - 365) <= 10]
        past = last_year(sales[2], max(ends)) if ends else None
        growth = sales[0] / past[0] - 1 if past and past[0] > 0 else None

    where = company.get("addresses", {}).get("business", {})
    known = COMPANIES.get(ticker)
    latest = max((x for _, x in used), key=lambda x: x["filed"])
    return {
        "longName": company.get("name"), "sector": sector(ticker, company.get("sic")),
        "industry": company.get("sicDescription"),
        "country": where.get("country") if where.get("isForeignLocation") else "États-Unis", "currency": "USD",
        "longBusinessSummary": known.activity if known else None,
        "profitMargins": income[0] / sales[0] if income and sales and sales[0] > 0 else None,
        "revenueGrowth": growth, "returnOnEquity": roe, "mostRecentQuarter": end,
        "revenue": sales[0] if sales else None, "netIncome": income[0] if income else None,
        "eps": round(eps[0], 4) if eps else None, "dividend": round(dividend[0], 4) if dividend else None,
        "shares": float(shares["val"]) if shares else None,
        "annual": annual(facts, per_share),
        "facts": [{"chiffre": label, "du": x.get("start"), "au": x["end"], "valeur": x["val"], "unite": x["unit"],
                   "ligne": x["tag"], "rapport": x["form"], "publie": x["filed"], "lien": link(x)} for label, x in used],
        "filing": {"form": latest["form"], "filed": latest["filed"], "url": link(latest)},
    }


def annual(facts: list[dict], per_share, n: int = 5) -> list[dict]:
    """Les `n` derniers exercices complets : chiffre d'affaires, bénéfice net, bénéfice par action."""
    def by_year(tags: tuple[str, ...], unit: str, fix=lambda t: t) -> dict[str, float]:
        out: dict[str, float] = {}
        for tag in tags:
            for x in fix(rows(facts, tag, unit)).values():
                if x["form"] in ANNUAL and 350 <= _length(x) <= 380:
                    out.setdefault(x["end"], x["val"])
        return out
    income, sales, eps = by_year(INCOME, "USD"), by_year(REVENUE, "USD"), by_year(EPS, "USD/shares", per_share)
    return [{"exercice": e, "revenue": sales.get(e), "netIncome": income[e], "eps": eps.get(e)} for e in sorted(income)[-n:]]


def fetch(ticker: str) -> dict:
    """Profil d'une société, à jour. Lève `Unavailable` ou une erreur réseau."""
    from core import yahoo
    ids = ciks(ticker)
    facts = [_get(FACTS.format(c)) for c in ids]
    company = _get(COMPANY.format(ids[0]))
    try:
        splits = yahoo.splits(ticker)
    except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
        log.warning("%s : divisions d'actions inconnues (%s)", ticker, type(exc).__name__)
        splits = []
    return analyse(ticker, facts, company, [s for s in splits if s[0] > date.today() - timedelta(days=3650)])
