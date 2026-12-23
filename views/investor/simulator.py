"""Simulateur : tous les paramètres modifiables, deux méthodes de projection, objectif et sensibilité."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import (
    disclaimer,
    load_market,
    money,
    page_header,
    pct,
    signed,
    takeaway,
)
from config import COLORS
from core.investor.accounts import Accounts
from core.investor.cases import CASES, COMMON, profile_of
from core.investor.markets import CLASSES, MARKETS
from core.investor.profile import PROFILES
from core.investor.simulator import (
    SimParams,
    assumed_return,
    class_portfolio_returns,
    run,
)

page_header("Simulateur", "Modifiez une hypothèse : les résultats se recalculent.", "Simulation")
inv = st.session_state.get("inv", {})
MKT = {"Maroc · MAD": ("MA", "MAD"), "International · USD": ("INT", "USD")}
default = next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "Maroc · MAD")
ss = st.session_state


def _load_case() -> None:
    """Remplit le formulaire avec un cas de présentation (mêmes montants, seul le profil change)."""
    key = ss.get("sim_case")
    if key not in CASES:
        return
    c = CASES[key]
    ss.update(sim_mkt="Maroc · MAD", sim_init=float(COMMON["initial"]), sim_month=float(COMMON["monthly"]),
              sim_years=COMMON["years"], sim_goal=float(COMMON["goal"]), sim_loss=int(c["loss"] * 100),
              sim_auto=True, sim_fx=0.0, sim_withdraw=0.0, sim_wfrom=0, sim_foreign=60)
    for cl in CLASSES:
        ss[f"sim_w_{cl}"] = int(round(c["weights"].get(cl, 0) * 100))


st.selectbox("Cas de présentation (facultatif)", ["—", *CASES], key="sim_case", on_change=_load_case,
             format_func=lambda k: "Mes propres paramètres" if k == "—" else CASES[k]["titre"],
             help="Trois cas comparables : 50 000 MAD + 1 000 MAD/mois pendant 10 ans, objectif 220 000 MAD. "
                  "Seules les réponses sur le risque changent.")
if ss.get("sim_case") in CASES:
    _c = CASES[ss["sim_case"]]
    st.info(f"**{_c['titre']}** : {_c['idee']} Profil obtenu : **{PROFILES[ss['sim_case']].nom}** "
            f"({profile_of(ss['sim_case']).detail}).", icon=":material/school:")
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
    ss.setdefault("sim_init", float(inv.get("initial") or 50_000 * k))
    ss.setdefault("sim_month", float(inv.get("monthly") or 1_000 * k))
    ss.setdefault("sim_years", int(inv.get("horizon") or 10))
    ss.setdefault("sim_goal", float(inv.get("goal") or 0.0))
    initial = c1.number_input(f"Investissement initial ({ccy})", 0.0, step=1000.0 * k, format="%.0f", key="sim_init")
    monthly = c2.number_input(f"Versement mensuel ({ccy})", 0.0, step=100.0 * k, format="%.0f", key="sim_month")
    years = c3.number_input("Horizon (années)", 1, 40, key="sim_years")
    goal = c4.number_input(f"Objectif ({ccy}, 0 = aucun)", 0.0, step=10_000.0 * k, format="%.0f", key="sim_goal")
    st.markdown("**Allocation par classe (%)**")
    cols = st.columns(len(present))
    defaults = {"actions": 50, "obligations": 40, "or": 5, "immobilier": 0, "monetaire": 5}
    for c in present:
        ss.setdefault(f"sim_w_{c}", defaults.get(c, 0))
    alloc = {c: col.number_input(CLASSES[c], 0, 100, step=5, key=f"sim_w_{c}") for c, col in zip(present, cols)}
    st.markdown("**Hypothèses**")
    h1, h2, h3, h4 = st.columns(4)
    auto_mu = h1.toggle("Rendement déduit des classes", value=True, key="sim_auto",
                        help="Rendement de long terme prudent par classe (voir « Méthode et calculs »).")
    mu_in = h1.number_input("Rendement annuel hypothétique (%)", -10.0, 20.0, 5.0, step=0.5, disabled=auto_mu)
    infl = h2.number_input("Inflation (%)", 0.0, 20.0, round(m.inflation * 100, 2), step=0.1)
    ss.setdefault("sim_loss", 15)
    loss = h2.number_input("Perte acceptable (%)", 0, 100, step=5, key="sim_loss")
    fee_e = h3.number_input("Frais d'entrée (%)", 0.0, 10.0, round(m.frais_achat * 100, 2), step=0.1)
    fee_a = h3.number_input("Frais annuels (%)", 0.0, 5.0, round(m.frais_annuels * 100, 2), step=0.1)
    ss.setdefault("sim_foreign", 60 if code == "MA" else 0)
    ss.setdefault("sim_fx", 0.0)
    foreign = h4.number_input("Part en devise étrangère (%)", 0, 100, step=5, key="sim_foreign")
    fx = h4.number_input("Évolution annuelle de cette devise (%)", -10.0, 10.0, step=0.5, key="sim_fx",
                         help="+ : la devise étrangère s'apprécie contre la vôtre.")
    w1, w2 = st.columns(2)
    ss.setdefault("sim_withdraw", 0.0)
    ss.setdefault("sim_wfrom", 0)
    withdraw = w1.number_input(f"Retrait mensuel éventuel ({ccy})", 0.0, step=100.0 * k, format="%.0f", key="sim_withdraw")
    w_from = w2.number_input("Retraits à partir de l'année", 0, 40, key="sim_wfrom")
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
if submitted and ss.get("user"):
    Accounts().save_simulation(ss["user"], {"marche": code, "devise": ccy, "initial": initial, "mensuel": monthly,
                                            "annees": int(years), "allocation": cw},
                               {"defavorable": float(base["Défavorable (10 % des simulations font moins)"]),
                                "median": float(base["Médian"]), "verse": float(base["Total versé"])})
st.caption(f"Rendement retenu {pct(out['mu_net'])} par an"
           + (f" (dont change {pct(params.foreign_share * params.fx_drift, 2, True)})" if params.fx_drift else "")
           + f" · volatilité historique {pct(out['sigma'])} ({out['debut']:%Y}–{out['fin']:%Y}) · "
           f"{'hypothèse par classe' if auto_mu else 'hypothèse saisie'} : {pct(assumed_return(cw)) if auto_mu else pct(mu_in / 100)}")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total versé", money(base["Total versé"], ccy))
c2.metric("Frais estimés", money(base["Frais estimés (médian)"], ccy))
c3.metric("Valeur médiane", money(base["Médian"], ccy), signed(money(base["Gain ou perte médian"], ccy)))
c4.metric("En pouvoir d'achat d'aujourd'hui", money(base["Médian en pouvoir d'achat"], ccy))
st.markdown(f"#### Trois scénarios dans {int(years)} ans")
paid = base["Total versé"] - base["Retraits"]
sc = [("Pessimiste", "Défavorable (10 % des simulations font moins)", "1 simulation sur 10 fait moins bien",
       COLORS["down"]),
      ("Intermédiaire", "Médian", "la moitié des simulations font mieux, la moitié moins bien", COLORS["violet2"]),
      ("Optimiste", "Favorable (10 % font plus)", "1 simulation sur 10 fait mieux", COLORS["cyan"])]
cols = st.columns(3)
for col, (lab, key, expl, color) in zip(cols, sc):
    v = base[key]
    with col.container(border=True):
        st.markdown(f"**{lab}**")
        st.metric("Valeur finale", money(v, ccy), signed(money(v + base["Retraits"] - base["Total versé"], ccy)),
                  help="Écart avec le total versé (retraits inclus)")
        if goal > 0:
            st.caption(("✓ objectif atteint" if v >= goal else f"✕ objectif non atteint ({pct(v / goal, 0)})")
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
fig.update_layout(height=380, xaxis_title="Années", hovermode="x unified", legend=dict(orientation="h", x=0, xanchor="left", y=-0.2, yanchor="top"))
st.plotly_chart(fig, width="stretch")
takeaway(out["divergence"])
if out["perte"] and out["perte"]["depasse"]:
    st.warning(f"La pire baisse HISTORIQUE de cette allocation ({pct(out['perte']['historique'])}) dépasse votre "
               f"perte acceptable ({pct(out['perte']['acceptee'], 0)}). Ce n'est pas un plafond : l'avenir peut faire pire.",
               icon=":material/warning:")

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
if ss.get("user") and (past := Accounts().simulations(ss["user"])):
    with st.expander("Mes dernières simulations"):
        st.dataframe(pd.DataFrame([{
            "Date": s["date"].strftime("%d/%m/%Y"), "Départ": money(s["params"]["initial"], s["params"]["devise"]),
            "Par mois": money(s["params"]["mensuel"], s["params"]["devise"]), "Durée": f"{s['params']['annees']} ans",
            "Répartition": " · ".join(f"{CLASSES[k_]} {pct(v, 0)}" for k_, v in s["params"]["allocation"].items()),
            "Si ça se passe mal": money(s["resultat"]["defavorable"], s["params"]["devise"]),
            "Médian": money(s["resultat"]["median"], s["params"]["devise"])} for s in past]),
            hide_index=True, width="stretch")
with st.expander("Les 3 cas de présentation côte à côte (Maroc · MAD)", expanded=ss.get("sim_case") in CASES):
    m_ma = MARKETS["MA"]
    rows = {}
    for key, c in CASES.items():
        prm = SimParams(COMMON["initial"], COMMON["monthly"], COMMON["years"], COMMON["goal"], c["weights"], c["loss"],
                        None, m_ma.inflation, m_ma.frais_achat, m_ma.frais_annuels, .6, 0.0)
        o = _run(prm, "MA", "MAD", bool(ss.get("demo")))
        b0 = o["tableau"].iloc[0]
        rows[CASES[key]["titre"].split(" · ")[1].capitalize()] = {
            "Profil (réponses)": f"{PROFILES[key].nom} ({profile_of(key).detail})",
            "Répartition": " · ".join(f"{CLASSES[k_]} {v:.0%}" for k_, v in c["weights"].items()).replace("%", " %"),
            "Rendement supposé / an": pct(o["mu"]), "Volatilité historique": pct(o["sigma"]),
            "Pire baisse passée": pct(-o["drawdown_hist"]), "Perte acceptée": pct(c["loss"], 0),
            "Pessimiste (1 sur 10)": money(b0["Défavorable (10 % des simulations font moins)"], "MAD"),
            "Médian": money(b0["Médian"], "MAD"), "Optimiste (1 sur 10)": money(b0["Favorable (10 % font plus)"], "MAD"),
            "Frais estimés": money(b0["Frais estimés (médian)"], "MAD"),
            "Chance d'atteindre 220 000 MAD": pct(b0["Probabilité d'atteindre l'objectif"], 0),
            "Risque de finir sous le versé": pct(b0["Probabilité de finir sous le versé"], 0)}
    st.table(pd.DataFrame(rows))
    st.caption(f"Mêmes données pour les trois : {money(COMMON['initial'], 'MAD')} au départ + "
               f"{money(COMMON['monthly'], 'MAD')} par mois pendant {COMMON['years']} ans (total versé "
               f"{money(COMMON['initial'] + 12 * COMMON['years'] * COMMON['monthly'], 'MAD')}), mêmes frais et même "
               f"inflation ; méthode {tab.index[0].lower()}. Plus de risque : médiane plus haute, mais écart plus large "
               "entre pessimiste et optimiste et pire baisse plus forte.")
disclaimer()
