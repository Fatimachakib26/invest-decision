"""
Mon parcours : le parcours guidé de l'investisseur, une étape par écran.

Marché → profil → montants → actions → stratégies → résultats → risques →
actualités → décision. L'état du parcours est gardé dans st.session_state["inv"].
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import (
    assistant,
    card,
    data_banner,
    demo_banner,
    disclaimer,
    market_prices,
    money,
    page_header,
    pct,
    pe_ratios,
    signed,
    sources_text,
    takeaway,
    term_columns,
    terms_caption,
    why,
)
from components.opportunity_ui import next_actions
from components.plan_data import strategies
from components.simple_ui import expert_intro, outcomes
from components.theme import html
from config import COLORS
from core.investor import accounts as acc
from core.investor.capacity import combine
from core.investor.decision import build_sheet
from core.investor.demo import DEMO_PE, demo_prices
from core.investor.feedback import save_feedback
from core.investor.insights import (
    SECTOR_LIMIT,
    SINGLE_LIMIT,
    drop_scenarios,
    fee_impact,
    fee_takeaway,
    results_takeaway,
    risk_level,
    risk_takeaway,
    strategy_takeaway,
)
from core.investor.markets import (
    CLASSES,
    MARKETS,
    PLACES,
    SIMULATION,
    TO_CHECK,
    entry_cost,
)
from core.investor.opportunity import (
    decision_points,
    loss_gap,
    market_note,
    profile_summary,
)
from core.investor.planner import SITUATION, Planner
from core.investor.profile import (
    DONT_KNOW,
    LIMITS,
    ORDER,
    PROFILES,
    QUESTIONS,
    accepted_loss,
    coherence_alerts,
    compute_profile,
    horizon_answer,
    influence,
)
from core.investor.projection import one_year_scenarios, project, risk_report
from core.investor.selection import (
    ABSOLUTE,
    CRITERIA_WEIGHTS,
    EXPLAIN,
    criteria_table,
    reasons,
    score_stocks,
)
from core.investor.simple_plan import loss_options
from core.investor.strategies import ALL_NAMES, METHODS, NAMES, REFERENCES
from core.investor.suitability import COMPATIBLE
from core.investor.suitability import ICONS as SUIT_ICONS

inv = st.session_state.setdefault("inv", {"step": 0, "reached": 0})
inv.setdefault("step", 0)                              # « Mon plan » crée des réponses sans numéro d'étape
LABELS = ["Marché et objectif", "Vos réponses", "Votre profil", "Placements",
          "Stratégies", "Résultats", "Risques", "Synthèse"]
# 3 étapes visibles, chacune regroupant un ou plusieurs écrans
STAGES = [("Mon profil", [0, 1, 2]), ("Mes placements", [3, 4, 5, 6]), ("Ma synthèse", [7])]
Q = {k: (q, opts) for k, q, opts in QUESTIONS}
# Une seule question par écran : les montants, puis les 3 questions du profil (la durée répond à « horizon »)
SCREENS = ["initial", "duree", *[k for k in Q if k != "horizon"]]
CLASS_COLORS = {"actions": COLORS["violet2"], "obligations": COLORS["blue"], "or": COLORS["amber"],
                "immobilier": COLORS["pink"], "monetaire": COLORS["cyan"]}
DEFAULT_MONTHLY = {"conservateur": 500, "modere": 800, "equilibre": 1000, "agressif": 1500}  # en MAD (÷ 10 en USD/EUR)
N_STOCKS = {"conservateur": 1, "modere": 2, "equilibre": 3, "agressif": 5}


def answer_text(key: str, i: int, opts: list[str]) -> str:
    """Réponse affichée ; la question « compromis » montre la baisse acceptée en argent."""
    return (loss_options(float(inv.get("initial", 0) or 0), ccy()) if key == "compromis" else opts)[i]


def cls_name(c: str) -> str:
    return CLASSES[c]


def strat_name(k: str) -> str:
    return ALL_NAMES[k]


def go_to(step: int) -> None:
    inv["step"] = step
    inv["reached"] = max(inv.get("reached", 0), step)


def nav(can_next: bool = True, next_label: str | None = None, help_blocked: str = "") -> None:
    st.write("")
    c1, _, c3 = st.columns([1, 2, 1])
    step = inv["step"]
    if step > 0 and c1.button("← Précédent", width="stretch"):
        go_to(step - 1)
        st.rerun()
    if step < len(LABELS) - 1:
        if c3.button(next_label or "Suivant →", type="primary", width="stretch",
                     disabled=not can_next):
            go_to(step + 1)
            st.rerun()
        if not can_next and help_blocked:
            st.caption(f"{help_blocked}")


# --------------------------------------------------------------------------- #
# Données et calculs mis en cache
# --------------------------------------------------------------------------- #
def stage_of(step: int) -> int:
    return next(i for i, (_, screens) in enumerate(STAGES) if step in screens)


def stage_progress(step: int) -> None:
    """Étapes cliquables : on peut revenir directement à toute étape déjà atteinte pour modifier une réponse."""
    cur = stage_of(step)
    screens = STAGES[cur][1]
    sub = f" · écran {screens.index(step) + 1}/{len(screens)} : {LABELS[step]}" if len(screens) > 1 else ""
    st.progress((step + 1) / len(LABELS), text=f"Étape {cur + 1} sur {len(STAGES)} · {STAGES[cur][0]}{sub}")
    cols = st.columns(len(STAGES))
    reached = stage_of(min(inv.get("reached", 0), len(LABELS) - 1))
    for i, (col, (name, sc)) in enumerate(zip(cols, STAGES)):
        label = f"{'✓' if i < cur else i + 1}. {name}"
        if col.button(label, key=f"stage_{i}", width="stretch", disabled=i > reached or i == cur,
                      type="secondary" if i != cur else "primary"):
            go_to(sc[0])
            inv["reached"] = max(inv.get("reached", 0), sc[0])
            st.rerun()


def signature() -> tuple:
    """Paramètres dont dépendent les résultats : s'ils changent, les choix et confirmations
    en aval sont invalidés."""
    return (inv.get("market"), inv.get("currency"), inv.get("residence"), tuple(sorted(inv.get("answers", {}).items())),
            inv.get("initial"), inv.get("monthly"), inv.get("horizon"), inv.get("profile"),
            tuple(inv.get("stocks") or ()), tuple(sorted((inv.get("fees") or {}).items())),
            tuple(sorted((inv.get("wf") or {}).items())), inv.get("fee_fixed"), inv.get("fractional"),
            *(inv.get(k) for k, _ in SITUATION))


def invalidate_if_changed() -> None:
    sig = repr(signature())
    old = inv.get("_sig")
    downstream = inv.get("comfort") or inv.get("strategy") or inv.get("reached", 0) >= 4
    if old is not None and old != sig and downstream:
        for k in ("comfort", "feedback_sent"):
            inv.pop(k, None)
        inv["strategy"] = None
        st.toast("Paramètres modifiés : résultats recalculés, confirmations à refaire.", icon=":material/sync:")
    inv["_sig"] = sig


def market():
    return MARKETS[inv.get("market", "MA")]


def ccy() -> str:
    return inv.get("currency", "MAD")


def scale() -> int:
    return 10 if ccy() == "MAD" else 1


def engine() -> Planner:
    return Planner(inv, bool(st.session_state.get("demo")), st.session_state.get("user_name", "Invité"))


def fees() -> dict:
    return engine().fees()


@st.cache_data(show_spinner=False)
def _demo(market_code: str, currency: str) -> dict:
    return demo_prices(market_code, currency)


def data() -> dict | None:
    if st.session_state.get("demo"):
        return _demo(inv.get("market", "MA"), ccy())
    try:
        with st.spinner("Chargement des cours… (jusqu'à une minute la première fois)"):
            return market_prices(inv.get("market", "MA"), ccy(), st.session_state.get("inv_nonce", 0))
    except Exception as exc:
        st.error(f"Les cours n'ont pas pu être chargés ni actualisés ({exc}). Vérifiez votre connexion Internet puis "
                 "cliquez sur « Réessayer », ou utilisez le mode démo depuis l'accueil.", icon=":material/cloud_off:")
        if st.button("↻ Réessayer"):
            st.session_state["inv_nonce"] = st.session_state.get("inv_nonce", 0) + 1
            market_prices.clear()
            st.rerun()
        return None


def returns() -> pd.DataFrame | None:
    d = data()
    return None if d is None else d["prix"].pct_change().dropna()


@st.cache_data(ttl=3600, show_spinner=False)
def _scores(r: pd.DataFrame, stocks: tuple, core: tuple, pe: dict, profile: str) -> pd.DataFrame:
    last = r.iloc[-3 * 252:]
    return score_stocks(last[list(stocks)], last[list(core)].mean(axis=1), pe, profile)


def wf() -> dict:
    """Fenêtres d'analyse des tests décalés (modifiables dans « Paramètres avancés »)."""
    return {"est": 4, "test": 2, "step": 6} | inv.get("wf", {})


def foreign_map() -> dict[str, bool]:
    return engine().foreign_map()


def costs() -> dict:
    return engine().costs()


