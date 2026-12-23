"""Calcul des stratégies mis en cache, commun au parcours simple et au mode détaillé."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.investor.planner import Planner
from core.investor.profile import PROFILES
from core.investor.strategies import propose


@st.cache_data(ttl=3600, show_spinner=False, max_entries=64)
def _propose(r: pd.DataFrame, rf: float, profile: str, class_of: dict, caps: dict, costs: dict, foreign: dict,
             est: int = 4, test: int = 2, step: int = 6, pool: tuple = (), final: tuple = ()):
    return propose(r, rf, PROFILES[profile], class_of, caps, est_years=est, test_years=test, step_months=step,
                   costs=costs, foreign=foreign,
                   stock_rule=(list(pool), sum(t in pool for t in final), profile) if pool else None,
                   final_assets=list(final) or None)


def strategies(planner: Planner, prices: pd.DataFrame):
    """Stratégies testées pour le profil et les actions choisies. Lève ValueError si elles sont infaisables."""
    inv, m = planner.inv, planner.market
    r = prices.pct_change().dropna()
    stocks = [s for s in (inv.get("stocks") or []) if s in r.columns]
    final = [t for t in m.etfs() if t in r.columns] + stocks
    pool = [t for t in m.stocks() if t in r.columns] if stocks else []
    cols = [t for t in m.etfs() if t in r.columns] + pool
    windows = {"est": 4, "test": 2, "step": 6} | inv.get("wf", {})
    return _propose(r[cols], planner.fees()["rf"], inv["profile"], {a.ticker: a.classe for a in m.assets},
                    {a.ticker: a.plafond for a in m.assets}, planner.costs(),
                    {t: v for t, v in planner.foreign_map().items() if t in cols}, **windows, pool=tuple(pool),
                    final=tuple(final))
