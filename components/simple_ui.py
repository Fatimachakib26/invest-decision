"""Éléments des écrans simples : grand chiffre, issues possibles, année par année, répartition, réponses.

Règle : un dessin se comprend sans légende ni connaissance. Les montants sont écrits dessus, en argent et non en pour cent."""
from __future__ import annotations

import html as h

import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import money, pct
from components.theme import html
from config import COLORS
from core.investor.formats import fr
from core.investor.glossary import define

# L'or est doré, les actions portent la couleur de la croissance
CLASS_COLOR = {"actions": "#63D9A4", "obligations": "#8CB8E8", "or": "#E3C17A", "immobilier": "#FF9277",
               "monetaire": "#8FA89B"}
OTHER = "#326752"


def title(text: str, lead: str = "", small: bool = True) -> None:
    """Titre de l'écran et une phrase. HTML accepté."""
    html(f'<h1 class="s-h1{" sm" if small else ""}">{fr(text)}</h1>' + (f'<p class="s-lead">{fr(lead)}</p>' if lead else ""))


def big_number(label: str, value: str, sub: str = "", side: list[tuple[str, str, str]] = ()) -> None:
    """Le chiffre de l'écran, et au plus deux chiffres secondaires : (libellé, valeur, ton). HTML accepté."""
    extra = "".join(f'<div class="m-side {tone}"><span>{lab}</span><b>{val}</b></div>' for lab, val, tone in side)
    html(f'<div class="m-big"><div class="m-big-l">{label}</div><div class="m-big-v">{value}</div>'
         f'<div class="m-big-s">{sub}</div></div>' + (f'<div class="m-sides">{extra}</div>' if extra else ""))


def panel_title(text: str, sub: str = "") -> None:
    html(f'<h2 class="m-panel">{text}</h2>' + (f'<p class="m-panel-s">{sub}</p>' if sub else ""))


def word(term: str, shown: str = "") -> str:
    """Mot souligné : le toucher (ou passer dessus) affiche sa définition. À insérer dans du HTML."""
    return (f'<span class="mot" tabindex="0" role="button" aria-label="{h.escape(shown or term)} : {h.escape(define(term))}">'
            f'{h.escape(shown or term)}<span class="mot-d">{h.escape(define(term))}</span></span>')


def text(markup: str) -> None:
    """Paragraphe des écrans simples ; accepte `word()`."""
    html(f'<p class="s-text">{fr(markup)}</p>')


def allocation(rows: list[dict], ccy: str) -> None:
    """rows : nom, classe, part, montant, aide (facultatif). Une barre pour l'ensemble, puis une ligne par placement."""
    rows = [r | {"c": CLASS_COLOR.get(r["classe"], OTHER)} for r in rows]
    bar = "".join(f'<i style="flex:{max(r["part"], .012):.4f};background:{r["c"]}"></i>' for r in rows)
    lines = "".join(f'<div class="s-al"><span style="background:{r["c"]}"></span><div class="s-al-n">{h.escape(r["nom"])}'
                    + (f'<small>{h.escape(r["aide"])}</small>' if r.get("aide") else "")
                    + f'</div><div class="s-al-m">{money(r["montant"], ccy)}</div><div class="s-al-p">{pct(r["part"], 0)}</div></div>'
                    for r in rows)
    html(f'<div class="s-alloc"><div class="s-stack">{bar}</div>{lines}</div>')