def status(t: str) -> tuple[str, str]:
    return engine().status(t)


def assets_table(tickers: list[str] | None = None) -> pd.DataFrame:
    """Pour chaque actif : marché, devise, source et date des données, frais d'entrée, statut d'accès."""
    m, f, d = market(), fees(), data()
    rows = []
    for a in m.assets:
        if tickers is not None and a.ticker not in tickers:
            continue
        if a.synthetique:
            src = "Calculé (taux directeur)"
        elif d is None:
            src = "—"
        else:
            last = d["natifs"][a.ticker].index[-1] if a.ticker in d["natifs"] else None
            kind = ("Copie du " if d["sources"].get(a.ticker) == "cache" else "") + d.get("fournisseurs", {}).get(a.ticker, "Données fictives" if st.session_state.get("demo") else "Indisponible")
            src = f"{kind} · {last:%d/%m/%Y}" if last is not None else kind
        stt, why_ = status(a.ticker)
        rows.append({"Code": a.ticker, "Nom": a.nom, "Classe": cls_name(a.classe), "Marché de cotation": PLACES.get(a.ticker, "—"),
                     "Devise": a.devise, "Source et date des données": src,
                     "Frais d'entrée estimés": pct(entry_cost(a, m, ccy(), f), 2), "Statut d'accès": stt,
                     "Pourquoi": why_})
    return pd.DataFrame(rows)


def proposal():
    d = data()
    if d is None:
        return None
    try:
        with st.spinner("Test des stratégies sur plusieurs périodes passées… (quelques secondes la première fois)"):
            return strategies(engine(), d["prix"])
    except ValueError as exc:
        st.error(f"Impossible de construire les stratégies : {exc} Retirez des actions à l'étape « Actions » "
                 "ou changez de profil.")
        return None


def chosen():
    pr = proposal()
    if pr is None:
        return None, None
    key = inv.get("strategy") or pr.defaut
    return pr, next(s for s in pr.strategies if s.cle == key)


def class_weights(w: pd.Series) -> pd.Series:
    m = market()
    return w.groupby(lambda t: m.asset(t).classe).sum().sort_values(ascending=False)


def donut(w: pd.Series, height: int = 230) -> go.Figure:
    cw = class_weights(w)
    cw = cw[cw > 0.005]          # ignorer les poids quasi nuls (ex. 3,6e-15)
    fig = go.Figure(go.Pie(labels=[cls_name(c) for c in cw.index], values=cw.values, hole=.6, sort=False,
                           marker=dict(colors=[CLASS_COLORS[c] for c in cw.index]), textinfo="percent",
                           hovertemplate="%{label} : %{percent}<extra></extra>"))
    fig.update_layout(height=height + 50, showlegend=True, margin=dict(l=0, r=0, t=10, b=10),
                      legend=dict(orientation="h", yanchor="top", y=-0.05, x=0.5, xanchor="center"))
    return fig


# --------------------------------------------------------------------------- #
# Étapes
# --------------------------------------------------------------------------- #
def step_market() -> None:
    st.page_link("views/investor/example.py", label="Un exemple pas à pas", icon=":material/visibility:")
    c1, c2 = st.columns(2)
    res_opts = ["MA", "AUTRE"]
    res = c1.radio("Votre pays de résidence", res_opts,
                   format_func=lambda x: "Maroc" if x == "MA" else "Autre pays",
                   index=res_opts.index(inv.get("residence", "MA")), horizontal=True)
    if res != inv.get("residence"):
        inv["residence"] = res
    mk_opts = ["MA", "INT"]
    mk = c2.radio("Le marché qui vous intéresse", mk_opts,
                  format_func=lambda x: MARKETS[x].nom,
                  index=mk_opts.index(inv.get("market", "MA" if res == "MA" else "INT")), horizontal=True)
    if mk != inv.get("market"):
        inv.update(market=mk, fees={}, strategy=None)
    m = market()
    devs = list(m.devises)
    if mk == "INT" and res == "MA":
        devs = ["MAD", "USD", "EUR"]
    # Devise choisie automatiquement selon le marché (MAD au Maroc), modifiable dans les hypothèses
    if inv.get("currency") not in devs:
        inv["currency"] = devs[0]
    if mk == "INT" and res == "MA":
        st.caption("Placements étrangers : depuis le Maroc, leur achat dépend des règles de l'Office des Changes. "
                   "Résultats présentés en simulation, accès à vérifier avec votre banque.")
    f = fees()
    with st.expander(f"Voir les hypothèses et les sources (devise {ccy()}, frais, placements disponibles)"):
        inv["currency"] = st.selectbox("Devise d'affichage", devs, index=devs.index(inv["currency"]),
                                       help="Choisie automatiquement selon le marché. Tous les montants, prix et "
                                            "frais sont convertis dans cette devise.")
        st.markdown(market_note(m.code, inv["currency"], res))
        c1, c2, c3 = st.columns(3)
        with c1:
            card("Devise et taux",
                 f"Devise : <b>{ccy()}</b><br>Taux sans risque : "
                 f"<b>{pct(f['rf'], 2)}</b><br><small>{m.source_taux}</small><br>Inflation : "
                 f"<b>{pct(m.inflation)}</b><br><small>{m.source_inflation}</small>")
        with c2:
            card("Frais estimés",
                 f"À chaque achat : <b>{pct(f['achat'], 2)}</b><br>"
                 f"Conversion de devise : <b>{pct(f['change'], 2)}</b><br>"
                 f"Frais annuels (garde, fonds) : <b>{pct(f['annuels'], 2)}</b><br>"
                 f"<small>Modifiables dans « Paramètres avancés »</small>")
        with c3:
            card("Placements disponibles",
                 f"<b>{len(m.etfs())}</b> fonds (ETF, monétaire)<br><b>{len(m.stocks())}</b> "
                 f"actions<br>Classes : "
                 + ", ".join(sorted({cls_name(a.classe) for a in m.assets})))
        if inv.get("market", "MA") == "MA" or inv.get("residence", "MA") == "MA":
            st.caption("Placements à l'étranger : demandez à votre banque si vous pouvez les acheter. Résultats simulés.")
    data_banner(data())
    situation_form()
    if st.toggle("Paramètres avancés", value=inv.get("advanced", False),
                 help="Frais, taux, fenêtres d'analyse et liste détaillée des placements."):
        inv["advanced"] = True
        with st.container(border=True):
            st.markdown("**Frais et taux**")
            c1, c2, c3, c4 = st.columns(4)
            new = {"achat": c1.number_input("Frais d'achat (%)", 0.0, 5.0, f["achat"] * 100, 0.05) / 100,
                   "change": c2.number_input("Frais de change (%)", 0.0, 5.0, f["change"] * 100, 0.05) / 100,
                   "annuels": c3.number_input("Frais annuels (%)", 0.0, 5.0, f["annuels"] * 100, 0.05) / 100,
                   "rf": c4.number_input("Taux sans risque (%)", 0.0, 15.0, f["rf"] * 100, 0.05) / 100}
            if any(abs(new[k] - f[k]) > 1e-12 for k in new):
                inv["fees"] = new
                st.rerun()
            st.markdown("**Fenêtres d'analyse des stratégies**")
            w_ = wf()
            d1, d2, d3 = st.columns(3)
            new_wf = {"est": d1.selectbox("Années utilisées pour calculer la répartition", [3, 4, 5],
                                          index=[3, 4, 5].index(w_["est"])),
                      "test": d2.selectbox("Durée de chaque période de test (ans)", [1, 2, 3],
                                           index=[1, 2, 3].index(w_["test"])),
                      "step": d3.selectbox("Décalage entre deux périodes (mois)", [3, 6, 12],
                                           index=[3, 6, 12].index(w_["step"]))}
            if new_wf != w_:
                inv.update(wf=new_wf, strategy=None)
                st.rerun()
            st.markdown("**Plan d'achat**")
            e1, e2 = st.columns(2)
            ff = e1.number_input(f"Frais fixes par ordre ({ccy()})", 0.0, value=float(inv.get("fee_fixed", 0.0)), step=1.0)
            fr = e2.toggle("Mon intermédiaire permet les parts fractionnaires", value=bool(inv.get("fractional")))
            if ff != inv.get("fee_fixed", 0.0) or fr != bool(inv.get("fractional")):
                inv.update(fee_fixed=ff, fractional=fr)
                st.rerun()
            if st.button("Revenir aux valeurs par défaut"):
                inv.update(fees={}, wf={}, strategy=None)
                st.rerun()
            st.markdown("**Risques propres à ce marché**\n" + "\n".join(f"- {r_}" for r_ in m.risques))
            st.markdown("**Placements et accès réel**")
            st.dataframe(assets_table(), hide_index=True, width="stretch",
                         column_config={"Pourquoi": st.column_config.TextColumn(width="large")})
            st.caption("Frais d'entrée = frais d'achat + frais de change si l'actif n'est pas coté dans votre devise.")
    else:
        inv["advanced"] = False
    nav()




