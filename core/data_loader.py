"""
Chargement des cours : copie récente → sources en ligne (core/market_gateway) → dernière copie valide.

Principes :
- Prix de clôture AJUSTÉS (auto_adjust=True) : dividendes et splits sont
  intégrés, ce qui rend les rendements comparables entre actifs et avec
  le benchmark SPY. (La colonne « Adj Close » des scripts du cours
  n'existe plus dans yfinance ≥ 0.2.51.)
- Une copie de moins de 12 h n'est pas retéléchargée (clôtures quotidiennes, quotas des sources).
- Aucun téléchargement ne fait planter l'application : un ticker en échec
  est retenté une fois, puis remplacé par la dernière version valide
  conservée sur disque (cache Parquet), avec sa date de récupération.
- Rien n'est inventé : sans données réelles ni cache, le ticker est
  déclaré en échec.

Ce module n'importe pas Streamlit : il est testable avec pytest.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from config import CACHE_DIR
from core import yahoo
from core.market_gateway import currency, download

log = logging.getLogger(__name__)

Downloader = Callable[[list[str], date, date], pd.DataFrame]
CurrencyFn = Callable[[str], "str | None"]

LIVE, CACHE, MISSING = "live", "cache", "missing"


@dataclass
class MarketData:
    """Résultat d'un chargement : prix bruts + traçabilité de leur origine."""

    prices: pd.DataFrame                                   # index = dates, colonnes = tickers
    source: dict[str, str] = field(default_factory=dict)   # ticker -> live | cache | missing
    fetched_at: dict[str, datetime] = field(default_factory=dict)
    currencies: dict[str, str | None] = field(default_factory=dict)
    providers: dict[str, str] = field(default_factory=dict)         # ticker -> Tiingo, Yahoo Finance…
    messages: list[str] = field(default_factory=list)

    @property
    def failed(self) -> list[str]:
        return [t for t, s in self.source.items() if s == MISSING]

    @property
    def from_cache(self) -> list[str]:
        return [t for t, s in self.source.items() if s == CACHE]

    @property
    def status(self) -> str:
        """État global affiché dans la barre supérieure."""
        if not self.source or all(s == MISSING for s in self.source.values()):
            return "error"
        if any(s != LIVE for s in self.source.values()):
            return "cache"
        return "live"

    @property
    def as_of(self) -> datetime | None:
        """Date de récupération la plus ancienne parmi les données utilisées."""
        stamps = [self.fetched_at[t] for t, s in self.source.items() if s != MISSING and t in self.fetched_at]
        return min(stamps) if stamps else None


# --------------------------------------------------------------------------- #
# Téléchargement Yahoo Finance
# --------------------------------------------------------------------------- #
def extract_close(raw: pd.DataFrame | None, tickers: list[str]) -> pd.DataFrame:
    """Extrait les prix de clôture d'un résultat yf.download, quel que soit
    son format (colonnes simples ou MultiIndex (champ, ticker))."""
    if raw is None or raw.empty:
        return pd.DataFrame(columns=tickers, dtype=float)
    if isinstance(raw.columns, pd.MultiIndex):
        fields = raw.columns.get_level_values(0)
        if "Close" in fields:
            close = raw["Close"]
        else:  # group_by="ticker" : (ticker, champ)
            close = raw.xs("Close", axis=1, level=1)
    else:
        close = raw[["Close"]].rename(columns={"Close": tickers[0]})
    close = close.reindex(columns=tickers).astype(float)
    close.columns.name = None
    return close


def yahoo_download(tickers: list[str], start: date, end: date) -> pd.DataFrame:
    """Accès direct (core/yahoo), puis yfinance pour les seuls tickers sans réponse. `end` est inclusif."""
    found = yahoo.histories(tickers, start, end)
    rest = [t for t in tickers if t not in found]
    if rest:
        backup = yfinance_download(rest, start, end)
        found |= {t: backup[t].dropna() for t in rest if t in backup.columns}
    out = pd.concat([found[t].rename(t) for t in tickers if t in found], axis=1) if found else pd.DataFrame(dtype=float)
    return out.sort_index().reindex(columns=tickers)


def yfinance_download(tickers: list[str], start: date, end: date) -> pd.DataFrame:
    """Téléchargement groupé par yfinance (qui exclut `end`)."""
    import yfinance as yf  # import local : les tests n'en ont pas besoin

    raw = yf.download(
        tickers=tickers,
        session=yahoo.session(),
        start=start,
        end=end + timedelta(days=1),
        auto_adjust=True,
        actions=False,
        progress=False,
        threads=True,
        group_by="column",
        multi_level_index=True,
        timeout=10,
    )
    return extract_close(raw, tickers)


def yahoo_currency(ticker: str) -> str | None:
    """Devise de cotation (USD, EUR, MAD…). None si indisponible."""
    try:
        return yahoo.quote_currency(ticker)
    except Exception as exc:  # réseau, ticker inconnu, champ absent
        log.warning("Devise indisponible pour %s : %s", ticker, exc)
        return None