def outcomes(paid: float, bad: float, normal: float, good: float, ccy: str) -> str:
    """Le capital investi et trois issues possibles, en barres étiquetées avec leur rendement (HTML)."""
    rows = [("Capital investi", paid, "paid"), ("Si ça se passe mal", bad, "bad"),
            ("Si ça se passe normalement", normal, "mid"), ("Si ça se passe bien", good, "good")]
    top = max(v for _, v, _ in rows) or 1

    def roi(v: float, kind: str) -> str:
        return "" if kind == "paid" or not paid else f"<small>{pct(v / paid - 1, 0, True)}</small>"
    bars = "".join(f'<div class="o-row {kind}"><div class="o-l"><span>{lab}</span><b>{roi(v, kind)}{money(v, ccy)}</b></div>'
                   f'<div class="o-bar"><i style="width:{max(v, 0) / top * 100:.1f}%"></i></div></div>' for lab, v, kind in rows)
    dots = '<i class="bad"></i>' + '<i class="mid"></i>' * 8 + '<i class="good"></i>'
    return (f'<div class="o-box">{bars}<div class="o-dots" aria-hidden="true">{dots}</div>'
            f'<p class="o-say">Sur 10 avenirs calculés, 1 finit sous <b>{money(bad, ccy)}</b>, 8 finissent entre les deux, '
            f'1 dépasse <b>{money(good, ccy)}</b>.</p></div>')


def figures(items: list[tuple[str, str, str]]) -> None:
    """Chiffres clés de l'investissement : (mot du lexique, valeur, précision). Toucher le mot l'explique."""
    html('<div class="k-row">' + "".join(
        f'<div><span>{word(term)}</span><b>{h.escape(value)}</b>{f"<small>{h.escape(sub)}</small>" if sub else ""}</div>'
        for term, value, sub in items) + "</div>")


LEVELS = ("Prudent", "Modéré", "Équilibré", "Dynamique")


def profile_scale(name: str, why: str = "", label: str = "Votre profil") -> None:
    """Le profil parmi les quatre possibles, du plus prudent au plus risqué."""
    steps = "".join(f'<li class="{"on" if x == name else ""}"{" aria-current=true" if x == name else ""}>{x}</li>' for x in LEVELS)
    html(f'<div class="p-scale"><p class="m-kick">{h.escape(label)}\u00a0: {h.escape(name)}</p><ol>{steps}</ol>'
         f'{f"<p class=p-why>{h.escape(why)}</p>" if why else ""}</div>')


def yearly(pj, years: int, ccy: str) -> str:
    """Une colonne par année : l'argent versé, et ce qu'il a rapporté au-dessus (cas normal). HTML."""
    m = pj.mensuel.iloc[:12 * years]
    ends = [m.iloc[min(12 * y, len(m)) - 1] for y in range(1, years + 1)]
    top = max(max(e["P50"], e["Versé"]) for e in ends)
    step = 1 if years <= 12 else 5
    cols = []
    for y, e in enumerate(ends, 1):
        base, gain = min(e["Versé"], e["P50"]), max(e["P50"] - e["Versé"], 0)
        label = f'{y}' if y % step == 0 or y == 1 else ""
        cols.append(f'<div class="g-col" tabindex="0" title="Année {y} : {money(e["Versé"], ccy)} versés, {money(e["P50"], ccy)} en tout">'
                    f'<div class="g-in"><i class="gain" style="height:{gain / top * 100:.2f}%"></i>'
                    f'<i class="paid" style="height:{base / top * 100:.2f}%"></i></div><span>{label}</span></div>')
    last = ends[-1]
    return (f'<div class="g-chart" role="img" aria-label="Votre argent année par année">{"".join(cols)}</div>'
            f'<div class="g-key"><span><i class="paid"></i>Capital investi : <b>{money(last["Versé"], ccy)}</b></span>'
            f'<span><i class="gain"></i>Gain : <b>{money(max(last["P50"] - last["Versé"], 0), ccy)}</b></span></div>')


def stake(ccy: str) -> float:
    """Somme ronde utilisée dans les exemples."""
    return 10_000.0 if ccy == "MAD" else 1_000.0


def ago(series) -> str:
    """« il y a 5 ans », « il y a 3 mois » : âge du premier point d'une série datée."""
    days = (series.index[-1] - series.index[0]).days
    if days >= 330:
        n = round(days / 365.25)
        return f"il y a {n} an{'s' if n > 1 else ''}"
    n = max(1, round(days / 30.4))
    return f"il y a {n} mois"