def situation_form() -> None:
    """Situation financière (facultatif) : sert à mesurer la CAPACITÉ financière, distincte de la
    tolérance au risque. Un champ vide reste inconnu (jamais supposé favorable)."""
    known = sum(inv.get(k) is not None for k, _ in SITUATION)
    with st.expander(f"Ma situation financière ({known}/{len(SITUATION)} renseignés, facultatif)",
                     expanded=False):
        cols = st.columns(3)
        for i, (k, lab) in enumerate(SITUATION):
            v = cols[i % 3].number_input(f"{lab} ({ccy()})", min_value=0.0, value=inv.get(k), step=500.0,
                                         format="%.0f", placeholder="inconnu", key=f"sit_{k}")
            inv[k] = v
        st.caption("Laissez vide ce que vous ne savez pas : le plan sera alors marqué « non vérifiable ».")


def capacity():
    return engine().capacity()


def _init(widget_key: str, value) -> None:
    """Valeur d'un champ recréé à chaque écran (le parcours garde la réponse dans inv)."""
    if widget_key not in st.session_state and value is not None:
        st.session_state[widget_key] = value


def _use_prudent(key: str, value) -> None:
    if key == "initial" and isinstance(value, tuple):
        st.session_state["w_initial"], st.session_state["w_monthly"] = value
    elif key in ("initial", "monthly", "duree"):
        st.session_state[f"w_{key}"] = value
    else:
        inv.setdefault("answers", {})[key] = value
        st.session_state[f"q_{key}"] = value
    inv["dk"] = None


def step_questions() -> None:
    """Une seule question par écran, avec « Je ne sais pas » (explication + réponse prudente à valider)."""
    k, c = scale(), ccy()
    i = min(inv.setdefault("q", 0), len(SCREENS) - 1)
    key = SCREENS[i]
    answers = inv.setdefault("answers", {})
    st.progress((i + 1) / len(SCREENS), text=f"Question {i + 1} sur {len(SCREENS)}")
    prudent, explain, answered = None, "", True
    if key == "initial":
        st.markdown("### Combien voulez-vous investir ?")
        a1, a2 = st.columns(2)
        _init("w_initial", float(inv.get("initial", 50_000 if k == 10 else 5_000)))
        inv["initial"] = a1.number_input(f"Montant en {c}", min_value=0.0, step=1000.0 * k / 10, format="%.0f",
                                         key="w_initial", help="Somme placée au départ")
        _init("w_monthly", float(inv.get("monthly", 500 * k / 10)))
        inv["monthly"] = a2.number_input(f"Versement mensuel en {c}", min_value=0.0, step=100.0 * k / 10,
                                         format="%.0f", key="w_monthly", help="Ajout chaque mois (0 si aucun)")
        explain = ("N'investissez que l'argent dont vous n'aurez pas besoin pendant plusieurs années, après avoir "
                   "gardé 3 à 6 mois de dépenses de côté. Choisissez un versement mensuel que vous pourrez "
                   "maintenir même en cas d'imprévu.")
        prudent = (10_000.0 * k / 10, 300.0 * k / 10)
        answered = inv["initial"] > 0 or inv.get("monthly", 0) > 0
    elif key == "monthly":
        st.markdown("### Combien pouvez-vous ajouter chaque mois ?")
        _init("w_monthly", float(inv.get("monthly", 500 * k / 10)))
        inv["monthly"] = st.number_input(f"Versement mensuel en {c}", min_value=0.0, step=100.0 * k / 10,
                                         format="%.0f", key="w_monthly")
        explain = ("Choisissez un montant que vous pourrez maintenir même en cas d'imprévu. Investir chaque mois "
                   "lisse le prix d'achat.")
        prudent = 300.0 * k / 10
    elif key == "duree":
        st.markdown("### Pendant combien d'années pouvez-vous laisser cet argent placé ?")
        _init("w_duree", int(inv.get("horizon", 8)))
        inv["horizon"] = int(st.slider("Durée en années", 1, 30, key="w_duree"))
        answers["horizon"] = horizon_answer(inv["horizon"])
        explain = ("Pensez à la date où vous aurez besoin de cet argent (achat, études, retraite). En bourse, "
                   "il faut souvent plusieurs années pour récupérer après une forte baisse.")
        prudent = 5
    else:
        question, opts = Q[key]
        st.markdown(f"### {question}")
        _init(f"q_{key}", answers.get(key))
        kw = {} if f"q_{key}" in st.session_state else {"index": None}
        idx = st.radio(question, range(len(opts)), key=f"q_{key}", format_func=lambda j, o=opts: answer_text(key, j, o),
                       label_visibility="collapsed", **kw)
        if idx is not None:
            answers[key] = idx
        answered = key in answers
        explain, prudent = DONT_KNOW.get(key, ("", None))
    if st.button("Je ne sais pas", key=f"dk_{key}"):
        inv["dk"] = None if inv.get("dk") == key else key
        st.rerun()
    if inv.get("dk") == key:
        with st.container(border=True):
            st.markdown(f"{explain}")
            if prudent is not None:
                label = (f"{money(prudent[0], c)} au départ et {money(prudent[1], c)} par mois" if key == "initial"
                         else money(prudent, c) if key == "monthly" else f"{prudent} ans" if key == "duree"
                         else f"« {Q[key][1][prudent]} »")
                st.markdown(f"Réponse **prudente** possible : **{label}**. C'est à vous de décider.")
                st.button("Utiliser cette réponse prudente", key=f"use_{key}", on_click=_use_prudent,
                          args=(key, prudent))
    st.write("")
    c1, _, c3 = st.columns([1, 2, 1])
    if c1.button("← Précédent", width="stretch", key="q_prev"):
        if i == 0:
            go_to(0)
        else:
            inv["q"] = i - 1
        inv["dk"] = None
        st.rerun()
    last = i == len(SCREENS) - 1
    if c3.button("Voir mon profil →" if last else "Suivant →", type="primary", width="stretch",
                 disabled=not answered, key="q_next"):
        inv["dk"] = None
        if last:
            go_to(2)
        else:
            inv["q"] = i + 1
        st.rerun()
    if not answered:
        st.caption("" + ("Saisissez un montant ou un versement mensuel." if key == "initial" else
                            "Choisissez une réponse (ou « Je ne sais pas » pour une aide)."))


def step_profile() -> None:
    answers = inv.get("answers", {})
    missing = [k for k, *_ in QUESTIONS if k not in answers]
    if missing:
        st.info("Il manque des réponses : je vous ramène à la première question sans réponse.")
        inv["q"] = SCREENS.index(missing[0] if missing[0] != "horizon" else "duree")
        go_to(1)
        st.rerun()
    res = compute_profile(answers)
    cap = capacity()
    retained = combine(res.profil, cap)
    inv["profile_calc"], inv["profil_detail"] = retained, res.detail
    if not inv.get("profile"):
        inv["profile"] = retained
    p0 = PROFILES[retained]
    c1, c2 = st.columns([1, 2])
    with c1:
        html(f'<div class="qi-icard reco"><div class="qi-icard-t">Votre profil</div>'
             f'<div class="qi-big">{p0.nom}</div>'
             f'<div>Tolérance (questionnaire) : <b>{PROFILES[res.profil].nom}</b> · {res.detail}</div>'
             f'<div>Capacité financière : <b>{PROFILES[cap.plafond].nom + " au maximum" if cap.plafond else ("pas de limite" if not cap.manquantes else "incomplète")}</b></div></div>')
    with c2:
        st.markdown(f"{p0.description}\n\n- Baisse possible : jusqu'à **{pct(p0.perte_max, 0)}** "
                    f"({money(inv.get('initial', 0) * p0.perte_max, ccy())})\n"
                    f"- Durée conseillée : {p0.horizon_conseille} ans minimum")
    loss_ok = accepted_loss(answers)
    gap = loss_gap(p0.perte_max, loss_ok)
    if gap["depasse"]:
        st.error(f"**{gap['texte']}.** Un profil {p0.nom} peut baisser de {pct(p0.perte_max, 0)} une mauvaise année"
                 + (f" ({money(float(inv.get('initial', 0) or 0) * p0.perte_max, ccy())})" if inv.get("initial") else "")
                 + (". Même ce profil, le plus prudent, peut baisser : gardez la part que vous ne pouvez pas risquer "
                    "sur un compte ou un dépôt sans risque, ou revoyez votre réponse." if retained == "conservateur" else
                    ". Choisissez un profil plus prudent ci-dessous, revoyez votre réponse, ou gardez une partie "
                    "de l'argent sans risque."), icon=":material/block:")
    elif gap["depasse"] is False:
        st.success(f"✓ Cohérent : {gap['texte']}.")
    with st.container(border=True):
        st.markdown("#### Votre synthèse personnalisée")
        st.markdown("\n".join(f"- {t}" for t in profile_summary(
            retained, res.detail, inv.get("horizon"), float(inv.get("initial", 0) or 0),
            float(inv.get("monthly", 0) or 0), loss_ok, retained if retained != res.profil else None,
            lambda v: money(v, ccy()))))
    for msg in res.plafonds + cap.raisons:
        st.warning(msg, icon=":material/shield:")
    if cap.manquantes:
        st.caption("Capacité non vérifiée faute de : " + ", ".join(cap.manquantes) + " (étape 1, « Ma situation »).")
    infl = influence(res)
    with st.expander("Corriger une réponse"):
        labels = {s_: ("Montants (départ et mensuel)" if s_ == "initial" else "Versement mensuel" if s_ == "monthly"
                       else "Durée" if s_ == "duree" else Q[s_][0]) for s_ in SCREENS}
        pick = st.selectbox("Question à modifier", SCREENS, format_func=lambda s_: labels[s_])
        if st.button("Modifier cette réponse"):
            inv["q"] = SCREENS.index(pick)
            go_to(1)
            st.rerun()
    why(("**Les réponses qui comptent le plus**\n" + "\n".join(
        f"- « {a} » : {e}" for q, a, e in infl) + "\n\n" if infl else "")
        + "| Question | Réponse |\n|---|---|\n" + "\n".join(f"| {q} | {a} |" for q, a, _ in res.contributions)
        + "\n\n| Baisse acceptée | Profil |\n|---|---|\n" + "\n".join(f"| {PROFILES[k_].regle} | {PROFILES[k_].nom} |" for k_ in ORDER)
        + "\n\nLe bon profil est le plus élevé dont vous remplissez toutes les conditions : la baisse acceptée, le nombre d'années conseillé (2, 3, 5 ou 8 ans) et l'épargne de précaution.\n\n" + LIMITS,
        "Pourquoi ce profil ?")
    opts = ORDER
    sel = st.radio("Profil retenu", opts,
                   index=opts.index(inv["profile"]), horizontal=True, format_func=lambda k_: PROFILES[k_].nom)
    if sel != inv.get("profile"):
        inv.update(profile=sel, strategy=None, stocks=None)
    if opts.index(sel) > opts.index(retained):
        st.error("△ Plus risqué que votre profil calculé : déconseillé.")
    p = PROFILES[sel]
    expenses, reserve = inv.get("expenses"), inv.get("reserve")
    alerts = coherence_alerts(answers, p.cle, inv.get("initial", 0), int(inv.get("horizon", 1)),
                              reserve if expenses else None, expenses or None, ccy())
    if alerts:
        assistant(alerts=alerts)
        if st.button("Revoir mes réponses"):
            inv["q"] = 0
            go_to(1)
            st.rerun()
    nav()


