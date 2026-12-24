"""Placements : ce que c'est, son rendement, son risque, et rien d'autre avant d'avoir cliqué."""
from __future__ import annotations

import html as h

import streamlit as st

from components.investor_ui import disclaimer, load_market, money, pct, sources_text
from components.simple_ui import ago, figures, money_line, stake, text, title, word
from components.theme import html
from core.investor.accounts import Accounts
from core.investor.insights import risk_level
from core.investor.market_view import trim_incomplete
from core.investor.markets import MARKETS
from core.investor.simple_plan import SIMPLE_NAMES, SIMPLE_TEXT

ss = st.session_state
inv = ss.get("inv", {})
user = ss.get("user")
code, ccy = inv.get("market", "MA"), inv.get("currency", "MAD")
m = MARKETS[code]
RISK = {"Faible": 1, "Moyen": 2, "Élevé": 3}
BOUNCE = {1: "Risque faible", 2: "Risque moyen", 3: "Risque élevé"}


def watch() -> list[str]:
    return Accounts().watchlist(user) if user else ss.setdefault("guest_watch", [])


def toggle(t: str) -> None:
    items = set(watch()) ^ {t}
    if user:
        Accounts().set_watchlist(user, sorted(items))
    else:
        ss["guest_watch"] = sorted(items)


def facts(s) -> dict:
    r = s.pct_change().dropna()
    years = (s.index[-1] - s.index[0]).days / 365.25
    return {"vol": float(r.iloc[-756:].std() * 252 ** .5), "pire": float((s / s.cummax() - 1).min()),
            "par_an": float((s.iloc[-1] / s.iloc[0]) ** (1 / years) - 1)}


def detail(t: str) -> None:
    a, s = m.asset(t), prices[t]
    f, amount, view = facts(s), stake(ccy), s.iloc[-1260:]
    text(h.escape(SIMPLE_TEXT.get(t, a.description)))
    now = float(view.iloc[-1] / view.iloc[0]) * amount
    html(f'<p class="s-text"><b>{money(amount, ccy)}</b> placés {ago(view)} vaudraient <b>{money(now, ccy)}</b> aujourd\'hui, avant les frais de votre banque.</p>')
    money_line({SIMPLE_NAMES.get(t, a.nom): view}, ccy, f"asset_{t}")
    years = max((view.index[-1] - view.index[0]).days / 365.25, .1)
    figures([("Rendement (ROI)", pct(now / amount - 1, 0, True), ago(view).replace("il y a", "en")),
             ("Rendement par an", pct((now / amount) ** (1 / years) - 1, 1, True), "en moyenne"),
             ("Pire baisse", pct(f["pire"], 0), f"depuis {s.index[0]:%Y}")])
    src = "calcul avec le taux de Bank Al-Maghrib" if a.synthetique else sources_text(d, ss.get("demo"))
    st.caption(("Fonds monétaire en dirhams" if a.synthetique else f"Nom exact : {a.nom}, code {t}")
               + f". Source : {src}. Ce qui s'est passé avant peut ne pas se reproduire.")
    on = t in watch()
    if st.button("Retirer de mes favoris" if on else "Ajouter à mes favoris", icon=":material/star:", key=f"star_{t}"):
        toggle(t)
        st.rerun()


def rows(tickers: list[str]) -> None:
    starred = watch()
    for t in sorted(tickers, key=lambda x: (x not in starred, facts(prices[x])["vol"])):
        f = facts(prices[t])
        a, level = m.asset(t), risk_level(f["vol"])
        n = RISK.get(level, 2)
        with st.container(border=True, key=f"asset_row_{t.replace('.', '_')}"):
            dots = "".join(f'<i class="{"on" if i < n else ""}"></i>' for i in range(3))
            star = " ★" if t in starred else ""
            html(f'<div class="s-asset"><b>{h.escape(SIMPLE_NAMES.get(t, a.nom))}{star}</b><p>{h.escape(SIMPLE_TEXT.get(t, a.description))}</p>'
                 f'<div class="s-pair"><div class="s-dots r{n}">{dots}<small>{BOUNCE[n]}</small></div>'
                 f'<div class="s-roi"><b>{pct(f["par_an"], 1, True)}</b> par an</div></div></div>')
            if st.button("Voir", key=f"see_{t}", width="stretch"):
                st.dialog(SIMPLE_NAMES.get(t, a.nom), width="medium")(detail)(t)


with st.container(key="wide_assets"):
    title("Les placements", "Du moins risqué au plus risqué, avec leur rendement moyen depuis 2015.")
    d = load_market(code, ccy)
    if d is not None:
        prices = trim_incomplete(d["prix"], d.get("natifs"))
        t1, t2 = st.tabs(["Paniers (ETF)", "Actions d'une entreprise"])
        with t1:
            text(f"Un {word('Panier de placements', 'panier (ETF)')} contient des dizaines d'actions ou d'{word('Obligation', 'obligations')} "
                 "en un seul achat. Si l'une va mal, les autres amortissent.")
            with st.container(key="grid_etfs"):
                rows([t for t in m.etfs() if t in prices.columns])
        with t2:
            text(f"Avec l'{word('Action', 'action')} d'une seule entreprise, tout votre rendement dépend d'elle : c'est plus risqué qu'un panier.")
            with st.container(key="grid_stocks"):
                rows([t for t in m.stocks() if t in prices.columns])
        if ccy == "MAD":
            st.caption("Rendements calculés en dirhams, avant frais. Le passé ne garantit pas l'avenir. Beaucoup de ces placements sont en "
                       "dollars : si le dollar baisse face au dirham, votre rendement baisse aussi.")
    disclaimer()
