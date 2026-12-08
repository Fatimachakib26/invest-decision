"""
Mode démo : cours FICTIFS, générés au hasard avec une graine fixe, pour essayer
l'application sans Internet et sans compte. Les résultats n'ont aucune valeur réelle.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from core.investor.data import money_market, to_currency
from core.investor.markets import MARKETS

# Rendement et volatilité annuels fictifs, par code (valeurs plausibles, pas des données réelles)
PARAMS = {"SHY": (.015, .02), "IEF": (.025, .06), "TLT": (.03, .13), "GLD": (.05, .15), "VNQ": (.06, .20),
          "SPY": (.09, .17), "VEA": (.06, .16)}
STOCK = (.10, .28)
FX_START = {"USD": 10.0, "EUR": 10.8}
DEMO_PE = {"AAPL": 30.0, "MSFT": 33.0, "NVDA": 45.0, "AMZN": 40.0, "GOOGL": 22.0, "META": 25.0, "JPM": 12.0,
           "JNJ": 16.0, "KO": 24.0, "XOM": 13.0}


def demo_prices(market_code: str, currency: str, start: date = date(2015, 1, 1), end: date | None = None,
                seed: int = 2024) -> dict:
    """Même structure que components.investor_ui.market_prices, avec des cours fictifs."""
    m = MARKETS[market_code]
    idx = pd.bdate_range(start, end or date.today())
    rng = np.random.default_rng(seed)
    n = len(idx)
    mkt = rng.normal(0, 1, n)
    natifs = {}
    for a in m.assets:
        if a.synthetique:
            continue
        mu, vol = PARAMS.get(a.ticker, STOCK)
        beta = .85 if a.classe == "actions" else .2 if a.classe in ("immobilier", "or") else -.1
        z = beta * mkt + np.sqrt(1 - beta**2) * rng.normal(0, 1, n)
        r = (mu - vol**2 / 2) / 252 + vol / np.sqrt(252) * z
        natifs[a.ticker] = 100 * np.exp(np.cumsum(r))
    natifs = pd.DataFrame(natifs, index=idx)
    rates = {}
    for ccy in sorted({a.devise for a in m.assets} - {currency}):
        base = FX_START.get(ccy, 10.0) if currency == "MAD" else (1 / FX_START.get(currency, 10.0)) * FX_START.get(ccy, 10.0)
        rates[ccy] = pd.Series(base * np.exp(np.cumsum(rng.normal(0, .06 / np.sqrt(252), n))), index=idx)
    conv = to_currency(natifs, {a.ticker: a.devise for a in m.assets}, rates, currency)
    for a in m.assets:
        if a.synthetique:
            conv.insert(0, a.ticker, money_market(conv.index, m.taux_sans_risque))
            natifs.insert(0, a.ticker, conv[a.ticker])
    return {"prix": conv, "natifs": natifs.loc[conv.index], "taux": rates, "devise": currency,
            "sources": {t: "demo" for t in m.tickers}, "exclus": [], "messages": ["Données fictives (mode démo)."]}