def step_stocks() -> None:
    r = returns()
    if r is None:
        return
    m, prof = market(), inv["profile"]
    stocks = [s for s in m.stocks() if s in r.columns]
    with st.spinner("Notation des actions…"):
        pe = ({t: DEMO_PE.get(t) for t in stocks} if st.session_state.get("demo") else
              pe_ratios(tuple((t, float(data()["natifs"][t].iloc[-1])) for t in stocks)))
        sc = _scores(r, tuple(stocks), tuple(t for t in m.etfs() if t in r.columns and not m.asset(t).synthetique), pe, prof)
    n = N_STOCKS[prof]
    if inv.get("stocks") is None:
        inv["stocks"] = list(sc.index[:n])
    a = sc.attrs
    st.markdown(f"Les **{n} actions les mieux notées** pour votre profil (note sur 100, pas un signal d'achat) :")
    top = list(sc.index[:n])
    for t in top:
        st.markdown(f"- **{m.asset(t).nom} ({t})** — {sc.loc[t, 'Note /100']:.0f}/100 · {reasons(sc.loc[t])}")
    best = sc.index[0]
    sub = {k_: sc.loc[best, k_] for k_ in CRITERIA_WEIGHTS[prof] if k_ in sc.columns and pd.notna(sc.loc[best, k_])}
    strong = max(sub, key=sub.get) if sub else "l'ensemble des critères"
    takeaway(f"{m.asset(best).nom} a la meilleure note ({sc.loc[best, 'Note /100']:.0f}/100), surtout pour "
             f"« {strong.lower()} ».")
    exp = st.expander("Détail des notes")
    exp.caption(f"Données : {sources_text(data(), st.session_state.get('demo'))}, cours convertis en {ccy()}, du {a['debut']:%d/%m/%Y} au "
                f"{a['fin']:%d/%m/%Y} ({a['observations']} séances) ; PER : dernier cours ÷ bénéfice par action des 12 derniers mois (SEC).")
    w = CRITERIA_WEIGHTS[prof]
    exp.markdown("**Sous-notes par critère** (chacune = moyenne d'une note relative et d'une note absolue)")
    table = pd.DataFrame({"Action": [f"{m.asset(t).nom} ({t})" for t in sc.index]})
    for k in w:
        table[f"{k} ({w[k]:.0%})"] = [None if pd.isna(v) else round(v) for v in sc[k]]
    table["Données manquantes"] = [x or "—" for x in sc["Données manquantes"]]
    table["Raisons"] = [reasons(sc.loc[t]) for t in sc.index]
    table["Note /100"] = sc["Note /100"].round(0).astype(int).values
    cfg = {c: st.column_config.NumberColumn(format="%d") for c in table.columns if "%" in c}
    cfg["Note /100"] = st.column_config.ProgressColumn("Note totale /100", min_value=0, max_value=100, format="%d")
    exp.dataframe(table, hide_index=True, width="stretch", column_config=cfg)
    missing = sc["Données manquantes"].astype(bool).sum()
    if missing:
        exp.caption(f"{missing} action(s) sans donnée pour un critère (souvent le PER) : critère non noté.")
    exp.markdown("**Détail d'une action**")
    pick = exp.selectbox("Action à détailler", list(sc.index), format_func=lambda t: f"{m.asset(t).nom} ({t})")
    det = criteria_table(sc.loc[pick], prof)
    exp.dataframe(det.assign(**{c: det[c].map(lambda v: "non noté" if pd.isna(v) else f"{v:.0f}")
                               for c in ["Note relative", "Note absolue", "Sous-note"]},
                            **{"Poids (profil)": det["Poids (profil)"].map(lambda v: pct(v, 0))}),
                 hide_index=True, width="stretch")
    exp.markdown(f"→ **Note totale de {pick} : {sc.loc[pick, 'Note /100']:.0f}/100** (moyenne pondérée des "
                "sous-notes disponibles).")
    sel = st.multiselect("Actions retenues (6 au maximum, 15 % maximum chacune)",
                         list(sc.index), default=[s for s in inv["stocks"] if s in sc.index], max_selections=6,
                         format_func=lambda t: f"{m.asset(t).nom} ({t}) — {sc.loc[t, 'Note /100']:.0f}/100", placeholder="Choisir")
    if sel != inv["stocks"]:
        inv.update(stocks=sel, strategy=None)
    low = [t for t in sel if sc.loc[t, "Note /100"] < 40]
    if low:
        st.warning(f"Note faible : {', '.join(low)}.", icon=":material/warning:")
    why("- **Note relative** : rang de 0 à 100 parmi les actions proposées. Elle dépend des autres candidates : "
        "une action peut être « bonne » seulement parce que les autres sont moins bonnes.\n"
        "- **Note absolue** : barème fixe, indépendant des autres actions :\n"
        + "\n".join(f"    - {k} : {EXPLAIN[k]}" for k in ABSOLUTE)
        + "\n- **Sous-note** = moyenne des deux. **Note totale** = moyenne des sous-notes pondérée selon votre "
          "profil, sur les seuls critères disponibles.\n- Une donnée manquante n'est **jamais** remplacée par une "
          "note neutre : elle est signalée.")
    nav()


def explain_strategy(s, p, sy) -> str:
    """Pourquoi cette stratégie correspond au profil, et quelles hypothèses influencent le résultat."""
    f, r_ = fees(), sy.loc[s.cle]
    cw = class_weights(s.poids)
    why_ = {"securite": "elle cherche les **plus petites variations possibles** : adaptée si vous voulez surtout "
                        "dormir tranquille.",
            "rendement": "elle cherche le **meilleur rendement pour chaque unité de risque**, sans sortir des "
                         "limites de votre profil.",
            "simplicite": "elle garde une **répartition fixe par type de placement**, facile à comprendre et à "
                          "suivre soi-même."}[s.cle]
    ok = "✓ dans" if s.volatilite <= p.vol_max * 1.05 else "△ au-dessus de"
    return (f"**Pour un profil {p.nom}**, {why_}\n\n"
            f"- Variations estimées : {pct(s.volatilite)} par an — {ok} la limite du profil ({pct(p.vol_max, 0)})\n"
            f"- Répartition : " + ", ".join(f"{cls_name(k)} {pct(v, 0)}" for k, v in cw.items()) + "\n"
            f"- Restée dans le risque du profil dans {pct(r_['dans_profil'], 0)} des périodes testées\n\n"
            "**Hypothèses qui influencent le résultat**\n"
            f"- Rendement espéré modéré : {pct(s.rendement_attendu)} par an (moitié passé récent, moitié moyenne "
            "de long terme)\n"
            f"- Frais : {pct(f['achat'], 2)} à l'achat, {pct(f['change'], 2)} de change, {pct(f['annuels'], 2)} par an\n"
            "- Période observée : depuis 2015 seulement ; l'avenir peut être différent")


