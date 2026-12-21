"""Simulateur : tous les paramètres modifiables, deux méthodes de projection, objectif et sensibilité."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import disclaimer, load_market, money, page_header, pct, takeaway
from config import COLORS
from core.investor.markets import CLASSES, MARKETS
from core.investor.simulator import SimParams, assumed_return, class_portfolio_returns, run

page_header("Simulateur", "Modifiez une hypothèse : les résultats se recalculent.", "Analyse avancée")
inv = st.session_state.get("inv", {})
MKT = {"Maroc · MAD": ("MA", "MAD"), "International · USD": ("INT", "USD")}
default = next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "Maroc · MAD")
code, ccy = MKT[st.segmented_control("Marché", list(MKT), default=default, key="sim_mkt") or default]
m = MARKETS[code]
k = 1 if ccy == "MAD" else 0.1
d = load_market(code, ccy)
if d is None:
    st.stop()
class_of = {a.ticker: a.classe for a in m.assets}
present = [c for c in CLASSES if any(class_of.get(t) == c for t in d["prix"].columns)]

with st.form("sim"):
    st.markdown("**Montants et objectif**")
    c1, c2, c3, c4 = st.columns(4)
    initial = c1.number_input(f"Investissement initial ({ccy})", 0.0, value=float(inv.get("initial") or 50_000 * k),
                              step=1000.0 * k, format="%.0f")
    monthly = c2.number_input(f"Versement mensuel ({ccy})", 0.0, value=float(inv.get("monthly") or 1_000 * k),
                              step=100.0 * k, format="%.0f")
    years = c3.number_input("Horizon (années)", 1, 40, int(inv.get("horizon") or 10))
    goal = c4.number_input(f"Objectif ({ccy}, 0 = aucun)", 0.0, value=float(inv.get("goal") or 0.0), step=10_000.0 * k,
                           format="%.0f")
    st.markdown("**Allocation par classe (%)**")
    cols = st.columns(len(present))
    defaults = {"actions": 50, "obligations": 40, "or": 5, "immobilier": 0, "monetaire": 5}
    alloc = {c: col.number_input(CLASSES[c], 0, 100, defaults.get(c, 0), step=5, key=f"sim_w_{c}")
             for c, col in zip(present, cols)}
    st.markdown("**Hypothèses**")
    h1, h2, h3, h4 = st.columns(4)
    auto_mu = h1.toggle("Rendement déduit des classes", value=True,
                        help="Rendement de long terme prudent par classe (voir « Nos calculs »).")
    mu_in = h1.number_input("Rendement annuel hypothétique (%)", -10.0, 20.0, 5.0, step=0.5, disabled=auto_mu)
    infl = h2.number_input("Inflation (%)", 0.0, 20.0, round(m.inflation * 100, 2), step=0.1)
    loss = h2.number_input("Perte acceptable (%)", 0, 100, 15, step=5)
    fee_e = h3.number_input("Frais d'entrée (%)", 0.0, 10.0, round(m.frais_achat * 100, 2), step=0.1)
    fee_a = h3.number_input("Frais annuels (%)", 0.0, 5.0, round(m.frais_annuels * 100, 2), step=0.1)
    foreign = h4.number_input("Part en devise étrangère (%)", 0, 100, 60 if code == "MA" else 0, step=5)
    fx = h4.number_input("Évolution annuelle de cette devise (%)", -10.0, 10.0, 0.0, step=0.5,
                         help="+ : la devise étrangère s'apprécie contre la vôtre.")
    w1, w2 = st.columns(2)
    withdraw = w1.number_input(f"Retrait mensuel éventuel ({ccy})", 0.0, value=0.0, step=100.0 * k, format="%.0f")
    w_from = w2.number_input("Retraits à partir de l'année", 0, 40, 0)
    submitted = st.form_submit_button("Simuler", type="primary", width="stretch")

total = sum(alloc.values())
if total != 100:
    st.warning(f"L'allocation totalise {total} % : ajustez-la à 100 %.")
    st.stop()
cw = {c: v / 100 for c, v in alloc.items() if v > 0}


@st.cache_data(show_spinner=False, max_entries=32)
def _run(params: SimParams, code: str, ccy: str, demo: bool):
    data = load_market(code, ccy)
    hist = class_portfolio_returns(data["prix"], class_of, params.class_weights)
    return run(params, hist)


params = SimParams(initial, monthly, int(years), goal, cw, loss / 100, None if auto_mu else mu_in / 100, infl / 100,
                   fee_e / 100, fee_a / 100, foreign / 100, fx / 100, withdraw, int(w_from))
try:
    out = _run(params, code, ccy, bool(st.session_state.get("demo")))
except ValueError as exc:
    st.error(str(exc))
    st.stop()
tab = out["tableau"]
base = tab.iloc[0]
st.caption(f"Rendement retenu {pct(out['mu_net'])} par an"
           + (f" (dont change {pct(params.foreign_share * params.fx_drift, 2, True)})" if params.fx_drift else "")
           + f" · volatilité historique {pct(out['sigma'])} ({out['debut']:%Y}–{out['fin']:%Y}) · "
           f"{'hypothèse par classe' if auto_mu else 'hypothèse saisie'} : {pct(assumed_return(cw)) if auto_mu else pct(mu_in / 100)}")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total versé", money(base["Total versé"], ccy))
c2.metric("Frais estimés", money(base["Frais estimés (médian)"], ccy))
c3.metric("Valeur médiane", money(base["Médian"], ccy), money(base["Gain ou perte médian"], ccy))
c4.metric("En pouvoir d'achat d'aujourd'hui", money(base["Médian en pouvoir d'achat"], ccy))
st.markdown(f"#### Trois scénarios dans {int(years)} ans")
paid = base["Total versé"] - base["Retraits"]
sc = [("🌧️ Pessimiste", "Défavorable (10 % des simulations font moins)", "1 simulation sur 10 fait moins bien",
       COLORS["red"] if "red" in COLORS else "#f87171"),
      ("⛅ Intermédiaire", "Médian", "la moitié des simulations font mieux, la moitié moins bien", COLORS["violet2"]),
      ("☀️ Optimiste", "Favorable (10 % font plus)", "1 simulation sur 10 fait mieux", COLORS["cyan"])]
cols = st.columns(3)
for col, (lab, key, expl, color) in zip(cols, sc):
    v = base[key]
    with col.container(border=True):
        st.markdown(f"**{lab}**")
        st.metric("Valeur finale", money(v, ccy), money(v + base["Retraits"] - base["Total versé"], ccy),
                  help="Écart avec le total versé (retraits inclus)")
        if goal > 0:
            st.caption(("✅ objectif atteint" if v >= goal else f"❌ objectif non atteint ({pct(v / goal, 0)})")
                       + f" · {expl}")
        else:
            st.caption(expl)
st.caption(f"Méthode : {tab.index[0]}. Scénarios issus du modèle (pas des promesses ni des pertes maximales).")
if goal > 0:
    st.metric("Probabilité d'atteindre l'objectif (selon le modèle)",
              " · ".join(f"{pct(v, 0)} ({meth.split()[0].lower()})" for meth, v in
                         tab["Probabilité d'atteindre l'objectif"].items()))

fig = go.Figure()
for pj, color in [(out["normal"], COLORS["violet2"]), (out["boot"], COLORS["cyan"])]:
    if pj is None:
        continue
    mm = pj.mensuel.iloc[: 12 * int(years)]
    x = mm.index / 12
    fig.add_trace(go.Scatter(x=x, y=mm["P90"], line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=mm["P10"], fill="tonexty", line=dict(width=0), opacity=.25,
                             fillcolor=f"rgba({int(color[1:3], 16)},{int(color[3:5], 16)},{int(color[5:7], 16)},.15)",
                             name=f"{pj.methode} : 10 %–90 %", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=mm["P50"], line=dict(color=color, width=2), name=f"{pj.methode} : médian"))
mm = out["normal"].mensuel.iloc[: 12 * int(years)]
fig.add_trace(go.Scatter(x=mm.index / 12, y=mm["Versé"], line=dict(color=COLORS["muted"], dash="dot"), name="Versé"))
if goal > 0:
    fig.add_hline(y=goal, line=dict(color=COLORS["amber"], dash="dash"), annotation_text="Objectif")
fig.update_layout(height=380, xaxis_title="Années", hovermode="x unified", legend=dict(orientation="h", y=-0.2))
st.plotly_chart(fig, width="stretch")
takeaway(out["divergence"])
if out["perte"] and out["perte"]["depasse"]:
    st.warning(f"La pire baisse HISTORIQUE de cette allocation ({pct(out['perte']['historique'])}) dépasse votre "
               f"perte acceptable ({pct(out['perte']['acceptee'], 0)}). Ce n'est pas un plafond : l'avenir peut faire pire.",
               icon="⚠️")

with st.expander("Comparer les deux méthodes"):
    show = tab.copy()
    for col in show.columns:
        show[col] = show[col].map(lambda v, c=col: pct(v, 0) if "Probabilité" in c else money(v, ccy))
    st.dataframe(show.T, width="stretch")
    st.caption("Les quantiles et probabilités sont conditionnels aux hypothèses du modèle : ce ne sont ni des pertes "
               "maximales ni des probabilités réelles.")
with st.expander("Sensibilité aux hypothèses"):
    s = out["sensibilite"].copy()
    st.dataframe(s.assign(**{c: s[c].map(lambda v, c=c: pct(v, 0) if "Probabilité" in c else money(v, ccy))
                             for c in s.columns}), width="stretch")
disclaimer()
