"""Et si… ? Trois chiffres et un niveau de risque ; toutes les hypothèses restent modifiables dans les réglages."""
from __future__ import annotations

import pandas as pd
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
from components.plan_data import strategies
from components.simple_ui import big_number, figures, outcomes, text, word, yearly
from components.theme import html
from core.investor.accounts import Accounts
from core.investor.cases import CASES, COMMON, profile_of
from core.investor.markets import CLASSES, MARKETS
from core.investor.profile import PROFILES
from core.investor.projection import annual_rate
from core.investor.simple_plan import SHORT_PROFILE, level_plan
from core.investor.simulator import (
    SimParams,
    assumed_return,
    class_portfolio_returns,
    run,
)

BAD, GOOD = "Défavorable (10 % des simulations font moins)", "Favorable (10 % font plus)"
MKT = {"En dirhams": ("MA", "MAD"), "En dollars": ("INT", "USD")}
RISK = {name: key for key, name in SHORT_PROFILE.items()}
ss = st.session_state
inv = ss.get("inv", {})


def _weights(key: str) -> None:
    for cl in CLASSES:
        ss[f"sim_w_{cl}"] = int(round(CASES[key]["weights"].get(cl, 0) * 100))


def _set_risk() -> None:
    ss["sim_case"] = "—"


def _custom() -> None:
    """Une répartition saisie à la main ne correspond plus à un niveau de risque."""
    ss["sim_risk"], ss["sim_case"] = None, "—"


def _load_case() -> None:
    """Remplit les réglages avec un cas de présentation (mêmes montants, seul le profil change)."""
    key = ss.get("sim_case")
    if key not in CASES:
        return
    ss.update(sim_mkt="En dirhams", sim_init=float(COMMON["initial"]), sim_month=float(COMMON["monthly"]),
              sim_years=COMMON["years"], sim_goal=float(COMMON["goal"]), sim_loss=int(CASES[key]["loss"] * 100),
              sim_auto=True, sim_fx=0.0, sim_withdraw=0.0, sim_wfrom=0, sim_foreign=60, sim_risk=None)
    _weights(key)


ss.setdefault("sim_mkt", next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "En dirhams"))
code, ccy = MKT[ss["sim_mkt"] or "En dirhams"]
m = MARKETS[code]
k = 1 if ccy == "MAD" else 0.1
ss.setdefault("sim_risk", SHORT_PROFILE.get(inv.get("profile"), "Équilibré"))
for name, value in {"sim_init": float(inv.get("initial") or 10_000 * k), "sim_month": float(inv.get("monthly") or 500 * k),
                    "sim_years": int(inv.get("horizon") or 10), "sim_goal": float(inv.get("goal") or 0.0),
                    "sim_foreign": 60 if code == "MA" else 0, "sim_fx": 0.0, "sim_withdraw": 0.0, "sim_wfrom": 0}.items():
    ss.setdefault(name, value)

page_header("Et si… ?", "Changez votre capital, la durée ou le risque : le rendement se recalcule.")
with st.container(border=True):
    c1, c2, c3, c4 = st.columns([1, 1, .8, 1.5])
    initial = c1.number_input(f"Au départ ({ccy})", 0.0, step=1000.0 * k, format="%.0f", key="sim_init")
    monthly = c2.number_input(f"Chaque mois ({ccy})", 0.0, step=100.0 * k, format="%.0f", key="sim_month")
    years = c3.number_input("Années", 1, 40, key="sim_years")
    c4.segmented_control("Risque", list(RISK), key="sim_risk", on_change=_set_risk)
result = st.container(key="sim_result")
d = load_market(code, ccy)
if d is None:
    st.stop()
class_of = {a.ticker: a.classe for a in m.assets}


@st.cache_data(show_spinner="Calcul…", ttl=3600, max_entries=32)
def _level(level: str, mine: dict, code: str, ccy: str, day: str, demo: bool) -> dict:
    """Répartition, rendement et risque d'un niveau : le même calcul que « Mon plan »."""
    p = level_plan(level, mine, code, ccy, load_market(code, ccy), strategies, demo)
    s = p.res["s"]
    return {"poids": p.res["w"].to_dict(), "mu": float(s.rendement_attendu), "sigma": float(s.volatilite),
            "entree": float(p.res["entry"]), "hist": p.res["r"], "accepte": float(p.accepted)}