def step_strategies() -> None:
    pr = proposal()
    if pr is None:
        nav(False)
        return
    p, sy = PROFILES[inv["profile"]], pr.synthese
    c, amt = ccy(), max(inv.get("initial", 0), 1000 * scale() / 10)
    data_banner(data())
    st.markdown(f"**3 stratégies** testées sur **{pr.n_fenetres} périodes passées**, frais déduits. "
                + (f"Celle qui domine : **{strat_name(pr.recommandee)}**." if pr.recommandee else
                   "**Aucune ne domine** : comparez le cas défavorable."))
    if pr.aucune_compatible:
        st.error("Aucune stratégie n'est compatible avec le risque de votre profil. Vous pouvez simuler, "
                 "mais le plan sera enregistré comme « à revoir ».", icon=":material/block:")
    cols = st.columns(3)
    for col, key in zip(cols, pr.options + [k for k in NAMES if k not in pr.options]):
        s = next(x for x in pr.strategies if x.cle == key)
        r_ = sy.loc[key]
        with col:
            reco = key == pr.recommandee
            option = key in pr.options and not pr.recommandee
            tag = (' <span class="qi-tag">Domine</span>' if reco else
                   ' <span class="qi-tag" style="background:rgba(159,184,172,.16);color:#9FB8AC">Option</span>'
                   if option else "")
            html(f'<div class="qi-icard {"reco" if reco else ""}"><div class="qi-icard-t">{strat_name(key)}{tag}</div>'
                 f'<small>{METHODS[key]}</small></div>')
            st.plotly_chart(donut(s.poids, 200), width="stretch", config={"displayModeBar": False},
                            key=f"donut_{key}")
            st.markdown(f"- Rendement habituel : **{pct(r_['rendement_median'])}** par an\n"
                        f"- Mauvaise période : **{pct(r_['rendement_defavorable'])}** par an\n"
                        f"- Pire baisse : **{pct(r_['pire_baisse'])}**, soit **{money(amt * r_['pire_baisse'], c)}** "
                        f"sur {money(amt, c)}")
            takeaway(strategy_takeaway(key, sy))
            with st.popover("Pourquoi pour moi ?", width="stretch"):
                st.markdown(explain_strategy(s, p, sy))
    fig = go.Figure()
    for key, color in zip(NAMES, [COLORS["cyan"], COLORS["violet2"], COLORS["amber"]]):
        wk = pr.fenetres[pr.fenetres["Stratégie"] == key]
        fig.add_trace(go.Box(y=wk["rendement"], name=strat_name(key), marker_color=color, boxpoints="all", jitter=.35,
                             pointpos=0, customdata=[f"{a:%m/%Y}–{b:%m/%Y}" for a, b in zip(wk["Début"], wk["Fin"])],
                             hovertemplate="%{customdata} : %{y:.1%} par an<extra></extra>"))
    fig.update_layout(height=340, yaxis_tickformat=".0%", showlegend=False,
                      title="Rendement annuel net de frais, période par période (chaque point = une période de 2 ans)")
    st.markdown(f"**Gain sur {wf()['test']} {'an' if wf()['test'] == 1 else 'ans'} pour {money(amt, c)}**, comparé à deux repères")
    rows = []
    for key in list(NAMES) + list(REFERENCES):
        if key not in sy.index:
            continue
        r_ = sy.loc[key]
        rows.append({"Option": strat_name(key) + (" (repère)" if key in REFERENCES else ""),
                     "Cas habituel": money(amt * ((1 + r_["rendement_median"]) ** wf()["test"] - 1), c, 0),
                     "Mauvaise période (1 sur 10)": money(amt * ((1 + r_["rendement_defavorable"]) ** wf()["test"] - 1), c, 0),
                     "Pire baisse en cours de route": money(amt * r_["pire_baisse"], c, 0)})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    keys = pr.options + [k for k in NAMES if k not in pr.options]
    cur = inv.get("strategy") or pr.defaut
    sel = st.radio("Votre choix", keys, index=keys.index(cur), horizontal=True, format_func=strat_name)
    inv["strategy"] = sel
    if pr.recommandee and sel != pr.recommandee:
        st.caption(f"Vous n'avez pas pris la stratégie qui domine ({strat_name(pr.recommandee)}) : noté dans la fiche.")
    if sel not in pr.options:
        st.warning("Trop risquée pour votre profil dans la plupart des périodes.", icon=":material/warning:")
    with st.expander("Détail des tests"):
        st.dataframe(pd.DataFrame({
            "Stratégie": [strat_name(k) for k in sy.index],
            "En tête": sy["en_tete"].map(lambda v: pct(v, 0)).values,
            "Pire période": sy["pire_rendement"].map(pct).values,
            "Dans le risque du profil": sy["dans_profil"].map(lambda v: pct(v, 0)).values}),
            hide_index=True, width="stretch")
        st.plotly_chart(fig, width="stretch")
        t = pr.fenetres.copy()
        st.dataframe(pd.DataFrame({
            "Période": [f"{a:%m/%Y} – {b:%m/%Y}" for a, b in zip(t["Début"], t["Fin"])],
            "Stratégie": t["Stratégie"].map(strat_name), "Rendement annuel net": t["rendement"].map(pct),
            "Volatilité": t["volatilite"].map(pct), "Sharpe": t["sharpe"].map(lambda v: f"{v:.2f}".replace(".", ",")),
            "Pire baisse": t["drawdown"].map(pct), "En tête": t["en_tete"].map({True: "✓", False: ""}),
            "Dans le profil": t["dans_profil"].map({True: "oui", False: "non"})}), hide_index=True, width="stretch",
            column_config=term_columns("Volatilité", "Sharpe", "Pire baisse"))
        terms_caption("Volatilité", "Sharpe", "Pire baisse")
    why("\n".join(f"- {x}" for x in pr.raisons)
        + f"\n- Repères : « {REFERENCES['equipondere']} » et « {REFERENCES['sans_risque']} » ({pct(fees()['rf'], 2)} par an)."
          "\n- Règle : une stratégie n'est dite « dominante » que si elle est en tête dans au moins 60 % des périodes, "
          "avec le meilleur Sharpe médian et un cas défavorable au moins aussi bon que les autres.\n"
          "- Les périodes se chevauchent (décalage de 6 mois) : elles ne sont pas indépendantes, et le passé "
          "**ne garantit pas** l'avenir.")
    nav()


def results_numbers():
    """Calculs partagés par les étapes Résultats, Risques et Décision (moteur commun au parcours simple)."""
    pr, d = proposal(), data()
    return None if pr is None or d is None else engine().results(pr, d)


def fan(pj, color: str, name: str, animate: bool) -> go.Figure:
    mo = pj.mensuel.iloc[: 12 * inv["horizon"]]
    x, c = mo.index / 12, ccy()
    rgba = {COLORS["violet2"]: "rgba(227,193,122,.20)", COLORS["cyan"]: "rgba(99,217,164,.16)"}.get(color, "rgba(227,193,122,.2)")

    def traces(k: int) -> list:
        sub, xs = mo.iloc[:k], x[:k]
        return [go.Scatter(x=xs, y=sub["P90"], line=dict(width=0), showlegend=False, hoverinfo="skip"),
                go.Scatter(x=xs, y=sub["P10"], fill="tonexty", fillcolor=rgba, line=dict(width=0),
                           name="8 cas sur 10"),
                go.Scatter(x=xs, y=sub["P50"], name="Si ça se passe normalement", line=dict(color=color, width=2.5)),
                go.Scatter(x=xs, y=sub["Versé"], name="Capital investi", line=dict(color=COLORS["muted"], dash="dot")),
                go.Scatter(x=xs, y=sub["Frais"], name="Frais cumulés", line=dict(color=COLORS["amber"], width=1.5))]

    years = list(range(1, inv["horizon"] + 1))
    fig = go.Figure(traces(len(mo)), frames=[go.Frame(data=traces(12 * y), name=str(y)) for y in years] if animate else None)
    lay = dict(height=360, margin=dict(t=50), xaxis_title="Années", yaxis_title=c, hovermode="x unified",
               xaxis=dict(range=[0, inv["horizon"]]), yaxis=dict(range=[0, float(mo["P90"].max()) * 1.05]),
               legend=dict(orientation="h", x=0, xanchor="left", y=-0.2, yanchor="top"))
    if animate:
        lay["updatemenus"] = [dict(type="buttons", x=0, y=1.25, xanchor="left", showactive=False, buttons=[
            dict(label="▶ Animer", method="animate", args=[None, {"frame": {"duration": 600, "redraw": False},
                                                                 "transition": {"duration": 400}, "fromcurrent": False}])])]
    fig.update_layout(**lay)
    return fig


def summary_table(pj) -> pd.DataFrame:
    c, sm = ccy(), pj.resume
    return pd.DataFrame({
        "Horizon": [f"{h} ans" for h in sm.index],
        "Capital investi": sm["Total versé"].map(lambda v: money(v, c)).values,
        "Frais payés (médian)": sm["Frais payés (médian)"].map(lambda v: money(v, c)).values,
        "Si ça se passe mal (1 sur 10 fait pire)": sm["Pessimiste (10 %)"].map(lambda v: money(v, c)).values,
        "Si ça se passe normalement (médian)": sm["Médian"].map(lambda v: money(v, c)).values,
        "Si ça se passe bien (1 sur 10 fait mieux)": sm["Optimiste (90 %)"].map(lambda v: money(v, c)).values,
        "Après inflation": sm["Médian en pouvoir d'achat actuel"].map(lambda v: money(v, c)).values,
        "Risque de finir en perte": sm["Probabilité de finir sous le total versé"].map(lambda v: pct(v, 0)).values,
    })


