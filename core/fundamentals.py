"""
Profil et comptes d'une société : SEC d'abord (comptes officiels, core/sec.py), Yahoo Finance en secours.

Les champs manquants valent None (affichés « non disponible »). Chaque profil est gardé sur disque avec sa date : il est
relu une fois par jour, et la dernière version connue est réutilisée et datée si Internet est coupé.
Ce qui dépend du cours (PER, capitalisation, rendement du dividende) est calculé par `with_price`.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import CACHE_DIR
from core import sec

log = logging.getLogger(__name__)
YAHOO = "Yahoo Finance"
UNAVAILABLE = "Aucune source ne donne ces chiffres pour le moment. Les cours et tous les calculs ne sont pas concernés."
FRESH_FOR = timedelta(hours=24)
VERSION = 2                                # à augmenter quand le contenu d'un profil change

FIELDS = ("longName", "sector", "industry", "country", "currency", "longBusinessSummary", "marketCap", "trailingPE",
          "forwardPE", "dividendYield", "profitMargins", "revenueGrowth", "returnOnEquity", "mostRecentQuarter",
          "fullTimeEmployees", "revenue", "netIncome", "eps", "dividend", "shares", "annual", "facts", "filing")
SECTORS_FR = {"Technology": "Technologie", "Communication Services": "Services de communication",
              "Consumer Cyclical": "Consommation cyclique", "Consumer Defensive": "Consommation de base",
              "Financial Services": "Services financiers", "Healthcare": "Santé", "Energy": "Énergie",
              "Industrials": "Industrie", "Utilities": "Services publics", "Real Estate": "Immobilier",
              "Basic Materials": "Matériaux de base"}
_lock = threading.Lock()


def _yahoo(ticker: str) -> dict:
    import yfinance as yf

    from core.yahoo import session
    info = dict(yf.Ticker(ticker, session=session()).info or {})
    if info.get("dividendYield") is not None:
        info["dividendYield"] /= 100       # publié en pour cent
    if isinstance(quarter := info.get("mostRecentQuarter"), (int, float)):
        info["mostRecentQuarter"] = datetime.fromtimestamp(quarter, timezone.utc).date().isoformat()
    return info


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get_profile(ticker: str, fetchers=None, cache_dir: Path = CACHE_DIR) -> dict:
    """{champ: valeur ou None, '_source': ..., '_date': ...}. `fetchers` : [(nom de la source, fonction)]."""
    path = Path(cache_dir) / "profiles.json"
    known = _read(path).get(ticker)
    if known and known.get("_version") == VERSION and datetime.now() - datetime.fromisoformat(known["_date"]) < FRESH_FOR:
        return known
    for source, fetch in fetchers or [(sec.SOURCE, sec.fetch), (YAHOO, _yahoo)]:
        try:
            info = fetch(ticker)
            profile = {k: info.get(k) for k in FIELDS}
            if all(v is None for v in profile.values()):
                raise ValueError("réponse vide")
        except Exception as exc:
            log.warning("Profil de %s, %s : %s", ticker, source, type(exc).__name__)
            continue
        profile |= {"_date": datetime.now().isoformat(timespec="minutes"), "_source": source, "_version": VERSION}
        with _lock:                        # plusieurs profils peuvent être lus en même temps
            cache = _read(path)
            cache[ticker] = profile
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError:
                pass
        return profile
    if known and known.get("_version") == VERSION:
        return known | {"_source": f"{known['_source']}, copie locale du {datetime.fromisoformat(known['_date']):%d/%m/%Y}"}
    return dict.fromkeys(FIELDS) | {"_date": None, "_source": UNAVAILABLE}


def with_price(profile: dict, price: float | None, currency: str | None = "USD") -> dict:
    """Complète le profil avec le dernier cours. Sans effet si le cours n'est pas dans la devise des comptes."""
    if not price or not price > 0 or not currency or currency != profile.get("currency"):
        return profile
    out, eps = dict(profile), profile.get("eps")
    if eps is not None:
        out["trailingPE"] = price / eps if eps > 0 else None      # sans objet quand la société perd de l'argent
    if profile.get("shares"):
        out["marketCap"] = price * profile["shares"]
    if profile.get("dividend") is not None:
        out["dividendYield"] = profile["dividend"] / price
    return out


def sector_fr(sector: str | None) -> str:
    return SECTORS_FR.get(sector, sector) if sector else "Non renseigné"


def sector_of(ticker: str) -> str:
    """Secteur en français, sans connexion pour les sociétés connues."""
    return sector_fr(sec.COMPANIES[ticker].sector if ticker in sec.COMPANIES else get_profile(ticker).get("sector"))
