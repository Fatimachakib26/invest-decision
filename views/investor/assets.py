"""Placements : ce que c'est, le risque, et rien d'autre avant d'avoir cliqué."""
from __future__ import annotations

import html as h

import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import disclaimer, load_market, pct, sources_text
from components.simple_ui import CLASS_COLOR
from components.theme import html
from core.investor.accounts import Accounts
from core.investor.insights import risk_level
from core.investor.market_view import trim_incomplete
from core.investor.markets import MARKETS
from core.investor.simple_plan import SIMPLE_NAMES

ss = st.session_state
inv = ss.get("inv", {})
user = ss.get("user")
code, ccy = inv.get("market", "MA"), inv.get("currency", "MAD")
m = MARKETS[code]
TEXTS = {"MONE.MA": "Placement au jour le jour rémunéré au taux directeur (hypothèse). À demander à une banque marocaine."}
RISK = {"Faible": 1, "Moyen": 2, "Élevé": 3}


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
    return {"vol": float(r.iloc[-756:].std() * 252 ** .5), "an": float(s.iloc[-1] / s.iloc[-min(252, len(s))] - 1),
            "pire": float((s / s.cummax() - 1).min())}


def detail(t: str) -> None:
    a, s = m.asset(t), prices[t]
    f = facts(s)
    html(f'<p class="s-lead">{h.escape(TEXTS.get(t, a.description))}</p>')
    c1, c2, c3 = st.columns(3)
    c1.metric("Depuis un an", pct(f["an"], 0, True))
    c2.metric("Pire baisse", pct(f["pire"], 0))
    c3.metric("Risque", risk_level(f["vol"]))
    view = s.iloc[-1260:]
    fig = go.Figure(go.Scatter(x=view.index, y=view, line=dict(color="#B57CFF", width=2),
                               hovertemplate="%{x|%d/%m/%Y} : %{y:,.2f} " + ccy + "<extra></extra>"))
    fig.update_layout(height=240, margin=dict(l=0, r=0, t=6, b=0), xaxis=dict(showgrid=False, tickformat="%m/%Y", nticks=6),
                      yaxis=dict(nticks=4))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"asset_{t}")
    src = "calcul à partir du taux directeur" if a.synthetique else sources_text(d, ss.get("demo"))
    st.caption(f"{a.nom} ({t}), 5 dernières années, en {ccy}. Source : {src}. "
               "Les performances passées ne préjugent pas de l'avenir.")


def rows(tickers: list[str]) -> None:
    starred = watch()
    for t in sorted(tickers, key=lambda x: (x not in starred, facts(prices[x])["vol"])):
        a, level = m.asset(t), risk_level(facts(prices[t])["vol"])
        n = RISK.get(level, 2)
        with st.container(border=True, key=f"asset_row_{t.replace('.', '_')}"):
            c1, c2 = st.columns([5, 2], vertical_alignment="center")
            dots = "".join(f'<i class="{"on" if i < n else ""}"></i>' for i in range(3))
            with c1:
                html(f'<div class="s-asset"><span style="background:{CLASS_COLOR.get(a.classe)}"></span><div>'
                     f'<b>{h.escape(SIMPLE_NAMES.get(t, a.nom))}</b><p>{h.escape(TEXTS.get(t, a.description))}</p>'
                     f'<div class="s-dots" title="Risque {level.lower()}">{dots}<small>Risque {level.lower()}</small></div>'
                     '</div></div>')
            row = c2.container(horizontal=True, key=f"asset_act_{t.replace('.', '_')}")
            if row.button("Voir", key=f"see_{t}"):
                st.dialog(SIMPLE_NAMES.get(t, a.nom), width="medium")(detail)(t)
            row.button("★" if t in starred else "☆", key=f"star_{t}", on_click=toggle, args=(t,), type="tertiary",
                      help="Retirer de mes favoris" if t in starred else "Ajouter à mes favoris")


with st.container(key="wide_assets"):
    html('<h1 class="s-h1 sm">Les placements</h1><p class="s-lead">Du plus calme au plus risqué. '
         'Un bon plan en mélange plusieurs.</p>')
    if ccy == "MAD":
        st.caption("Le risque affiché tient compte des variations du dollar face au dirham.")
    d = load_market(code, ccy)
    if d is not None:
        prices = trim_incomplete(d["prix"], d.get("natifs"))
        t1, t2 = st.tabs(["Paniers de placements", "Actions d'une seule entreprise"])
        with t1:
            with st.container(key="grid_etfs"):
                rows([t for t in m.etfs() if t in prices.columns])
        with t2:
            st.caption("Plus risqué : si l'entreprise va mal, tout votre argent baisse avec elle.")
            with st.container(key="grid_stocks"):
                rows([t for t in m.stocks() if t in prices.columns])
        st.page_link("views/investor/explorer.py", label="Recherche avancée et import de données", icon=":material/search:")
    disclaimer()