def ranking(values: dict[str, float], show) -> str:
    """Hausses en vert, baisses en rouge : une barre et un chiffre par ligne (HTML). `show` met la valeur en forme."""
    top = max((abs(x) for x in values.values()), default=0) or 1

    def row(name: str, x: float) -> str:
        kind = "up" if x >= 0 else "down"
        return (f'<div class="r-row"><span>{h.escape(name)}</span><div class="r-bar"><i class="{kind}" style="width:{abs(x) / top * 100:.0f}%"></i></div>'
                f'<b class="{kind}">{"+" if x > 0 else ""}{show(x)}</b></div>')
    return "".join(row(name, x) for name, x in values.items())


def money_line(lines: dict, ccy: str, key: str, colors: list[str] | None = None, height: int = 260,
               amount: float | None = None) -> None:
    """Ce que serait devenue la même somme : une courbe par placement, départ et arrivée écrits sur le dessin.
    lines : {nom: série de prix}. `amount` : la somme de départ, sinon une somme ronde."""
    amount, colors = amount or stake(ccy), colors or ["#E3C17A"]
    fig = go.Figure()
    for (name, s), color in zip(lines.items(), colors):
        v = s / s.iloc[0] * amount
        fig.add_scatter(x=v.index, y=v, mode="lines", line=dict(color=color, width=3), name=name,
                        hovertemplate="%{x|%d/%m/%Y} : <b>%{y:,.0f} " + ccy + f"</b><extra>{h.escape(name) if len(lines) > 1 else ''}</extra>")
        fig.add_scatter(x=v.index[-1:], y=v.iloc[-1:], mode="markers", marker=dict(color=color, size=11), hoverinfo="skip")
        if len(lines) == 1:
            fig.add_annotation(x=v.index[-1], y=v.iloc[-1], text=f"<b>{money(v.iloc[-1], ccy)}</b>", showarrow=False,
                               xanchor="right", yanchor="bottom", yshift=10, font=dict(size=17, color=color))
    first = next(iter(lines.values())).index[0]
    fig.add_hline(y=amount, line=dict(color=COLORS["muted"], dash="dot", width=1.3))
    fig.add_annotation(x=first, y=amount, text=f"Départ : {money(amount, ccy)}", showarrow=False, xanchor="left", yanchor="top",
                       yshift=-4, font=dict(size=13, color=COLORS["muted"]))
    fig.update_layout(height=height, margin=dict(l=0, r=8, t=26, b=0), showlegend=False,
                      hovermode="x unified" if len(lines) > 1 else "closest",
                      xaxis=dict(showgrid=False, nticks=6, tickformat="%Y" if (next(iter(lines.values())).index[-1] - first).days > 900 else "%m/%Y"),
                      yaxis=dict(visible=False))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=key)


def choices(options: list[tuple[str, str]], key: str, current: int | None = None) -> int | None:
    """Réponses (titre, précision) en grands boutons : un clic répond et passe à la suite. Renvoie l'indice cliqué."""
    picked = None
    with st.container(key=f"choices_{key}"):
        for i, (big, small) in enumerate(options):
            if st.button(f"**{big}** {small}", key=f"s_{key}_{i}", width="stretch",
                         type="primary" if i == current else "secondary"):
                picked = i
    return picked


def loading(text: str) -> None:
    """Attente pleine page : l'écran précédent est masqué (voir .m-load dans style.css)."""
    html(f'<div class="m-load" role="status"><div class="m-load-s"></div><p>{text}</p></div>')


def expert_intro(question: str, answer: str, terms: tuple[str, ...] = ()) -> None:
    """En tête des pages d'expert : ce que la page apporte à l'investissement, et ses mots clés expliqués au toucher."""
    chips = f'<div class="x-words">Mots de cette page : {"".join(word(t) for t in terms)}</div>' if terms else ""
    html(f'<div class="x-intro"><b>{h.escape(question)}</b><p>{h.escape(answer)}</p>{chips}</div>')


def reading(sentence: str) -> None:
    """Une phrase sous un graphique : comment le lire."""
    html(f'<p class="x-read"><b>Comment lire :</b> {h.escape(sentence)}</p>')