OWN = ("market", "currency", "residence", "initial", "monthly", "horizon", "answers", "profile", "profile_calc", "depart", "fees")
base_plan = None
if ss.get("sim_risk"):
    try:
        base_plan = _level(RISK[ss["sim_risk"]], {k_: inv[k_] for k_ in OWN if k_ in inv}, code, ccy, f"{d['prix'].index[-1]:%Y%m%d}",
                           bool(ss.get("demo")))
    except ValueError as exc:
        result.error(f"Ce niveau de risque ne peut pas être calculé pour le moment : {exc}")
        st.stop()
    by_class: dict[str, float] = {}
    for t, w in base_plan["poids"].items():
        by_class[class_of[t]] = by_class.get(class_of[t], 0.0) + w
    shown = {cl: int(round(100 * by_class.get(cl, 0.0))) for cl in CLASSES}
    shown[max(shown, key=shown.get)] += 100 - sum(shown.values())
    ss.update({f"sim_w_{cl}": v for cl, v in shown.items()})
    ss["sim_loss"] = int(round(base_plan["accepte"] * 100))

with st.expander("Tous les réglages", icon=":material/tune:"):
    st.selectbox("Partir d'un exemple", ["—", *CASES], key="sim_case", on_change=_load_case,
                 format_func=lambda k_: "Mes propres chiffres" if k_ == "—" else CASES[k_]["titre"],
                 help="Trois cas comparables : 50 000 MAD + 1 000 MAD/mois pendant 10 ans, objectif 220 000 MAD. "
                      "Seules les réponses sur le risque changent.")
    st.segmented_control("Montants", list(MKT), key="sim_mkt")
    present = [c for c in CLASSES if any(class_of.get(t) == c for t in d["prix"].columns)]
    st.markdown("**Répartition (%)**")
    for c in present:
        ss.setdefault(f"sim_w_{c}", 0)
    alloc = {c: col.number_input(CLASSES[c], 0, 100, step=5, key=f"sim_w_{c}", on_change=_custom)
             for c, col in zip(present, st.columns(len(present)))}
    st.markdown("**Hypothèses**")
    h1, h2, h3, h4 = st.columns(4)
    auto_mu = h1.toggle("Rendement automatique", value=True, key="sim_auto",
                        help="Avec un niveau de risque : le même calcul que « Mon plan ». Avec une répartition de votre choix : un "
                             "rendement de long terme prudent, selon le type de placement.")
    mu_in = h1.number_input("Rendement par an de votre choix (%)", -10.0, 20.0, 5.0, step=0.5, disabled=auto_mu)
    goal = h2.number_input(f"Objectif ({ccy}, 0 = aucun)", 0.0, step=10_000.0 * k, format="%.0f", key="sim_goal")
    loss = h2.number_input("Baisse acceptée (%)", 0, 100, step=5, key="sim_loss")
    entry = base_plan["entree"] if base_plan else m.frais_achat
    fee_e = h3.number_input("Frais d'entrée (%)", 0.0, 10.0, round(entry * 100, 2), step=0.1, help="Achat et change.")
    fee_a = h3.number_input("Frais annuels (%)", 0.0, 5.0, round(m.frais_annuels * 100, 2), step=0.1)
    foreign = h4.number_input("Part en devise étrangère (%)", 0, 100, step=5, key="sim_foreign")
    fx = h4.number_input("Évolution annuelle de cette devise (%)", -10.0, 10.0, step=0.5, key="sim_fx",
                         help="+ : la devise étrangère s'apprécie contre la vôtre.")
    w1, w2, w3 = st.columns(3)
    infl = w1.number_input("Inflation (%)", 0.0, 20.0, round(m.inflation * 100, 2), step=0.1)
    withdraw = w2.number_input(f"Retrait mensuel éventuel ({ccy})", 0.0, step=100.0 * k, format="%.0f", key="sim_withdraw")
    w_from = w3.number_input("Retraits à partir de l'année", 0, 40, key="sim_wfrom")

total = sum(alloc.values())
if total != 100:
    result.warning(f"La répartition totalise {total} % : ajustez-la à 100 % dans « Tous les réglages ».")
    st.stop()
cw = by_class if base_plan else {c: v / 100 for c, v in alloc.items() if v > 0}
fee_entry = entry if fee_e == round(entry * 100, 2) else fee_e / 100


@st.cache_data(show_spinner=False, max_entries=32)
def _run(params: SimParams, code: str, ccy: str, demo: bool, day: str, hist: pd.Series | None = None):
    if hist is None:
        hist = class_portfolio_returns(load_market(code, ccy)["prix"], class_of, params.class_weights)
    return run(params, hist)


