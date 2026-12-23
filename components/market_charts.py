"""Graphiques de marché : courbe interactive (réticule, moyennes mobiles, baisse depuis le sommet),
mini-courbes des tuiles, carte des corrélations. Données : clôtures quotidiennes uniquement."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config import COLORS, SERIES_COLORS
from core.investor.market_view import drawdown, rebase, sma

CROSSHAIR = dict(showspikes=True, spikemode="across", spikesnap="cursor", spikethickness=1,
                 spikedash="dot", spikecolor=COLORS["muted"])


def _rgba(hex_color: str, a: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def price_chart(full: pd.DataFrame, start: pd.Timestamp, names: dict[str, str], ccy: str,
                mode: str = "Base 100", indicators: tuple[str, ...] = (), show_drawdown: bool = True,
                height: int = 520) -> go.Figure:
    """`full` : historique complet (les moyennes mobiles sont calculées avant de couper la période)."""
    tickers = list(full.columns)
    single = len(tickers) == 1
    view = full.loc[start:]
    shown = rebase(view) if (mode == "Base 100" and not single) else view
    rows = 2 if show_drawdown else 1
    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        row_heights=[0.74, 0.26] if rows == 2 else [1.0])
    unit = "" if (mode == "Base 100" and not single) else f" {ccy}"
    for i, t in enumerate(tickers):
        s = shown[t].dropna()
        if single:
            up = s.iloc[-1] >= s.iloc[0]
            col = COLORS["up"] if up else COLORS["down"]
            fig.add_trace(go.Scatter(x=s.index, y=s, name=names.get(t, t), mode="lines",
                                     line=dict(color=col, width=2), fill="tozeroy", fillcolor=_rgba(col, .10),
                                     hovertemplate=f"%{{y:,.2f}}{unit}<extra>{t}</extra>"), row=1, col=1)
            lo, hi = float(s.min()), float(s.max())
            pad = (hi - lo) * 0.08 or hi * 0.02
            fig.update_yaxes(range=[lo - pad, hi + pad], row=1, col=1)
            for ind, n, c in (("MM 50", 50, COLORS["amber"]), ("MM 200", 200, COLORS["cyan"])):
                if ind in indicators:
                    m = sma(full[t], n).loc[start:]
                    fig.add_trace(go.Scatter(x=m.index, y=m, name=f"Moyenne {n} j", mode="lines",
                                             line=dict(color=c, width=1.3),
                                             hovertemplate=f"%{{y:,.2f}}{unit}<extra>MM {n}</extra>"), row=1, col=1)
        else:
            c = SERIES_COLORS[i % len(SERIES_COLORS)]
            fig.add_trace(go.Scatter(x=s.index, y=s, name=names.get(t, t), mode="lines", line=dict(color=c, width=1.8),
                                     hovertemplate=f"%{{y:,.1f}}{unit}<extra>{t}</extra>"), row=1, col=1)
        if show_drawdown:
            dd = drawdown(view[t]) * 100
            c = COLORS["down"] if single else SERIES_COLORS[i % len(SERIES_COLORS)]
            fig.add_trace(go.Scatter(x=dd.index, y=dd, name=f"Baisse {t}", mode="lines", showlegend=False,
                                     line=dict(color=c, width=1), fill="tozeroy" if single else None,
                                     fillcolor=_rgba(COLORS["down"], .15),
                                     hovertemplate="%{y:.1f} %<extra>Baisse " + t + "</extra>"), row=2, col=1)
    if mode == "Base 100" and not single:
        fig.add_hline(y=100, line=dict(color=COLORS["muted"], width=1, dash="dot"), row=1, col=1)
    fig.update_layout(height=height, hovermode="x unified", margin=dict(l=8, r=8, t=8, b=8),
                      legend=dict(orientation="h", y=1.02, x=0, xanchor="left", yanchor="bottom"),
                      dragmode="zoom")
    fig.update_xaxes(**CROSSHAIR, rangebreaks=[dict(bounds=["sat", "mon"])])
    fig.update_yaxes(**CROSSHAIR, side="right", row=1, col=1,
                     title_text="Base 100" if (mode == "Base 100" and not single) else ccy)
    if show_drawdown:
        fig.update_yaxes(side="right", ticksuffix=" %", title_text="Baisse", row=2, col=1, rangemode="tozero")
    return fig


def sparkline(series: pd.Series, height: int = 46) -> go.Figure:
    s = series.dropna()
    col = COLORS["up"] if len(s) > 1 and s.iloc[-1] >= s.iloc[0] else COLORS["down"]
    fig = go.Figure(go.Scatter(x=s.index, y=s, mode="lines", line=dict(color=col, width=1.6), fill="tozeroy",
                               fillcolor=_rgba(col, .12), hoverinfo="skip"))
    lo, hi = float(s.min()), float(s.max())
    pad = (hi - lo) * 0.1 or 1
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
                      xaxis=dict(visible=False), yaxis=dict(visible=False, range=[lo - pad, hi + pad]))
    return fig


def correlation_heatmap(corr: pd.DataFrame, height: int = 420) -> go.Figure:
    fig = go.Figure(go.Heatmap(z=corr.values, x=list(corr.columns), y=list(corr.index), zmin=-1, zmax=1,
                               colorscale=[[0, COLORS["amber"]], [0.5, COLORS["bg1"]], [1, COLORS["violet2"]]],
                               text=corr.round(2).values, texttemplate="%{text}", textfont=dict(size=10),
                               hovertemplate="%{y} / %{x} : %{z:.2f}<extra></extra>",
                               colorbar=dict(thickness=10, outlinewidth=0)))
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=8, b=8))
    fig.update_yaxes(autorange="reversed")
    return fig


def bar_ranking(values: pd.Series, labels: dict[str, str] | None = None, height: int = 300) -> go.Figure:
    v = values.dropna().sort_values()
    lab = [(labels or {}).get(i, i) for i in v.index]
    fig = go.Figure(go.Bar(x=v.values * 100, y=lab, orientation="h",
                           marker_color=[COLORS["up"] if x >= 0 else COLORS["down"] for x in v.values],
                           text=[f"{x * 100:+.1f} %".replace(".", ",") for x in v.values], textposition="outside",
                           hovertemplate="%{y} : %{x:.1f} %<extra></extra>", cliponaxis=False))
    lo, hi = min(float(v.min()) * 100, 0.0), max(float(v.max()) * 100, 0.0)
    pad = (hi - lo) * 0.35 or 1.0
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=8, b=8), showlegend=False)
    fig.update_xaxes(ticksuffix=" %", zeroline=True, zerolinecolor=COLORS["muted"],
                     range=[lo - (pad if lo < 0 else 0), hi + pad])
    fig.update_yaxes(automargin=True)
    return fig