def show_purchase_plan(alloc: pd.DataFrame, box) -> None:
    """Tableau d'achat complet : prix indicatif daté et sourcé, quantités, frais, poids réel, accès."""
    m, c = market(), ccy()
    qfmt = (lambda q: f"{q:,.4f}".replace(",", " ").replace(".", ",")) if alloc.attrs.get("fractionnaire") else (lambda q: f"{int(q)}")
    box.dataframe(pd.DataFrame({
        "Placement": [m.asset(t).nom for t in alloc.index], "Code": list(alloc.index),
        "Marché": [PLACES.get(t, "—") for t in alloc.index], "Devise": [m.asset(t).devise for t in alloc.index],
        "Poids cible": alloc["Poids cible"].map(pct).values,
        "Prix indicatif": [money(x, c, 2) if pd.notna(x) else "indisponible" for x in alloc["Prix d'un titre"]],
        "Quantité": alloc["Nombre de titres"].map(qfmt).values,
        "Coût": alloc["Coût des titres"].map(lambda x: money(x, c)).values,
        "Frais (achat, change, fixes)": alloc["Frais d'achat"].map(lambda x: money(x, c)).values,
        "Total": alloc["Montant total"].map(lambda x: money(x, c)).values,
        "Poids réel": alloc["Poids réel"].map(pct).values,
        "Écart": alloc["Écart au poids cible"].map(lambda x: pct(x, 1, True)).values,
        "Accès": [status(t)[0] for t in alloc.index], "Statut": alloc["Statut"].values}),
        hide_index=True, width="stretch")
    box.caption(f"Prix indicatifs : dernière clôture du {alloc.attrs['date_prix']:%d/%m/%Y} ({alloc.attrs['source']}), "
                f"convertis en {c}. Ce n'est pas un prix d'exécution garanti. Liquidités restantes : "
                f"**{money(alloc.attrs['liquidites'], c)}** sur {money(alloc.attrs['budget'], c)}.")
    zero = [t for t in alloc.index if alloc.loc[t, "Nombre de titres"] == 0]
    alts = []
    if zero:
        alts.append(f"0 part pour {', '.join(zero)} : augmenter le montant initial, attendre les prochains versements"
                    + ("" if alloc.attrs.get("fractionnaire") else ", ou activer les parts fractionnaires si votre "
                       "intermédiaire le permet (paramètres avancés, étape 1)") + ".")
    if "Concentration excessive" in alloc and alloc["Concentration excessive"].any():
        alts.append("Après arrondi, une action dépasse 10 % du montant investi : répartir sur plus de titres ou un fonds.")
    sim = [t for t in alloc.index if status(t)[0] == SIMULATION]
    if sim:
        alts.append(f"Accès non confirmé pour {', '.join(sim)} : demander un équivalent disponible (fonds local, UCITS).")
    for a in alts:
        box.markdown(f"- {a}")


def concentration(w: pd.Series) -> list[dict]:
    return engine().concentration(w)


def concentration_text(a: dict) -> str:
    return engine().concentration_text(a)


def show_concentration(w: pd.Series) -> None:
    alerts = concentration(w)
    if alerts:
        st.warning("**△ Alerte de concentration**\n\n" + "\n\n".join(f"- {concentration_text(a)}" for a in alerts)
                   + "\n\nPour réduire ce risque : retirez une action à l'étape **Actions**, ou choisissez la "
                   "stratégie **Simplicité**.", icon=":material/target:")
    else:
        st.success(f"Pas de concentration excessive : aucune action ne dépasse {pct(SINGLE_LIMIT, 0)} et aucun secteur "
                   f"{pct(SECTOR_LIMIT, 0)} du portefeuille.", icon=":material/target:")


def show_fee_impact(res: dict) -> None:
    c, h = ccy(), inv["horizon"]
    rn, rg = res["pj"].resume.loc[h], res["gross"].resume.loc[h]
    fi = fee_impact(rg["Médian"], rn["Médian"], rn["Total versé"])
    with st.container(border=True):
        st.markdown("##### Ce que les frais enlèvent à votre rendement")
        a, b, d = st.columns(3)
        a.metric("Sans frais", money(fi["sans_frais"], c))
        b.metric("Avec frais", money(fi["avec_frais"], c))
        d.metric("Ce que coûtent les frais", money(-fi["ecart"], c))
        d.caption(f"soit {pct(fi['part_du_resultat'], 1)} du montant final")
        takeaway(fee_takeaway(fi, h, c))


def step_results() -> None:
    res = results_numbers()
    if res is None:
        nav(False)
        return
    s, w, alloc, pj, pb, f, c = res["s"], res["w"], res["alloc"], res["pj"], res["pb"], res["f"], ccy()
    m, h = market(), inv["horizon"]
    rn = pj.resume.loc[h]
    rk = risk_report(res["r"], max(inv["initial"], 1))
    at = assets_table(list(w.index))
    sim = at[at["Statut d'accès"] == SIMULATION]
    check = at[at["Statut d'accès"] == TO_CHECK]
    safe = project(inv["initial"], inv["monthly"], h, f["rf"], 0.0, horizons=(h,)).resume.loc[h, "Médian"]
    data_banner(res["d"])

    # 1. Résumé de décision très court
    with st.container(border=True):
        st.markdown("#### Résumé de décision")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Capital investi", money(rn["Total versé"], c),
                  help=f"{money(inv['initial'], c)} au départ + {money(inv['monthly'], c)} par mois pendant {h} ans")
        k2.metric("Rendement (ROI)", pct(rn["Médian"] / rn["Total versé"] - 1, 0, True),
                  help=f"Gain divisé par le capital investi, en {h} ans, si ça se passe normalement (scénario médian).")
        k3.metric("Niveau de risque", risk_level(s.volatilite),
                  help=f"Variations estimées : {pct(s.volatilite)} par an ; pire baisse passée : {pct(rk['drawdown'])}")
        k4.metric("Frais estimés", money(rn["Frais payés (médian)"], c),
                  help="Achat, change et frais annuels sur toute la durée (scénario médian).")
        limits = [f"stratégie {strat_name(s.cle)}", "scénarios, pas des promesses"]
        if len(sim):
            limits.append(f"{len(sim)} placement(s) simulé(s)")
        if res["foreign"] > 0:
            limits.append(f"{pct(res['foreign'], 0)} en devise étrangère")
        limits.append("impôts non simulés")
        st.caption("À savoir : " + " · ".join(limits))
    html(outcomes(rn["Total versé"], rn["Pessimiste (10 %)"], rn["Médian"], rn["Optimiste (90 %)"], c))
    takeaway(results_takeaway(rn["Total versé"], rn["Médian"], rn["Pessimiste (10 %)"],
                              rn["Probabilité de finir sous le total versé"], h, c))
    show_concentration(w)
    show_fee_impact(res)
    st.caption(f"Sans risque ({pct(f['rf'], 2)}) : environ {money(safe, c)} dans {h} ans.")

    # 2. Détails, à ouvrir au besoin
    with st.expander("Plan d'achat (simulation à confirmer auprès de votre intermédiaire)"):
        c1, c2 = st.columns([1, 3])
        c1.plotly_chart(donut(w), width="stretch", config={"displayModeBar": False})
        if alloc is not None:
            show_purchase_plan(alloc, c2)
    with st.expander("Détail des frais"):
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(f"Capital investi en {h} ans", money(rn["Total versé"], c))
        k2.metric("Frais payés", money(rn["Frais payés (médian)"], c),
                  help=f"Entrée : {pct(f['achat'], 2)} d'achat + {pct(f['change'], 2)} de change sur "
                       f"{pct(res['foreign'], 0)} en devise étrangère = {pct(res['entry'], 2)} de chaque versement ; "
                       f"puis {pct(f['annuels'], 2)} par an.")
        k3.metric("Si ça se passe normalement", money(rn["Médian"], c), signed(money(rn["Médian"] - rn["Total versé"], c)))
        k4.metric("Après inflation", money(rn["Médian en pouvoir d'achat actuel"], c),
                  help=f"Inflation supposée : {pct(m.inflation)} par an.")
        st.caption(f"Frais d'achat : {money(f['achat'] * rn['Total versé'], c)} · Frais de change : "
                   f"{money(f['change'] * res['foreign'] * rn['Total versé'], c)} · Frais annuels (médian) : "
                   f"{money(rn['Frais payés (médian)'] - res['entry'] * rn['Total versé'], c)}")
    with st.expander("Projections (deux méthodes)"):
        a1, a2 = st.columns(2)
        with a1:
            st.markdown("**Méthode 1 — loi normale**")
            st.plotly_chart(fan(pj, COLORS["violet2"], "", True), width="stretch")
            st.caption("Sous-estime les krachs.")
        with a2:
            if pb is not None:
                st.markdown("**Méthode 2 — rééchantillonnage historique**")
                st.plotly_chart(fan(pb, COLORS["cyan"], "", True), width="stretch")
                st.caption("Seulement ce qui s'est déjà produit.")
            else:
                st.info("Historique trop court pour la méthode 2.")
        if pb is not None:
            gap = pb.resume.loc[h, "Pessimiste (10 %)"] / pj.resume.loc[h, "Pessimiste (10 %)"] - 1
            takeaway(f"À {h} ans, le scénario défavorable de la méthode 2 est {'plus bas' if gap < 0 else 'plus haut'} "
                     f"de {pct(abs(gap), 1)} que celui de la méthode 1 : retenez le plus prudent des deux.")
        t1, t2 = st.tabs(["Chiffres — méthode 1", "Chiffres — méthode 2"])
        t1.dataframe(summary_table(pj), hide_index=True, width="stretch")
        if pb is not None:
            t2.dataframe(summary_table(pb), hide_index=True, width="stretch")
    amt = max(inv["initial"], 1000 * scale() / 10)
    if res["fx"]:
        with st.expander("Effet possible du change"):
            for src, (share, rate, fe) in res["fx"].items():
                q = f"{rate.iloc[-1]:.4f}".replace(".", ",")
                takeaway(f"{pct(share, 0)} de votre argent est en {src} (1 {src} = {q} {c}). Si le {src} perd 10 % "
                         f"face au {c}, votre portefeuille perd environ {pct(0.10 * share, 1)}, soit "
                         f"{money(0.10 * share * amt, c)} sur {money(amt, c)}.")
                st.dataframe(pd.DataFrame({
                    "Scénario sur 12 mois": fe.index.str.replace("Le dirham (ou votre devise)", f"Le {c}", regex=False),
                    f"Variation {src}/{c}": fe["Variation du cours"].map(lambda v: pct(v, 1, True)).values,
                    "Effet sur le portefeuille": fe["Effet sur le portefeuille"].map(lambda v: pct(v, 1, True)).values,
                    f"Sur {money(amt, c)}": fe["Montant"].map(lambda v: money(v, c)).values}),
                    hide_index=True, width="stretch")
    with st.expander("Années passées : meilleure et pire"):
        sc = one_year_scenarios(res["r"], amt)
        st.dataframe(pd.DataFrame({
            "Scénario (observé sur l'historique)": sc.index,
            "Variation sur 12 mois": sc["Variation"].map(lambda v: pct(v, 1, True)).values,
            f"Sur {money(amt, c)}": sc["Gain ou perte"].map(lambda v: money(v, c)).values}),
            hide_index=True, width="stretch")
    with st.expander("Accès aux placements" + (f" — {len(sim)} simulé(s)" if len(sim) else "")):
        if len(sim):
            st.caption(f"Non confirmés : {', '.join(sim['Code'])}.")
        if len(check):
            st.caption(f"À vérifier : {', '.join(check['Code'])}.")
        st.dataframe(at, hide_index=True, width="stretch")
    why(f"- **Méthode 1** : 2 000 avenirs tirés au hasard (loi normale) avec un rendement espéré de "
        f"**{pct(s.rendement_attendu)}** et une volatilité de **{pct(s.volatilite)}**.\n"
        "- **Méthode 2** : 2 000 avenirs construits en recollant des **blocs de 6 mois réels** de l'historique du "
        "portefeuille (krachs compris), recentrés sur le même rendement espéré.\n"
        "- Le rendement espéré est **volontairement modéré** : moitié historique sur 5 ans, moitié hypothèse de long "
        "terme par classe.\n"
        f"- Frais identiques à ceux des tests de stratégies : {pct(res['entry'], 2)} à chaque versement (achat + change) "
        f"et {pct(f['annuels'], 2)} par an. Inflation : {pct(m.inflation)} par an.",
        "Comment ces chiffres sont-ils calculés ?")
    nav()