auto = base_plan["mu"] if base_plan else None
params = SimParams(initial, monthly, int(years), goal, cw, loss / 100, auto if auto_mu else mu_in / 100, base_plan and base_plan["sigma"],
                   infl / 100, fee_entry, fee_a / 100, foreign / 100, fx / 100, withdraw, int(w_from))
day = f"{d['prix'].index[-1]:%Y%m%d}"
try:
    out = _run(params, code, ccy, bool(ss.get("demo")), day, base_plan and base_plan["hist"])
except ValueError as exc:
    result.error(str(exc))
    st.stop()
tab = out["tableau"]
base = tab.iloc[0]
with result:
    if ss.get("sim_case") in CASES:
        _c = CASES[ss["sim_case"]]
        html(f'<div class="s-note"><b>{_c["titre"]}</b>. {_c["idee"]} Profil obtenu : {PROFILES[ss["sim_case"]].nom}.</div>')
    with st.container(key="cols_result"):
        left, right = st.columns([1.05, 1], gap="large", vertical_alignment="center")
    with left:
        big_number(f"Dans {int(years)} an{'s' if years > 1 else ''}", money(base["Médian"], ccy),
                   f"pour {money(base['Total versé'], ccy)} investis"
                   + (f", après {money(base['Retraits'], ccy)} de retraits." if base["Retraits"] > 0 else "."))
        if base["Total versé"] > 0:
            gain = base["Médian"] + base["Retraits"] - base["Total versé"]
            items = [("Gain", money(gain, ccy), "frais déjà retirés"),
                     ("Rendement (ROI)", pct(gain / base["Total versé"], 0, True), f"en {int(years)} an{'s' if years > 1 else ''}")]
            if base["Retraits"] <= 0:
                items.append(("Rendement par an", pct(annual_rate(initial, monthly, int(years), base["Médian"]), 1, True), "en moyenne"))
            figures(items)
        if goal > 0:
            html(f'<p class="s-facts">Chance d\'atteindre {money(goal, ccy)} : '
                 f'<b>{pct(base["Probabilité d'atteindre l'objectif"], 0)}</b> selon notre calcul.</p>')
    with right:
        html(outcomes(base["Total versé"], base[BAD], base["Médian"], base[GOOD], ccy))
    if base_plan is None:
        html('<p class="s-facts">Calcul avec votre propre répartition et des rendements prudents, plus bas que ceux de « Mon plan ». '
             'Choisissez un niveau de risque pour retrouver le calcul de « Mon plan ».</p>')
    if out["perte"] and out["perte"]["depasse"]:
        st.warning(f"Cette répartition a déjà baissé de {pct(abs(out['perte']['historique']), 0)}. Vous acceptez "
                   f"{pct(out['perte']['acceptee'], 0)}. L'avenir peut faire pire.", icon=":material/warning:")

if withdraw <= 0:
    with st.expander("Année par année", icon=":material/bar_chart:"):
        html(yearly(out["normal"], int(years), ccy))
        text(f"Chaque colonne montre votre argent à la fin d'une année, si ça se passe normalement. En vert, votre "
             f"{word('Capital investi', 'capital investi')} ; en doré, votre {word('Gain', 'gain')}.")
with st.expander("Frais, inflation et hypothèses", icon=":material/receipt_long:"):
    n1, n2, n3, n4 = st.columns(4)
    n1.metric("Capital investi", money(base["Total versé"], ccy))
    n2.metric("Frais estimés", money(base["Frais estimés (médian)"], ccy))
    n3.metric("Gain ou perte", signed(money(base["Gain ou perte médian"], ccy)))
    n4.metric("Après inflation", money(base["Médian en pouvoir d'achat"], ccy),
              help="Ce que cette somme permettrait d'acheter aux prix d'aujourd'hui.")
    st.caption(f"Rendement retenu {pct(out['mu_net'])} par an"
               + (f" (dont change {pct(params.foreign_share * params.fx_drift, 2, True)})" if params.fx_drift else "")
               + f" · volatilité historique {pct(out['sigma'])} ({out['debut']:%Y}–{out['fin']:%Y}) · "
               f"{'hypothèse saisie' if not auto_mu else 'même calcul que « Mon plan »' if base_plan else 'hypothèse par classe'} : "
               f"{pct(params.mu if params.mu is not None else assumed_return(cw))}")
    takeaway(out["divergence"])
