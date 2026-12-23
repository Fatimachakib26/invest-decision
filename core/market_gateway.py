"""Passerelle de données de marché : plusieurs sources, une seule règle de priorité.

    Cours (actions, ETF)   Tiingo → Twelve Data → Yahoo Finance (dernier recours)
    Change                 Frankfurter (banques centrales, sans clé) → Yahoo Finance

Règles :
- cours de clôture ajustés des dividendes ET des divisions, sinon les rendements des obligations et des
  actions à dividende seraient sous-estimés (Twelve Data n'ajuste que les divisions par défaut : adjust=all) ;
- une série vient d'UNE source : jamais de raccord entre deux sources, dont les ajustements diffèrent ;
- les quotas gratuits sont respectés avant l'appel ; une source épuisée ou en panne passe la main ;
- clés lues par backend.settings, envoyées en en-tête HTTP (jamais dans l'adresse, donc jamais dans un journal).
"""
from __future__ import annotations

import logging
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pandas as pd
import requests

from backend import settings

log = logging.getLogger(__name__)
TIMEOUT = 15
US_SYMBOL = re.compile(r"^[A-Z]{1,5}(-[A-Z])?$")
FX_SYMBOL = re.compile(r"^([A-Z]{3})([A-Z]{3})=X$")

TIINGO, TWELVE, FRANKFURTER, YAHOO = "Tiingo", "Twelve Data", "Frankfurter", "Yahoo Finance"


class SourceDown(RuntimeError):
    """La source ne peut plus répondre pour ce chargement (clé refusée, quota, panne)."""


class Quota:
    """Nombre d'appels permis par fenêtre glissante, pour tout le processus."""

    def __init__(self, *rules: tuple[int, int], clock: Callable[[], float] = time.monotonic):
        self.rules, self.clock = rules, clock
        self.calls: deque[float] = deque()
        self.lock = threading.Lock()

    def take(self) -> bool:
        with self.lock:
            now = self.clock()
            longest = max(s for _, s in self.rules)
            while self.calls and self.calls[0] <= now - longest:
                self.calls.popleft()
            if any(sum(t > now - seconds for t in self.calls) >= n for n, seconds in self.rules):
                return False
            self.calls.append(now)
            return True


QUOTAS = {TIINGO: Quota((50, 3600), (1000, 86400)), TWELVE: Quota((8, 60), (800, 86400))}


def _get(url: str, params: dict, headers: dict | None = None):
    r = requests.get(url, params=params, headers={"Accept": "application/json", **(headers or {})}, timeout=TIMEOUT)
    if r.status_code in (401, 403):
        raise SourceDown("clé absente ou refusée")
    if r.status_code == 429:
        raise SourceDown("quota atteint")
    if r.status_code == 404:
        return None
    if not r.ok:
        raise SourceDown(f"erreur HTTP {r.status_code}")
    return r.json()


def _series(rows, day: str, value: str) -> pd.Series:
    """Liste d'objets JSON → série datée, triée, sans doublon ni prix invalide."""
    if not rows:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([str(r[day])[:10] for r in rows])
    s = pd.Series(pd.to_numeric([r[value] for r in rows], errors="coerce"), index=idx, dtype=float).sort_index()
    return s[~s.index.duplicated(keep="last")].loc[lambda x: x > 0]


def tiingo(symbol: str, start: date, end: date) -> pd.Series:
    data = _get(f"https://api.tiingo.com/tiingo/daily/{symbol}/prices",
                {"startDate": start.isoformat(), "endDate": end.isoformat()},
                {"Authorization": f"Token {settings.get('TIINGO_API_KEY')}"})
    return _series(data, "date", "adjClose")


def twelve_data(symbol: str, start: date, end: date) -> pd.Series:
    data = _get("https://api.twelvedata.com/time_series",
                {"symbol": symbol, "interval": "1day", "start_date": start.isoformat(), "end_date": end.isoformat(),
                 "outputsize": 5000, "adjust": "all"},
                {"Authorization": f"apikey {settings.get('TWELVE_DATA_API_KEY')}"})
    if data and data.get("status") == "error":              # erreurs renvoyées avec un code HTTP 200
        if data.get("code") in (401, 403, 429):
            raise SourceDown("quota atteint" if data["code"] == 429 else "clé absente ou refusée")
        return pd.Series(dtype=float)
    return _series((data or {}).get("values"), "datetime", "close")