def step_risks() -> None:
    res = results_numbers()
    if res is None:
        nav(False)
        return
    c, p = ccy(), PROFILES[inv["profile"]]
    amount = max(inv["initial"], 1000 * scale() / 10)
    rk = risk_report(res["r"], amount)
    accepted = accepted_loss(inv.get("answers")) or p.perte_max
    st.markdown(f"Baisses passées de ce portefeuille ({rk['debut']:%Y}–{rk['fin']:%Y}), pour {money(amount, c)} :")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Mauvais mois (1 sur 20)", money(amount * rk["var_mois"], c), signed(pct(rk["var_mois"])),
              delta_color="off", help="VaR 95 % sur 1 mois : 95 % des mois ont fait mieux.")
    k2.metric("Pire mois observé", money(amount * rk["pire_mois"], c), signed(pct(rk["pire_mois"])),
              delta_color="off", help=f"{rk['date_pire_mois']:%d/%m/%Y}")
    k3.metric("Pire baisse depuis un sommet", money(rk["perte_drawdown"], c), signed(pct(rk["drawdown"])), delta_color="off")
    k4.metric("Perte que vous acceptez", money(-amount * accepted, c), signed(pct(-accepted)), delta_color="off",
              help="Votre réponse à la question sur la perte acceptable.")
    if not rk["crises"].empty:
        cr = rk["crises"]
        st.dataframe(pd.DataFrame({"Crise": cr["Période"],
                                   "Période": [f"{a:%d/%m/%Y} – {b:%d/%m/%Y}" for a, b in zip(cr["Du"], cr["Au"])],
                                   "Variation": cr["Variation"].map(lambda v: pct(v, 1, True)),
                                   "Gain ou perte": cr["Gain ou perte"].map(lambda v: money(v, c))}),
                     hide_index=True, width="stretch")
    takeaway(risk_takeaway(rk["drawdown"], rk["perte_drawdown"], accepted, c))
    st.markdown(f"##### Et si votre portefeuille baissait ? (sur {money(amount, c)})")
    ds = drop_scenarios(amount, accepted=accepted)
    st.dataframe(pd.DataFrame({
        "Baisse du portefeuille": ds["Baisse"].map(lambda v: f"−{pct(v, 0)}").values,
        f"Perte en {c}": ds["Perte"].map(lambda v: money(v, c)).values,
        "Il vous resterait": ds["Valeur restante"].map(lambda v: money(v, c)).values,
        "Hausse nécessaire pour revenir": ds["Hausse nécessaire pour revenir"].map(lambda v: f"+{pct(v, 0)}").values,
        "Votre limite": ds["Au-delà de votre limite"].map(lambda b: "△ au-delà" if b else "✓ dans la limite").values}),
        hide_index=True, width="stretch")
    over = ds[ds["Au-delà de votre limite"]]
    if len(over):
        st.caption(f"△ = au-delà de votre limite ({pct(accepted, 0)}).")
    show_concentration(res["w"])
    alerts = []
    if -rk["drawdown"] > accepted:
        alerts.append(f"La pire baisse passée de ce portefeuille ({pct(rk['drawdown'])}, soit "
                      f"{money(rk['perte_drawdown'], c)}) **dépasse la perte que vous avez dit accepter** "
                      f"({pct(accepted, 0)}). Revoyez la stratégie, le profil ou votre réponse.")
    elif -rk["drawdown"] > p.perte_max * 1.25:
        alerts.append(f"La pire baisse ({pct(rk['drawdown'])}) dépasse nettement ce que supporte un profil "
                      f"{p.nom} (environ {pct(p.perte_max, 0)}).")
    if alerts:
        assistant(alerts=alerts)
        if st.button("Revoir mes réponses au profil"):
            inv["q"] = SCREENS.index("compromis")
            go_to(1)
            st.rerun()
    q = f"Si votre placement perdait **{money(-rk['perte_drawdown'], c)}** pendant plusieurs mois, resteriez-vous investi ?"
    opts = ["oui", "non"]
    ans = st.radio(q, opts, index=opts.index(inv["comfort"]) if inv.get("comfort") in opts else None,
                   format_func=lambda x: "Oui, je reste investi" if x == "oui" else "Non, c'est trop pour moi")
    if ans:
        inv["comfort"] = ans
    if ans == "non":
        st.warning("Réduisez le risque :", icon=":material/explore:")
        b1, b2 = st.columns(2)
        if res["s"].cle != "securite" and b1.button("Passer à la stratégie Sécurité"):
            inv["strategy"] = "securite"
            inv.pop("comfort", None)
            st.rerun()
        order = ORDER
        i = order.index(inv["profile"])
        if i > 0 and b2.button(f"Choisir le profil {PROFILES[order[i - 1]].nom}"):
            inv.update(profile=order[i - 1], strategy=None, stocks=None)
            inv.pop("comfort", None)
            go_to(2)
            st.rerun()
    nav(ans is not None, help_blocked="Répondez à la question pour continuer.")


def suitability(res: dict):
    return engine().suitability(res)


def build_plan(res: dict) -> dict:
    return engine().build_plan(res)