with st.expander("Pour les experts : les deux méthodes de calcul", icon=":material/calculate:"):
    show = tab.copy()
    for col in show.columns:
        show[col] = show[col].map(lambda v, c=col: pct(v, 0) if "Probabilité" in c else money(v, ccy))
    st.dataframe(show.T, width="stretch")
    st.caption("Les quantiles et probabilités sont conditionnels aux hypothèses du modèle : ce ne sont ni des pertes "
               "maximales ni des probabilités réelles.")
    st.markdown("**Et si les hypothèses changent ?** Le même calcul avec un rendement ou un risque différent.")
    s = out["sensibilite"].copy()
    st.dataframe(s.assign(**{c: s[c].map(lambda v, c=c: pct(v, 0) if "Probabilité" in c else money(v, ccy))
                             for c in s.columns}), width="stretch")
if ss.get("user"):
    if st.button("Garder cette simulation", icon=":material/bookmark:", type="tertiary"):
        Accounts().save_simulation(ss["user"], {"marche": code, "devise": ccy, "initial": initial, "mensuel": monthly,
                                                "annees": int(years), "allocation": cw},
                                   {"defavorable": float(base[BAD]), "median": float(base["Médian"]),
                                    "verse": float(base["Total versé"])})
        st.toast("Simulation enregistrée.")
if ss.get("user") and (past := Accounts().simulations(ss["user"])):
    with st.expander("Mes dernières simulations"):
        st.dataframe(pd.DataFrame([{
            "Date": s["date"].strftime("%d/%m/%Y"), "Départ": money(s["params"]["initial"], s["params"]["devise"]),
            "Par mois": money(s["params"]["mensuel"], s["params"]["devise"]), "Durée": f"{s['params']['annees']} ans",
            "Répartition": " · ".join(f"{CLASSES[k_]} {pct(v, 0)}" for k_, v in s["params"]["allocation"].items()),
            "Si ça se passe mal": money(s["resultat"]["defavorable"], s["params"]["devise"]),
            "Normalement": money(s["resultat"]["median"], s["params"]["devise"])} for s in past]),
            hide_index=True, width="stretch")
with st.expander("Trois investisseurs côte à côte : prudent, équilibré, dynamique", icon=":material/groups:",
                 expanded=ss.get("sim_case") in CASES):
    m_ma = MARKETS["MA"]
    rows = {}
    for key, c in CASES.items():
        prm = SimParams(COMMON["initial"], COMMON["monthly"], COMMON["years"], COMMON["goal"], c["weights"], c["loss"],
                        None, None, m_ma.inflation, m_ma.frais_achat, m_ma.frais_annuels, .6, 0.0)
        o = _run(prm, "MA", "MAD", bool(ss.get("demo")), day)
        b0 = o["tableau"].iloc[0]
        rows[CASES[key]["titre"].split(" · ")[1].capitalize()] = {
            "Profil (réponses)": f"{PROFILES[key].nom} ({profile_of(key).detail})",
            "Répartition": " · ".join(f"{CLASSES[k_]} {v:.0%}" for k_, v in c["weights"].items()).replace("%", " %"),
            "Capital investi": money(b0["Total versé"], "MAD"),
            "Si ça se passe mal": money(b0[BAD], "MAD"), "Si ça se passe normalement": money(b0["Médian"], "MAD"),
            "Si ça se passe bien": money(b0[GOOD], "MAD"),
            "Rendement (ROI) normal": pct(b0["Médian"] / b0["Total versé"] - 1, 0, True),
            "Rendement supposé par an": pct(o["mu"]), "Volatilité historique": pct(o["sigma"]),
            "Pire baisse passée": pct(-o["drawdown_hist"]), "Baisse acceptée": pct(c["loss"], 0),
            "Frais estimés": money(b0["Frais estimés (médian)"], "MAD"),
            "Chance d'atteindre 220 000 MAD": pct(b0["Probabilité d'atteindre l'objectif"], 0),
            "Risque de finir sous le versé": pct(b0["Probabilité de finir sous le versé"], 0)}
    st.table(pd.DataFrame(rows))
    st.caption("Exemple de présentation, avec des répartitions types et des rendements prudents fixes : ce n'est pas le calcul de « Mon plan ». "
               f"Mêmes données pour les trois : {money(COMMON['initial'], 'MAD')} au départ + "
               f"{money(COMMON['monthly'], 'MAD')} par mois pendant {COMMON['years']} ans (total versé "
               f"{money(COMMON['initial'] + 12 * COMMON['years'] * COMMON['monthly'], 'MAD')}), mêmes frais et même "
               f"inflation ; méthode {tab.index[0].lower()}. Plus de risque : un rendement normal plus élevé, mais un écart "
               "plus large entre le bon et le mauvais cas, et une pire baisse plus forte.")
disclaimer()