# --------------------------------------------------------------------------- #
# Cache disque : un fichier Parquet par ticker + métadonnées JSON
# --------------------------------------------------------------------------- #
_META_LOCK = threading.Lock()


class PriceCache:
    """Copie locale des séries, doublée dans la base quand elle est permanente (PostgreSQL) :
    après un redémarrage du site, les derniers cours sont retrouvés sans tout retélécharger."""

    def __init__(self, directory: Path = CACHE_DIR, mirror=None):
        self.dir = Path(directory)
        self.mirror = mirror                                # backend.db.Database permanente, ou None
        self.dir.mkdir(parents=True, exist_ok=True)
        self.meta_path = self.dir / "meta.json"

    def _file(self, ticker: str) -> Path:
        return self.dir / (re.sub(r"[^A-Za-z0-9._-]", "_", ticker) + ".parquet")

    def _meta(self) -> dict:
        try:
            return json.loads(self.meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _write_meta(self, meta: dict) -> None:
        self.meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    def save(self, ticker: str, series: pd.Series, fetched_at: datetime, currency: str | None,
             provider: str = "Yahoo Finance", requested_from: date | None = None) -> None:
        """Fusionne avec l'historique conservé s'il vient de la même source, sinon le remplace
        (les ajustements de dividendes diffèrent d'une source à l'autre)."""
        series = series.dropna()
        if series.empty:
            return
        with _META_LOCK:
            meta = self._meta()
            entry = meta.get(ticker, {})
            same = entry.get("provider", "Yahoo Finance") == provider
            old = self.load_series(ticker) if same else None
            merged = series.combine_first(old) if old is not None else series  # le neuf prime
            merged.sort_index().rename("close").to_frame().to_parquet(self._file(ticker))
            asked = [d for d in (entry.get("requested_from") if same else None,
                                 requested_from.isoformat() if requested_from else None) if d]
            currency = currency or entry.get("currency")
            meta[ticker] = {"fetched_at": fetched_at.isoformat(timespec="seconds"), "currency": currency,
                            "provider": provider, "requested_from": min(asked) if asked else None}
            self._write_meta(meta)
        if self.mirror is not None:
            from backend import store
            store.save_price(self.mirror, ticker, provider, currency, fetched_at.replace(tzinfo=None),
                             self._file(ticker).read_bytes())

    def restore(self, ticker: str) -> None:
        """Récupère la copie de la base si le fichier local a disparu."""
        if self.mirror is None or self._file(ticker).exists():
            return
        from backend import store
        from backend.db import BackendUnavailable
        try:
            row = store.load_price(self.mirror, ticker)
        except BackendUnavailable:
            return
        if row:
            with _META_LOCK:
                self._file(ticker).write_bytes(row["payload"])
                meta = self._meta()
                meta[ticker] = {"fetched_at": row["fetched_at"].isoformat(timespec="seconds"), "currency": row["currency"],
                                "provider": row["provider"], "requested_from": None}
                self._write_meta(meta)

    def provider(self, ticker: str) -> str:
        return self._meta().get(ticker, {}).get("provider", "Yahoo Finance")

    def fresh(self, ticker: str, start: date, now: datetime, max_age: timedelta) -> bool:
        """Copie récente et couvrant la période demandée."""
        entry = self._meta().get(ticker, {})
        stamp, asked = entry.get("fetched_at"), entry.get("requested_from")
        return bool(stamp and asked and asked <= start.isoformat()
                    and timedelta(0) <= now - datetime.fromisoformat(stamp) < max_age and self._file(ticker).exists())

    def load_series(self, ticker: str) -> pd.Series | None:
        path = self._file(ticker)
        if not path.exists():
            return None
        try:
            s = pd.read_parquet(path)["close"]
        except Exception as exc:  # fichier corrompu : on l'ignore
            log.warning("Cache illisible pour %s : %s", ticker, exc)
            return None
        s.index = pd.to_datetime(s.index)
        return s.rename(ticker)

    def info(self, ticker: str) -> tuple[datetime | None, str | None]:
        entry = self._meta().get(ticker, {})
        stamp = entry.get("fetched_at")
        return (datetime.fromisoformat(stamp) if stamp else None, entry.get("currency"))


def _mirror():
    """Base permanente si elle est configurée (sinon la copie locale suffit)."""
    from backend.db import get_db
    db = get_db()
    return db if db.permanent else None


def _official_copy(cache: PriceCache, t: str, batch: pd.DataFrame, lo, hi) -> pd.Series | None:
    """Change : une copie officielle de moins de 7 jours vaut mieux que le cours Yahoo du jour (écart d'environ 3 %)."""
    if not t.endswith("=X") or batch.attrs.get("providers", {}).get(t) != "Yahoo Finance" \
            or cache.provider(t) == "Yahoo Finance":
        return None
    s = cache.load_series(t)
    s = s.loc[lo:hi] if s is not None else None
    return s if s is not None and len(s) and (hi - s.index[-1]).days <= 7 else None


# --------------------------------------------------------------------------- #
# Point d'entrée
# --------------------------------------------------------------------------- #
def load_prices(
    tickers: list[str],
    start: date,
    end: date,
    *,
    cache_dir: Path = CACHE_DIR,
    downloader: Downloader = download,
    currency_fn: CurrencyFn = currency,
    fresh_for: timedelta | None = None,
    retry_delay: float = 1.0,
    now: Callable[[], datetime] = datetime.now,
) -> MarketData:
    """Télécharge les prix ajustés de `tickers` sur [start, end].

    Ordre de priorité par ticker : copie de moins de `fresh_for` → téléchargement → nouvelle
    tentative individuelle → dernière copie valide → échec déclaré.
    """
    tickers = list(dict.fromkeys(t.strip().upper() for t in tickers if t and t.strip()))
    cache = PriceCache(cache_dir, _mirror() if Path(cache_dir) == CACHE_DIR else None)
    md = MarketData(prices=pd.DataFrame(dtype=float))
    series: dict[str, pd.Series] = {}
    lo, hi = pd.Timestamp(start), pd.Timestamp(end)

    # 0. Copies récentes : aucune requête
    todo = []
    for t in tickers:
        cache.restore(t)
        s = cache.load_series(t) if fresh_for and cache.fresh(t, start, now(), fresh_for) else None
        s = s.loc[lo:hi] if s is not None else None
        if s is None or s.empty:
            todo.append(t)
            continue
        series[t], md.source[t] = s, LIVE
        md.fetched_at[t], md.currencies[t] = cache.info(t)
        md.providers[t] = cache.provider(t)

    # 1. Téléchargement groupé
    batch = pd.DataFrame(columns=todo, dtype=float)
    if todo:
        try:
            batch = downloader(todo, start, end)
        except Exception as exc:
            md.messages.append(f"Téléchargement des cours impossible : {exc}")
    downloaded: list[str] = []
    md.messages += batch.attrs.get("notes", [])

    stamp = now()
    pending = []
    for t in todo:
        s = batch[t].dropna() if t in batch.columns else pd.Series(dtype=float)
        if s.empty:
            pending.append(t)
        elif _official_copy(cache, t, batch, lo, hi) is not None:
            series[t] = _official_copy(cache, t, batch, lo, hi)
            md.source[t] = CACHE
            md.fetched_at[t], md.currencies[t] = cache.info(t)
            md.providers[t] = cache.provider(t)
        else:
            series[t] = s
            md.source[t], md.fetched_at[t] = LIVE, stamp
            md.providers[t] = batch.attrs.get("providers", {}).get(t, "Yahoo Finance")
            downloaded.append(t)

    # 2. Nouvelle tentative pour les tickers en échec. Si TOUT le lot a échoué,
    #    c'est probablement une coupure réseau : une seule tentative groupée
    #    suffit (inutile d'attendre un délai d'expiration par ticker).
    if pending:
        groups = [pending[:]] if len(pending) == len(todo) else [[t] for t in pending]
        for group in groups:
            time.sleep(retry_delay)
            try:
                retry = downloader(group, start, end)
            except Exception:
                log.warning("Echec du téléchargement pour %s", group)
                continue
            for t in group:
                s = retry[t].dropna() if t in retry.columns else pd.Series(dtype=float)
                if not s.empty:
                    series[t] = s
                    md.source[t], md.fetched_at[t] = LIVE, now()
                    md.providers[t] = retry.attrs.get("providers", {}).get(t, "Yahoo Finance")
                    downloaded.append(t)
                    pending.remove(t)

    # 3. Repli sur le cache disque (dernières données valides connues)
    for t in pending:
        cached = cache.load_series(t)
        cached = cached.loc[lo:hi] if cached is not None else None
        fetched, quoted_in = cache.info(t)
        if cached is not None and not cached.empty:
            series[t] = cached
            md.source[t], md.fetched_at[t] = CACHE, fetched or now()
            md.currencies[t], md.providers[t] = quoted_in, cache.provider(t)
            md.messages.append(
                f"{t} : sources en ligne indisponibles, utilisation de la dernière copie"
                f" du {md.fetched_at[t]:%d/%m/%Y %H:%M}."
            )
        else:
            md.source[t] = MISSING
            md.messages.append(f"{t} : aucune donnée téléchargée et aucun cache disponible.")

    # 4. Devises + sauvegarde des séries fraîches dans le cache
    for t in downloaded:
        cached_currency = cache.info(t)[1]
        md.currencies[t] = cached_currency or currency_fn(t)
        try:
            cache.save(t, series[t], md.fetched_at[t], md.currencies[t], md.providers[t], start)
        except Exception as exc:  # disque plein, droits… : non bloquant
            log.warning("Écriture du cache impossible pour %s : %s", t, exc)

    if series:
        md.prices = pd.concat([series[t].rename(t) for t in tickers if t in series], axis=1)
        md.prices.index = pd.to_datetime(md.prices.index)
    return md