def step_decision() -> None:
    res = results_numbers()
    if res is None:
        return
    em_opts, em_now = ["oui", "non", "ne sais pas"], engine().emergency()
    em = "oui" if capacity().precaution_ok else "non" if capacity().precaution_ok is False else st.radio("Avez-vous, à côté de ce placement, une épargne de précaution (3 à 6 mois de dépenses) ?",
                  em_opts, horizontal=True, index=em_opts.index(em_now) if em_now in em_opts else 2)
    inv["emergency"] = None if em == "ne sais pas" else em
    plan = build_plan(res)
    c, h, r = ccy(), inv["horizon"], plan["resume"]
    data_banner(res["d"])
    comp = plan["compatibilite"]
    plan["points"] = pts = decision_points(comp, plan)
    with st.container(border=True):
        st.markdown("#### Synthèse d'aide à la décision")
        d1, d2, d3 = st.columns(3)
        d1.markdown("**✓ Points forts**\n" + ("\n".join(f"- {x}" for x in pts["forts"]) or "- —"))
        d2.markdown("**△ Risques**\n" + ("\n".join(f"- {x}" for x in pts["risques"]) or "- —"))
        d3.markdown("**Points à vérifier**\n" + ("\n".join(f"- {x}" for x in pts["verifier"]) or "- —"))
        top = sorted(plan["poids"], key=lambda k_: -plan["poids"][k_])
        if top:
            next_actions(top[0], top, "decision")
    with st.container(border=True):
        st.markdown(f"#### {SUIT_ICONS[comp['statut']]} Compatibilité : {comp['libelle']}")
        bad = [x for x in comp["controles"] if x["etat"] == "echec"]
        unk = [x for x in comp["controles"] if x["etat"] == "inconnu"]
        for x in bad:
            st.markdown(f"- ✕ **{x['libelle']}** — {x['detail']}" + (" *(essentiel)*" if x["essentielle"] else ""))
        for x in unk:
            st.markdown(f"- ? **{x['libelle']}** — {x['detail']}")
        if comp["alternatives"]:
            st.markdown("**À comparer** : " + " · ".join(comp["alternatives"]))
        with st.expander("Contrôles, vérifications et hypothèses"):
            st.dataframe(pd.DataFrame([{"Contrôle": x["libelle"], "État": {"ok": "✓", "echec": "✕", "inconnu": "?"}[x["etat"]],
                                        "Essentiel": "oui" if x["essentielle"] else "", "Détail": x["detail"],
                                        "Preuve": x["preuve"]} for x in comp["controles"]]),
                         hide_index=True, width="stretch")
            st.markdown("**Vérifications**\n" + "\n".join(f"- {v}" for v in comp["verifications"]))
            st.markdown("**Hypothèses**\n" + "\n".join(f"- {v}" for v in comp["hypotheses"]))
    with st.container(border=True):
        st.markdown(f"#### Mon plan en une page — stratégie {strat_name(res['s'].cle)}, profil "
                    f"{PROFILES[inv['profile']].nom}")
        k1, k2, k3 = st.columns(3)
        k1.metric("Somme investie", money(r["total_verse"], c),
                  help=f"{money(inv['initial'], c)} au départ + {money(inv['monthly'], c)} par mois pendant {h} ans")
        k2.metric("Frais estimés", money(r["frais"], c),
                  help="Achat, change et frais annuels, sur toute la durée (scénario médian).")
        k2.caption(f"soit {pct(r['frais'] / max(r['total_verse'], 1), 1)} de la somme investie")
        k3.metric("Durée", f"{h} ans")
        st.markdown(f"**Scénarios possibles dans {h} ans** (pas des promesses)")
        s1, s2, s3 = st.columns(3)
        for col, lab, v in [(s1, "Défavorable (1 sur 10)", r["defavorable"]), (s2, "Médian", r["median"]),
                            (s3, "Favorable (1 sur 10)", r["favorable"])]:
            col.metric(lab, money(v, c), signed(money(v - r["total_verse"], c)),
                       help="Écart avec la somme investie : gain (+) ou perte (−).")
        st.markdown("**Principaux risques**\n" + "\n".join(f"- {x}" for x in r["risques"]))
    ok = inv.get("comfort") == "oui" and comp["statut"] == COMPATIBLE
    (st.success if ok else st.warning)(f"**Décision proposée :** {plan['decision']}", icon=":material/check_circle:" if ok else "")
    rec = res["pr"].recommandee
    if rec and res["s"].cle != rec:
        st.caption(f"Stratégie différente de celle qui domine ({strat_name(rec)}).")
    if plan["simulation"]:
        st.caption(f"Accès non confirmé : {', '.join(plan['simulation'])}.")
    st.page_link("views/investor/news_page.py", label="Actualités liées à vos placements", icon=":material/newspaper:")
    with st.expander("Détails complets"):
        c1, c2 = st.columns(2)
        c1.markdown("**Risques**\n" + "\n".join(f"- {x}" for x in plan["risques"]))
        c1.markdown("**Frais**\n" + "\n".join(f"- {x}" for x in plan["frais"]))
        c2.markdown("**Hypothèses**\n" + "\n".join(f"- {x}" for x in plan["hypotheses"]))
        c2.markdown("**Plan de suivi**\n" + "\n".join(f"- {x}" for x in plan["suivi"]))
    st.markdown("**Avant de confirmer**")
    ck = abs(hash(inv.get("_sig", ""))) % 10**8   # nouvelles cases si les paramètres changent
    checks = [st.checkbox("Je peux perdre une partie de l'argent investi.", key=f"ck1_{ck}"),
              st.checkbox("Les projections sont des scénarios, pas des promesses.", key=f"ck2_{ck}"),
              st.checkbox("Aucun ordre réel n'est passé : j'investis auprès de ma banque.", key=f"ck3_{ck}")]
    ready = all(checks)
    sheet = build_sheet(plan)
    b1, b2 = st.columns(2)
    b1.download_button("Télécharger ma fiche", sheet,
                       file_name=f"fiche_decision_{datetime.now():%Y%m%d}.html", mime="text/html",
                       width="stretch", disabled=not ready, type="primary")
    user = st.session_state.get("user")
    if user:
        if b2.button("Enregistrer mon plan pour le suivi", width="stretch", disabled=not ready):
            acc.Accounts().save_plan(user, plan)
            st.success(f"Plan enregistré avec le statut « {comp['libelle']} ». Retrouvez-le sur l'accueil.")
    else:
        b2.caption("Créez un compte pour enregistrer le plan.")
    st.divider()
    st.markdown("#### Votre avis (anonyme)")
    if inv.get("feedback_sent"):
        st.success("Merci pour votre avis !")
    else:
        with st.form("feedback"):
            note = st.select_slider("Le parcours était-il facile à comprendre ?", options=[1, 2, 3, 4, 5], value=4,
                                    format_func=lambda n: {1: "1 · Très difficile", 2: "2", 3: "3", 4: "4",
                                                           5: "5 · Très facile"}[n])
            hard = st.multiselect("Quels écrans étaient difficiles à comprendre ?", LABELS, placeholder="Choisir")
            comment = st.text_area("Une remarque ? (facultatif)", max_chars=1000)
            if st.form_submit_button("Envoyer mon avis"):
                save_feedback(note, hard, comment)
                inv["feedback_sent"] = True
                st.rerun()
    nav()


# --------------------------------------------------------------------------- #
# Affichage
# --------------------------------------------------------------------------- #
page_header("Mon plan, avec tous les réglages", "Les mêmes calculs que « Mon plan », étape par étape.")
if not inv["step"]:
    expert_intro("Page d'expert", "Vous choisissez vous-même les actions, la stratégie et les frais, et vous voyez l'effet sur votre "
                 "rendement et votre risque. Pour un résultat simple en 4 questions, « Mon plan » suffit.",
                 ("Rendement", "Volatilité", "Pire baisse", "Ratio de Sharpe", "Médian"))
demo_banner()
if st.session_state.pop("resumed", None):
    st.toast("Parcours repris là où vous l'aviez laissé.", icon=":material/save:")
invalidate_if_changed()
step = min(inv["step"], len(LABELS) - 1)
inv["step"] = step
if step >= 3 and not inv.get("profile"):
    go_to(1)
    step = 1
stage_progress(step)
[step_market, step_questions, step_profile, step_stocks, step_strategies, step_results, step_risks,
 step_decision][step]()

# Sauvegarde automatique (compte connecté) : le parcours peut être repris plus tard
user = st.session_state.get("user")
if user:
    snap = {k: v for k, v in inv.items() if k != "dk"}
    if snap != st.session_state.get("_saved_draft"):
        acc.Accounts().save_draft(user, snap)
        st.session_state["_saved_draft"] = dict(snap)
    c1, c2 = st.columns([3, 1])
    c1.caption("Sauvegardé automatiquement.")
    if c2.button("Recommencer à zéro", key="restart"):
        acc.Accounts().clear_draft(user)
        st.session_state["inv"] = {"step": 0, "reached": 0}
        for key_ in [k for k in st.session_state if str(k).startswith(("q_", "w_"))]:
            del st.session_state[key_]
        st.rerun()
else:
    st.caption("Invité : parcours non sauvegardé.")
disclaimer()