def frankfurter(symbol: str, start: date, end: date) -> pd.Series:
    """Cours officiel : Bank Al-Maghrib pour le dirham, BCE sinon ; à défaut, moyenne des banques centrales.

    Vérifié en décembre 2026 : EUR/MAD de Yahoo est environ 3 % sous le cours de Bank Al-Maghrib depuis 2015."""
    base, quote = FX_SYMBOL.match(symbol).groups()
    params = {"base": base, "quotes": quote, "from": start.isoformat(), "to": end.isoformat()}
    for extra in ({"providers": "BAM" if "MAD" in (base, quote) else "ECB"}, {}):
        try:
            data = _get("https://api.frankfurter.dev/v2/rates", params | extra)
        except SourceDown:
            if not extra:
                raise
            continue
        s = _series([r for r in data or [] if r.get("quote", quote) == quote], "date", "rate")
        s = s[s.index.day_of_week < 5].loc[pd.Timestamp(start):]      # pas de cotation le week-end
        if len(s):
            return s
    return pd.Series(dtype=float)


def _run(name: str, fetch, symbols: list[str], start: date, end: date) -> tuple[dict[str, pd.Series], str | None]:
    """Interroge une source, 4 symboles à la fois. Renvoie les séries obtenues et l'incident éventuel."""
    out, down = {}, None
    quota = QUOTAS.get(name)

    def one(sym: str):
        nonlocal down
        if down:
            return
        if quota and not quota.take():
            down = down or "quota gratuit atteint"
            return
        try:
            s = fetch(sym, start, end)
            if len(s):
                out[sym] = s
        except (SourceDown, requests.RequestException) as exc:
            down = str(exc) if isinstance(exc, SourceDown) else "connexion impossible"
        except (KeyError, TypeError, ValueError) as exc:     # format inattendu : on passe à la source suivante
            log.warning("%s : réponse illisible pour %s (%s)", name, sym, type(exc).__name__)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, symbols))
    return out, down


def configured() -> dict[str, bool]:
    """Sources utilisables avec la configuration actuelle."""
    return {TIINGO: bool(settings.get("TIINGO_API_KEY")), TWELVE: bool(settings.get("TWELVE_DATA_API_KEY")),
            FRANKFURTER: True, YAHOO: True}


def download(tickers: list[str], start: date, end: date, yahoo=None) -> pd.DataFrame:
    """Cours ajustés de chaque symbole, par la première source qui répond.

    `attrs["providers"]` : source de chaque symbole ; `attrs["notes"]` : incidents rencontrés."""
    if yahoo is None:
        from core.data_loader import yahoo_download as yahoo
    ready = configured()
    chain = [(TIINGO, tiingo, US_SYMBOL), (TWELVE, twelve_data, US_SYMBOL), (FRANKFURTER, frankfurter, FX_SYMBOL)]
    got, providers, notes = {}, {}, []
    for name, fetch, pattern in chain:
        todo = [t for t in tickers if t not in got and pattern.match(t)]
        if not todo or not ready[name]:
            continue
        found, down = _run(name, fetch, todo, start, end)
        got.update(found)
        providers.update({t: name for t in found})
        if down:
            notes.append(f"{name} : {down}.")
    rest = [t for t in tickers if t not in got]
    if rest:
        try:
            df = yahoo(rest, start, end)
            for t in rest:
                s = df[t].dropna() if t in df.columns else pd.Series(dtype=float)
                if len(s):
                    got[t], providers[t] = s, YAHOO
        except Exception as exc:
            notes.append(f"{YAHOO} : {type(exc).__name__}.")
    out = pd.concat([got[t].rename(t) for t in tickers if t in got], axis=1) if got else pd.DataFrame(dtype=float)
    out = out.reindex(columns=tickers)
    out.attrs.update(providers=providers, notes=notes)
    return out


def currency(ticker: str) -> str | None:
    fx = FX_SYMBOL.match(ticker)
    if fx:
        return fx.group(2)
    if US_SYMBOL.match(ticker):
        return "USD"
    from core.data_loader import yahoo_currency
    return yahoo_currency(ticker)
