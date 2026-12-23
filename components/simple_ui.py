"""Éléments des écrans simples : scénarios, répartition, liste de choix."""
from __future__ import annotations

import html as h

import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import money, pct
from components.theme import html
from config import COLORS

CLASS_COLOR = {"actions": "#B57CFF", "obligations": "#A9A3C2", "or": "#E879C9", "immobilier": "#ECD9FF",
               "monetaire": "#6F7284"}


def scenarios_bar(paid: float, low: float, mid: float, high: float, ccy: str) -> None:
    """Trois issues possibles face à la somme versée, sur une même échelle."""
    top = max(high, paid) * 1.02
    rows = [("Si ça se passe mal", "1 cas sur 10 fait pire", low, "bad" if low < paid else "ok"),
            ("Le plus probable", "au milieu des résultats simulés", mid, "main"),
            ("Si ça se passe bien", "1 cas sur 10 fait mieux", high, "good")]
    body = "".join(
        f'<div class="s-row"><div class="s-row-l"><b>{lab}</b><small>{sub}</small></div>'
        f'<div class="s-track"><i class="{cls}" style="width:{max(2, v / top * 100):.1f}%"></i>'
        f'<u style="left:{paid / top * 100:.1f}%"></u></div><div class="s-row-v">{money(v, ccy)}</div></div>'
        for lab, sub, v, cls in rows)
    html(f'<div class="s-scen">{body}<div class="s-legend"><u></u> Ce que vous aurez versé : <b>{money(paid, ccy)}</b>'
         '</div></div>')


def hero(kicker: str, title: str, lead: str, tiles: list[tuple[str, str, str]]) -> None:
    """En-tête : titre à gauche, chiffres clés à droite. title et lead : HTML ; tiles : libellé, valeur, précision (HTML)."""
    cards = "".join(f'<div class="m-kpi"><span>{lab}</span><b>{val}</b><small>{sub}</small></div>' for lab, val, sub in tiles)
    html(f'<div class="m-hero"><div><div class="m-kick">{kicker}</div><h1 class="s-h1">{title}</h1>'
         f'<p class="s-lead">{lead}</p></div><div class="m-kpis">{cards}</div></div>')


def panel_title(text: str, sub: str = "") -> None:
    html(f'<h2 class="m-panel">{text}</h2>' + (f'<p class="m-panel-s">{sub}</p>' if sub else ""))


def allocation(rows: list[dict], ccy: str) -> None:
    """rows : nom, classe, part, montant. Une ligne et une barre par placement."""
    lines = "".join(
        f'<div class="s-al"><span style="background:{CLASS_COLOR.get(r["classe"], "#383344")}"></span>'
        f'<div class="s-al-n">{h.escape(r["nom"])}</div><div class="s-al-p">{pct(r["part"], 0)}</div>'
        f'<div class="s-al-m">{money(r["montant"], ccy)}</div><div class="s-al-b"><i style="width:{r["part"] * 100:.2f}%;'
        f'background:{CLASS_COLOR.get(r["classe"], "#383344")}"></i></div></div>' for r in rows)
    html(f'<div class="s-alloc">{lines}</div>')


def growth_chart(pj, years: int, ccy: str, key: str, height: int = 300) -> None:
    """Évolution simulée : zone des résultats probables, milieu et somme versée."""
    m = pj.mensuel.iloc[:12 * years]
    x = m.index / 12
    fig = go.Figure([
        go.Scatter(x=x, y=m["P90"], line=dict(width=0), showlegend=False, hoverinfo="skip"),
        go.Scatter(x=x, y=m["P10"], fill="tonexty", line=dict(width=0), fillcolor="rgba(169,163,194,.20)",
                   name="8 cas sur 10", hoverinfo="skip"),
        go.Scatter(x=x, y=m["P50"], line=dict(color="#FFFFFF", width=2.5), name="Le plus probable",
                   hovertemplate="%{y:,.0f} " + ccy + "<extra>Probable</extra>"),
        go.Scatter(x=x, y=m["Versé"], line=dict(color=COLORS["muted"], dash="dot"), name="Versé",
                   hovertemplate="%{y:,.0f} " + ccy + "<extra>Versé</extra>")])
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=10, b=0), hovermode="x unified",
                      showlegend=False, xaxis=dict(title="Années", showgrid=False),
                      yaxis=dict(tickformat=",.0f", nticks=5))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=key)
    html('<div class="m-legend"><span><i></i>Le plus probable</span><span><i class="band"></i>8 cas sur 10</span>'
         '<span><i class="dash"></i>Somme versée</span></div>')


def choices(options: list[str], key: str, current: int | None = None) -> int | None:
    """Réponses sous forme de grands boutons : un clic répond et passe à la suite. Renvoie l'indice cliqué."""
    picked = None
    with st.container(key=f"choices_{key}"):
        for i, lab in enumerate(options):
            if st.button(lab, key=f"s_{key}_{i}", width="stretch", type="primary" if i == current else "secondary"):
                picked = i
    return picked
