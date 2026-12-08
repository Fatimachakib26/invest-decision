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

from components.investor_ui import (page_header, assistant, card, data_banner, demo_banner, disclaimer, market_prices, money,
                                    news, pct, pe_ratios, progress, show_news, takeaway, why, words)
from components.theme import html
from config import COLORS
from core.investor import accounts as acc
from core.investor.decision import build_sheet
from core.investor.markets import CLASSES, MARKETS, PLACES, SIMULATION, TO_CHECK, availability, entry_cost
from core.investor.demo import DEMO_PE, demo_prices
from core.investor.feedback import save_feedback
from core.investor.insights import (SECTOR_LIMIT, SINGLE_LIMIT, concentration_alerts, drop_scenarios, fee_impact,
                                    fee_takeaway, results_takeaway, risk_level, risk_takeaway, strategy_takeaway)
from core.investor.profile import (ACCEPTED_LOSS, DONT_KNOW, LIMITS, MAX_POINTS, PROFILES, QUESTIONS, coherence_alerts,
                                   compute_profile, horizon_answer, influence)
from core.investor.projection import bootstrap_project, fx_effect, one_year_scenarios, project, risk_report
from core.investor.selection import ABSOLUTE, CRITERIA_WEIGHTS, EXPLAIN, allocate, criteria_table, reasons, score_stocks
from core.investor.strategies import ALL_NAMES, METHODS, NAMES, REFERENCES, propose
from core.portfolio import buy_and_hold_returns

inv = st.session_state.setdefault("inv", {"step": 0, "reached": 0})
LABELS = ["Marché", "Vos réponses", "Votre profil", "Actions",
          "Stratégies", "Résultats", "Risques",
          "Actualités", "Décision"]
Q = {k: (q, opts) for k, q, opts in QUESTIONS}
# Parcours court : une seule question par écran ; les 4 essentielles d'abord
SCREENS = ["initial", "duree", "liquidite", "perte", "monthly", "reaction", "objectif", "precaution", "revenus",
           "part", "experience", "age"]
SCREEN_WORDS = {"initial": ("Risque", "Épargne de précaution"), "duree": ("Horizon de placement", "Volatilité"),
                "liquidite": ("Épargne de précaution", "Horizon de placement"), "perte": ("Rendement", "Risque"),
                "monthly": ("Diversification", "Rendement"), "reaction": ("Baisse maximale", "Risque"),
                "objectif": ("Rendement", "Inflation"), "precaution": ("Épargne de précaution",)}
CLASS_COLORS = {"actions": COLORS["violet2"], "obligations": COLORS["blue"], "or": COLORS["amber"],
                "immobilier": COLORS["pink"], "monetaire": COLORS["cyan"]}
DEFAULT_MONTHLY = {"conservateur": 500, "modere": 1000, "agressif": 1500}  # en MAD (÷ 10 en USD/EUR)
N_STOCKS = {"conservateur": 2, "modere": 3, "agressif": 5}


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
            st.caption(f"🔒 {help_blocked}")


# --------------------------------------------------------------------------- #
# Données et calculs mis en cache
# --------------------------------------------------------------------------- #
def market():
    return MARKETS[inv.get("market", "MA")]


def ccy() -> str:
    return inv.get("currency", "MAD")


def scale() -> int:
    return 10 if ccy() == "MAD" else 1


def fees() -> dict:
    m = market()
    base = {"achat": m.frais_achat, "change": m.frais_change, "annuels": m.frais_annuels, "rf": m.taux_sans_risque}
    return base | inv.get("fees", {})


@st.cache_data(show_spinner=False)
def _demo(market_code: str, currency: str) -> dict:
    return demo_prices(market_code, currency)


def data() -> dict | None:
    if st.session_state.get("demo"):
        return _demo(inv.get("market", "MA"), ccy())
    try:
        with st.spinner("Chargement des cours Yahoo Finance… (jusqu'à une minute la première fois)"):
            return market_prices(inv.get("market", "MA"), ccy(), st.session_state.get("inv_nonce", 0))
    except Exception as exc:
        st.error(f"Les cours n'ont pas pu être chargés ni actualisés ({exc}). Vérifiez votre connexion Internet puis "
                 "cliquez sur « Réessayer », ou utilisez le mode démo depuis l'accueil.", icon="📡")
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


@st.cache_data(ttl=3600, show_spinner=False)
def _propose(r: pd.DataFrame, rf: float, profile: str, class_of: dict, caps: dict, costs: dict, foreign: dict,
             est: int = 4, test: int = 2, step: int = 6):
    return propose(r, rf, PROFILES[profile], class_of, caps, est_years=est, test_years=test, step_months=step,
                   costs=costs, foreign=foreign)


def wf() -> dict:
    """Fenêtres d'analyse des tests décalés (modifiables dans « Paramètres avancés »)."""
    return {"est": 4, "test": 2, "step": 6} | inv.get("wf", {})


def foreign_map() -> dict[str, bool]:
    """Actif coté dans une autre devise que celle de l'investisseur → frais et risque de change."""
    return {a.ticker: a.devise != ccy() for a in market().assets}


def costs() -> dict:
    f = fees()
    return {"achat": f["achat"], "change": f["change"], "annuels": f["annuels"]}


def status(t: str) -> tuple[str, str]:
    return availability(market().asset(t), inv.get("market", "MA"), inv.get("residence", "MA"))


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
            kind = {"live": "Yahoo Finance", "cache": "Copie locale Yahoo"}.get(d["sources"].get(a.ticker), "Indisponible")
            src = f"{kind} · {last:%d/%m/%Y}" if last is not None else kind
        stt, why_ = status(a.ticker)
        rows.append({"Code": a.ticker, "Nom": a.nom, "Classe": cls_name(a.classe), "Marché de cotation": PLACES.get(a.ticker, "—"),
                     "Devise": a.devise, "Source et date des données": src,
                     "Frais d'entrée estimés": pct(entry_cost(a, m, ccy(), f), 2), "Statut d'accès": stt,
                     "Pourquoi": why_})
    return pd.DataFrame(rows)


def proposal():
    r = returns()
    if r is None:
        return None
    m = market()
    uni = m.etfs() + [s for s in (inv.get("stocks") or []) if s in r.columns]
    class_of = {a.ticker: a.classe for a in m.assets}
    caps = {a.ticker: a.plafond for a in m.assets}
    try:
        with st.spinner("Test des stratégies sur plusieurs périodes passées… (quelques secondes la première fois)"):
            return _propose(r[uni], fees()["rf"], inv["profile"], class_of, caps, costs(),
                            {t: v for t, v in foreign_map().items() if t in uni}, **wf())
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
    assistant("Bonjour ! Je vous accompagne pas à pas jusqu'à votre décision d'investissement. "
                "Commençons par votre **marché** : il fixe la devise, les frais et les placements disponibles.")
    st.page_link("views/investor/example.py", label="Première fois ? Voir d'abord la démonstration guidée (2 min)", icon="👀")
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
    cur = inv.get("currency") if inv.get("currency") in devs else devs[0]
    inv["currency"] = st.selectbox("Devise d'affichage", devs, index=devs.index(cur),
                                   help="Tous les montants, prix et frais seront convertis dans cette devise.")
    f = fees()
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
             f"<small>Hypothèses modifiables ci-dessous</small>")
    with c3:
        card("Placements disponibles",
             f"<b>{len(m.etfs())}</b> fonds (ETF, monétaire)<br><b>{len(m.stocks())}</b> "
             f"actions<br>Classes : "
             + ", ".join(sorted({cls_name(a.classe) for a in m.assets})))
    words("Taux sans risque", "Frais de courtage", "Risque de change")
    data_banner(data())
    if inv.get("market", "MA") == "MA" or inv.get("residence", "MA") == "MA":
        st.warning("Les placements cotés à l'étranger ne sont **pas confirmés comme achetables** pour vous : les "
                   "résultats qui les utilisent sont une **simulation**. Vérifiez auprès de votre banque.", icon="🧪")
    st.caption("Vous pouvez continuer sans rien modifier : les valeurs proposées conviennent à un premier passage.")
    if st.toggle("⚙️ Paramètres avancés", value=inv.get("advanced", False),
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


def _init(widget_key: str, value) -> None:
    """Valeur d'un champ recréé à chaque écran (le parcours garde la réponse dans inv)."""
    if widget_key not in st.session_state and value is not None:
        st.session_state[widget_key] = value


def _use_prudent(key: str, value) -> None:
    if key in ("initial", "monthly", "duree"):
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
    st.progress((i + 1) / len(SCREENS), text=f"Question {i + 1} sur {len(SCREENS)}"
                + (" · les 4 questions essentielles" if i < 4 else " · encore quelques questions rapides"))
    prudent, explain, answered = None, "", True
    if key == "initial":
        st.markdown("### 💰 Combien voulez-vous investir au départ ?")
        _init("w_initial", float(inv.get("initial", 50_000 if k == 10 else 5_000)))
        inv["initial"] = st.number_input(f"Montant en {c}", min_value=0.0, step=1000.0 * k / 10, format="%.0f",
                                         key="w_initial")
        explain = ("N'investissez que l'argent dont vous n'aurez pas besoin pendant plusieurs années, après avoir "
                   "gardé 3 à 6 mois de dépenses de côté. Un premier montant modeste permet d'apprendre.")
        prudent = 10_000.0 * k / 10
        answered = inv["initial"] > 0 or inv.get("monthly", 0) > 0
    elif key == "monthly":
        st.markdown("### 📅 Combien pouvez-vous ajouter chaque mois ?")
        st.caption("Mettez 0 si vous ne voulez pas faire de versements réguliers.")
        _init("w_monthly", float(inv.get("monthly", 500 * k / 10)))
        inv["monthly"] = st.number_input(f"Versement mensuel en {c}", min_value=0.0, step=100.0 * k / 10,
                                         format="%.0f", key="w_monthly")
        explain = ("Choisissez un montant que vous pourrez maintenir même en cas d'imprévu. Investir chaque mois "
                   "lisse le prix d'achat.")
        prudent = 300.0 * k / 10
    elif key == "duree":
        st.markdown("### ⏳ Pendant combien d'années pouvez-vous laisser cet argent placé ?")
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
        idx = st.radio(question, range(len(opts)), key=f"q_{key}", format_func=lambda j, o=opts: o[j][0],
                       label_visibility="collapsed", **kw)
        if idx is not None:
            answers[key] = idx
        answered = key in answers
        explain, prudent = DONT_KNOW.get(key, ("", None))
    if key in SCREEN_WORDS:
        words(*SCREEN_WORDS[key])
    if st.button("🤷 Je ne sais pas", key=f"dk_{key}"):
        inv["dk"] = None if inv.get("dk") == key else key
        st.rerun()
    if inv.get("dk") == key:
        with st.container(border=True):
            st.markdown(f"💡 {explain}")
            if prudent is not None:
                label = (money(prudent, c) if key in ("initial", "monthly") else f"{prudent} ans" if key == "duree"
                         else f"« {Q[key][1][prudent][0]} »")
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
        st.caption("🔒 " + ("Saisissez un montant ou un versement mensuel." if key == "initial" else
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
    inv["profile_calc"], inv["score"] = res.profil, res.score
    if not inv.get("profile"):
        inv["profile"] = res.profil
    p0 = PROFILES[res.profil]
    assistant(f"D'après vos réponses, votre profil est estimé **{p0.nom}**. C'est une estimation, pas un diagnostic : "
              "vous pouvez corriger une réponse à tout moment.")
    c1, c2 = st.columns([1, 2])
    with c1:
        html(f'<div class="qi-icard reco"><div class="qi-icard-t">Votre profil</div>'
             f'<div class="qi-big">{p0.nom}</div>'
             f'<div>Score : <b>{res.score:.0f}/100</b></div></div>')
        st.progress(res.score / 100)
    with c2:
        st.markdown(f"**{p0.description}**")
        st.markdown(f"- Objectif : {p0.objectif}\n- Baisse possible : jusqu'à {pct(p0.perte_max, 0)}, soit "
                    f"**{money(inv.get('initial', 0) * p0.perte_max, ccy())}** sur votre montant\n"
                    f"- Durée conseillée : {p0.horizon_conseille} ans minimum")
    takeaway(f"Un profil {p0.nom.split(' (')[0]} accepte des baisses temporaires jusqu'à environ "
             f"{pct(p0.perte_max, 0)} pour viser un rendement {p0.rendement_indicatif}. Si une telle baisse vous ferait "
             "tout vendre, choisissez plus prudent.")
    words("Risque", "Volatilité", "Horizon de placement")
    for cap in res.plafonds:
        st.warning(cap, icon="🛡️")
    infl = influence(res)
    if infl:
        st.markdown("**Les réponses qui comptent le plus**\n" + "\n".join(
            f"- « {a} » ({q.lower().rstrip(' ?')}) : {e}" for q, a, e in infl))
    with st.expander("✏️ Corriger une réponse"):
        labels = {s_: ("Montant de départ" if s_ == "initial" else "Versement mensuel" if s_ == "monthly"
                       else "Durée" if s_ == "duree" else Q[s_][0]) for s_ in SCREENS}
        pick = st.selectbox("Question à modifier", SCREENS, format_func=lambda s_: labels[s_])
        if st.button("Modifier cette réponse"):
            inv["q"] = SCREENS.index(pick)
            go_to(1)
            st.rerun()
    st.info(LIMITS, icon="🔎")
    why("| Question | Réponse | Points |\n|---|---|---|\n" + "\n".join(
        f"| {q} | {a} | {pts}/{mx} |" for q, a, pts, mx in res.contributions)
        + f"\n\n**Total : {res.points}/{MAX_POINTS} = {res.score:.0f}/100.** Seuils : moins de 40 → Conservateur ; "
          "40 à 69 → Modéré ; 70 et plus → Agressif. Les règles de prudence ne peuvent que rendre le profil "
          "plus prudent.", "❓ Pourquoi ce profil ?")
    opts = ["conservateur", "modere", "agressif"]
    sel = st.radio("Profil retenu pour la suite (vous pouvez choisir plus prudent)", opts,
                   index=opts.index(inv["profile"]), horizontal=True, format_func=lambda k_: PROFILES[k_].nom)
    if sel != inv.get("profile"):
        inv.update(profile=sel, strategy=None, stocks=None)
    if opts.index(sel) > opts.index(res.profil):
        st.error("⚠️ Ce profil est plus risqué que celui calculé d'après vos réponses : l'assistant le déconseille.")
    p, k = PROFILES[sel], scale()
    st.markdown(f"**Vos montants** : {money(inv.get('initial', 0), ccy())} au départ, "
                f"{money(inv.get('monthly', 0), ccy())} par mois, pendant {inv.get('horizon', 0)} ans.")
    with st.expander("🛟 Vérifier mon épargne de précaution (facultatif)", expanded=bool(inv.get("expenses"))):
        e1, e2 = st.columns(2)
        expenses = e1.number_input(f"Dépenses mensuelles du foyer ({ccy()})", min_value=0.0,
                                   value=float(inv.get("expenses", 0.0)), step=500.0 * k / 10, format="%.0f")
        reserve = e2.number_input(f"Épargne disponible gardée de côté, hors ce placement ({ccy()})", min_value=0.0,
                                  value=float(inv.get("reserve", 0.0)), step=1000.0 * k / 10, format="%.0f")
        inv.update(expenses=expenses, reserve=reserve)
    alerts = coherence_alerts(answers, p.cle, inv.get("initial", 0), int(inv.get("horizon", 1)),
                              reserve if expenses else None, expenses or None, ccy())
    if alerts:
        assistant("J'ai repéré des points à revoir avant d'aller plus loin :", alerts=alerts)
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
        pe = ({t: DEMO_PE.get(t) for t in stocks} if st.session_state.get("demo") else pe_ratios(tuple(stocks)))
        sc = _scores(r, tuple(stocks), tuple(t for t in m.etfs() if t in r.columns and not m.asset(t).synthetique), pe, prof)
    n = N_STOCKS[prof]
    if inv.get("stocks") is None:
        inv["stocks"] = list(sc.index[:n])
    a = sc.attrs
    assistant(f"Votre portefeuille repose d'abord sur des **fonds diversifiés**. Vous pouvez y ajouter quelques "
              f"**actions**. Je les compare sur 5 critères ; je vous propose les **{n} mieux notées**.",
              tips=["La note est une **aide à la comparaison, pas un signal d'achat** : elle résume le passé récent, "
                    "qui ne garantit pas l'avenir."])
    top = list(sc.index[:n])
    for t in top:
        st.markdown(f"- **{m.asset(t).nom} ({t})** — {sc.loc[t, 'Note /100']:.0f}/100 · {reasons(sc.loc[t])}")
    best = sc.index[0]
    sub = {k_: sc.loc[best, k_] for k_ in CRITERIA_WEIGHTS[prof] if k_ in sc.columns and pd.notna(sc.loc[best, k_])}
    strong = max(sub, key=sub.get) if sub else "l'ensemble des critères"
    takeaway(f"{m.asset(best).nom} a la meilleure note ({sc.loc[best, 'Note /100']:.0f}/100), surtout grâce au critère "
             f"« {strong.lower()} ». Une bonne note résume le passé récent : elle ne dit pas si l'action va monter.")
    words("PER", "Volatilité", "Diversification")
    exp = st.expander("📊 Voir le détail des notes (critères, données utilisées)")
    exp.caption(f"Données : cours Yahoo Finance convertis en {ccy()}, du {a['debut']:%d/%m/%Y} au "
                f"{a['fin']:%d/%m/%Y} ({a['observations']} séances) ; PER : Yahoo Finance, dernière valeur.")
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
        exp.warning(f"{missing} action(s) sans donnée pour au moins un critère (souvent le PER) : ce critère n'est "
                   "**pas noté** pour elles et la note totale est calculée sur les critères disponibles. "
                   "La comparaison est donc moins complète pour ces actions.", icon="🕳️")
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
                         format_func=lambda t: f"{m.asset(t).nom} ({t}) — {sc.loc[t, 'Note /100']:.0f}/100")
    if sel != inv["stocks"]:
        inv.update(stocks=sel, strategy=None)
    low = [t for t in sel if sc.loc[t, "Note /100"] < 40]
    if low:
        st.warning(f"Note faible pour votre profil : {', '.join(low)}. Vérifiez que c'est un choix réfléchi.", icon="⚠️")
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
    ok = "✅ dans" if s.volatilite <= p.vol_max * 1.05 else "⚠️ au-dessus de"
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
    tips = ([f"Une stratégie domine clairement : **{strat_name(pr.recommandee)}**."] if pr.recommandee else
            ["**Aucune stratégie ne domine clairement** : je ne prétends pas qu'une seule est la meilleure. "
             "Comparez surtout le **cas défavorable**, selon les baisses que vous pouvez supporter."])
    assistant(f"Voici **3 stratégies** pour un profil **{p.nom}**, toutes dans les limites de votre profil. "
              f"Plutôt qu'une seule période, je les ai testées sur **{pr.n_fenetres} périodes de {wf()['test']} {'an' if wf()['test'] == 1 else 'ans'} décalées** "
              f"(du {pr.debut_test:%m/%Y} au {pr.fin_test:%m/%Y}), **frais et change déduits**, chaque fois avec des "
              f"poids calculés uniquement sur les {wf()['est']} années précédentes.", tips=tips)
    cols = st.columns(3)
    for col, key in zip(cols, pr.options + [k for k in NAMES if k not in pr.options]):
        s = next(x for x in pr.strategies if x.cle == key)
        r_ = sy.loc[key]
        with col:
            reco = key == pr.recommandee
            option = key in pr.options and not pr.recommandee
            tag = (' <span class="qi-tag">Domine</span>' if reco else
                   ' <span class="qi-tag" style="background:rgba(59,130,246,.18);color:#93C5FD;border-color:rgba(59,130,246,.5)">Option</span>'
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
    st.markdown(f"**Comparaison avec des options simples** — ce qu'aurait donné {money(amt, c)} placés {wf()['test']} {'an' if wf()['test'] == 1 else 'ans'}, "
                "frais déduits (périodes passées, pas une promesse)")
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
    st.caption(f"Repères : « {REFERENCES['equipondere']} » = même montant dans chaque placement proposé ; "
               f"« {REFERENCES['sans_risque']} » = taux sans risque de {pct(fees()['rf'], 2)} par an, sans baisse. "
               "Une stratégie qui ne fait pas mieux que ces repères, en tenant compte du risque, n'apporte pas grand-chose.")
    words("Rendement", "Risque", "Diversification")
    keys = pr.options + [k for k in NAMES if k not in pr.options]
    cur = inv.get("strategy") or pr.defaut
    sel = st.radio("Votre choix", keys, index=keys.index(cur), horizontal=True, format_func=strat_name)
    inv["strategy"] = sel
    if pr.recommandee and sel != pr.recommandee:
        st.info(f"Vous avez choisi **{strat_name(sel)}** au lieu de la stratégie qui domine : c'est possible, "
                "l'assistant le notera dans la fiche de décision.")
    if sel not in pr.options:
        st.warning("Cette stratégie est sortie du risque de votre profil dans la majorité des périodes testées.", icon="⚠️")
    with st.expander("📋 Voir le détail des tests (graphique et toutes les périodes)"):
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
            "Dans le profil": t["dans_profil"].map({True: "oui", False: "non"})}), hide_index=True, width="stretch")
    why("\n".join(f"- {x}" for x in pr.raisons)
        + "\n- Règle : une stratégie n'est dite « dominante » que si elle est en tête dans au moins 60 % des périodes, "
          "avec le meilleur Sharpe médian et un cas défavorable au moins aussi bon que les autres.\n"
          "- Les périodes se chevauchent (décalage de 6 mois) : elles ne sont pas indépendantes, et le passé "
          "**ne garantit pas** l'avenir.")
    nav()


def results_numbers():
    """Calculs partagés par les étapes Résultats, Risques et Décision. Frais d'achat et de change
    appliqués de la même façon que dans les tests des stratégies."""
    pr, s = chosen()
    d = data()
    if s is None or d is None:
        return None
    f = fees()
    m = market()
    w = s.poids[s.poids > 1e-4]
    w = w / w.sum()
    prices = d["prix"].iloc[-1]
    amount = inv["initial"]
    foreign = float(sum(w[t] for t in w.index if m.asset(t).devise != ccy()))
    entry = f["achat"] + f["change"] * foreign          # frais d'entrée effectifs par versement
    alloc = allocate(amount, w, prices, entry) if amount > 0 else None
    r_hist = buy_and_hold_returns(d["prix"].pct_change().dropna()[w.index], w)
    args = dict(initial=amount, monthly=inv["monthly"], years=inv["horizon"], fee_buy=entry,
                fee_annual=f["annuels"], inflation=m.inflation)
    pj = project(mu=s.rendement_attendu, sigma=s.volatilite, **args)
    gross = project(mu=s.rendement_attendu, sigma=s.volatilite, **{**args, "fee_buy": 0.0, "fee_annual": 0.0})
    try:
        pb = bootstrap_project(r_hist, mu=s.rendement_attendu, **args)
    except ValueError:
        pb = None
    fx = {}
    if foreign > 0:
        for src, rate in d["taux"].items():
            share = float(sum(w[t] for t in w.index if m.asset(t).devise == src))
            if share > 0 and len(rate) > 300:
                fx[src] = (share, rate, fx_effect(rate, share, max(amount, 1000 * scale() / 10)))
    return {"pr": pr, "s": s, "w": w, "alloc": alloc, "foreign": foreign, "entry": entry, "pj": pj, "pb": pb,
            "gross": gross, "r": r_hist, "d": d, "f": f, "fx": fx}


def fan(pj, color: str, name: str, animate: bool) -> go.Figure:
    mo = pj.mensuel.iloc[: 12 * inv["horizon"]]
    x, c = mo.index / 12, ccy()
    rgba = {COLORS["violet2"]: "rgba(139,92,246,.22)", COLORS["cyan"]: "rgba(34,211,238,.18)"}.get(color, "rgba(139,92,246,.2)")

    def traces(k: int) -> list:
        sub, xs = mo.iloc[:k], x[:k]
        return [go.Scatter(x=xs, y=sub["P90"], line=dict(width=0), showlegend=False, hoverinfo="skip"),
                go.Scatter(x=xs, y=sub["P10"], fill="tonexty", fillcolor=rgba, line=dict(width=0),
                           name="8 cas sur 10"),
                go.Scatter(x=xs, y=sub["P50"], name="Scénario médian", line=dict(color=color, width=2.5)),
                go.Scatter(x=xs, y=sub["Versé"], name="Versé", line=dict(color=COLORS["muted"], dash="dot")),
                go.Scatter(x=xs, y=sub["Frais"], name="Frais cumulés", line=dict(color=COLORS["amber"], width=1.5))]

    years = list(range(1, inv["horizon"] + 1))
    fig = go.Figure(traces(len(mo)), frames=[go.Frame(data=traces(12 * y), name=str(y)) for y in years] if animate else None)
    lay = dict(height=360, margin=dict(t=50), xaxis_title="Années", yaxis_title=c, hovermode="x unified",
               xaxis=dict(range=[0, inv["horizon"]]), yaxis=dict(range=[0, float(mo["P90"].max()) * 1.05]),
               legend=dict(orientation="h", y=-0.2))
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
        "Total versé": sm["Total versé"].map(lambda v: money(v, c)).values,
        "Frais payés (médian)": sm["Frais payés (médian)"].map(lambda v: money(v, c)).values,
        "Scénario défavorable (1 sur 10 fait pire)": sm["Pessimiste (10 %)"].map(lambda v: money(v, c)).values,
        "Scénario médian": sm["Médian"].map(lambda v: money(v, c)).values,
        "Scénario favorable (1 sur 10 fait mieux)": sm["Optimiste (90 %)"].map(lambda v: money(v, c)).values,
        "Médian en pouvoir d'achat d'aujourd'hui": sm["Médian en pouvoir d'achat actuel"].map(lambda v: money(v, c)).values,
        "Risque de finir sous le versé": sm["Probabilité de finir sous le total versé"].map(lambda v: pct(v, 0)).values,
    })


def concentration(w: pd.Series) -> list[dict]:
    m = market()
    return concentration_alerts(w.to_dict(), {t: m.asset(t).nom for t in w.index})


def concentration_text(a: dict) -> str:
    if a["type"] == "action":
        return (f"**{a['nom']}** représente **{pct(a['poids'], 0)}** de votre portefeuille (repère : pas plus de "
                f"{pct(a['limite'], 0)} sur une seule action). Si cette entreprise a un problème, tout votre plan "
                "en souffre.")
    return (f"Le secteur **{a['nom']}** pèse **{pct(a['poids'], 0)}** via {', '.join(a['actions'])} (repère : pas plus "
            f"de {pct(a['limite'], 0)} sur un secteur). Ces actions ont tendance à baisser en même temps.")


def show_concentration(w: pd.Series) -> None:
    alerts = concentration(w)
    if alerts:
        st.warning("**⚠️ Alerte de concentration**\n\n" + "\n\n".join(f"- {concentration_text(a)}" for a in alerts)
                   + "\n\nPour réduire ce risque : retirez une action à l'étape **Actions**, ou choisissez la "
                   "stratégie **Simplicité**.", icon="🎯")
    else:
        st.success(f"Pas de concentration excessive : aucune action ne dépasse {pct(SINGLE_LIMIT, 0)} et aucun secteur "
                   f"{pct(SECTOR_LIMIT, 0)} du portefeuille.", icon="🎯")


def show_fee_impact(res: dict) -> None:
    c, h = ccy(), inv["horizon"]
    rn, rg = res["pj"].resume.loc[h], res["gross"].resume.loc[h]
    fi = fee_impact(rg["Médian"], rn["Médian"], rn["Total versé"])
    with st.container(border=True):
        st.markdown("##### 💸 Avant / après les frais (scénario médian)")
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
        st.markdown("#### 🧾 Résumé de décision")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Montant investi", money(rn["Total versé"], c),
                  help=f"{money(inv['initial'], c)} au départ + {money(inv['monthly'], c)} par mois pendant {h} ans")
        k2.metric("Stratégie proposée", strat_name(s.cle))
        k3.metric("Niveau de risque", risk_level(s.volatilite),
                  help=f"Variations estimées : {pct(s.volatilite)} par an ; pire baisse passée : {pct(rk['drawdown'])}")
        k4.metric("Frais estimés", money(rn["Frais payés (médian)"], c),
                  help="Achat, change et frais annuels sur toute la durée (scénario médian).")
        limits = ["Le passé (depuis 2015) ne garantit pas l'avenir : ce sont des scénarios, pas des promesses."]
        if len(sim):
            limits.append(f"{len(sim)} placement(s) en simulation : accès non confirmé auprès de votre banque.")
        if res["foreign"] > 0:
            limits.append(f"{pct(res['foreign'], 0)} de l'argent est en devise étrangère : risque de change.")
        limits.append("Impôts non simulés.")
        st.markdown("**Principales limites**\n" + "\n".join(f"- {x}" for x in limits))
    takeaway(results_takeaway(rn["Total versé"], rn["Médian"], rn["Pessimiste (10 %)"],
                              rn["Probabilité de finir sous le total versé"], h, c))
    show_concentration(w)
    show_fee_impact(res)
    st.markdown(f"**Pour comparer** : un placement sans risque à {pct(f['rf'], 2)} donnerait environ "
                f"**{money(safe, c)}** dans {h} ans, sans aucune baisse.")
    words("Rendement", "Risque", "Scénario")
    st.caption("Les détails ci-dessous s'ouvrent au besoin.")

    # 2. Détails, à ouvrir au besoin
    with st.expander("📊 Répartition de votre argent et nombre de parts"):
        c1, c2 = st.columns([1, 2])
        c1.plotly_chart(donut(w), width="stretch", config={"displayModeBar": False})
        if alloc is not None:
            c2.dataframe(pd.DataFrame({
                "Placement": [f"{m.asset(t).nom} ({t})" for t in alloc.index],
                "Poids": alloc["Poids cible"].map(pct).values,
                "Montant": alloc["Montant prévu"].map(lambda x: money(x, c)).values,
                "Prix d'une part": alloc["Prix d'un titre"].map(lambda x: money(x, c, 2)).values,
                "Nombre de parts": alloc["Nombre de titres"].values}), hide_index=True, width="stretch")
            rest = inv["initial"] - alloc["Coût des titres"].sum() - alloc["Frais d'achat"].sum()
            c2.caption(f"Nombre entier de parts, frais d'achat et de change déduits. Reste en liquidités : "
                       f"{money(rest, c)} (placé avec les prochains versements).")
            zero = [t for t in alloc.index if alloc.loc[t, "Nombre de titres"] == 0]
            if zero:
                c2.info(f"0 part pour {', '.join(zero)} : le montant prévu est inférieur au prix d'une part. Il sera "
                        "acheté avec vos prochains versements, ou en fractions de part si votre courtier le permet.",
                        icon="ℹ️")
    with st.expander("💸 Détail des frais et de la valeur estimée"):
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(f"Total versé en {h} ans", money(rn["Total versé"], c))
        k2.metric("Frais payés (médian)", money(rn["Frais payés (médian)"], c),
                  help=f"Entrée : {pct(f['achat'], 2)} d'achat + {pct(f['change'], 2)} de change sur "
                       f"{pct(res['foreign'], 0)} en devise étrangère = {pct(res['entry'], 2)} de chaque versement ; "
                       f"puis {pct(f['annuels'], 2)} par an.")
        k3.metric("Scénario médian", money(rn["Médian"], c), money(rn["Médian"] - rn["Total versé"], c))
        k4.metric("En pouvoir d'achat d'aujourd'hui", money(rn["Médian en pouvoir d'achat actuel"], c),
                  help=f"Inflation supposée : {pct(m.inflation)} par an.")
        st.caption(f"Frais d'achat : {money(f['achat'] * rn['Total versé'], c)} · Frais de change : "
                   f"{money(f['change'] * res['foreign'] * rn['Total versé'], c)} · Frais annuels (médian) : "
                   f"{money(rn['Frais payés (médian)'] - res['entry'] * rn['Total versé'], c)}")
    with st.expander("📈 Projections : deux méthodes côte à côte"):
        a1, a2 = st.columns(2)
        with a1:
            st.markdown("**Méthode 1 — loi normale**")
            st.plotly_chart(fan(pj, COLORS["violet2"], "", True), width="stretch")
            st.caption("**Limite** : suppose des mois indépendants et « bien sages » ; sous-estime les krachs.")
        with a2:
            if pb is not None:
                st.markdown("**Méthode 2 — rééchantillonnage historique**")
                st.plotly_chart(fan(pb, COLORS["cyan"], "", True), width="stretch")
                st.caption("**Limite** : ne contient que ce qui s'est déjà produit depuis 2015.")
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
        with st.expander("💱 Effet possible du change"):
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
    with st.expander("📉 Une année en hausse ou en baisse (exemples réels)"):
        sc = one_year_scenarios(res["r"], amt)
        st.dataframe(pd.DataFrame({
            "Scénario (observé sur l'historique)": sc.index,
            "Variation sur 12 mois": sc["Variation"].map(lambda v: pct(v, 1, True)).values,
            f"Sur {money(amt, c)}": sc["Gain ou perte"].map(lambda v: money(v, c)).values}),
            hide_index=True, width="stretch")
    with st.expander("🏷️ Accès réel aux placements" + (f" — {len(sim)} en simulation" if len(sim) else "")):
        if len(sim):
            st.warning(f"Pas confirmés comme achetables depuis votre situation : {', '.join(sim['Code'])}. "
                       "Vérifiez auprès de votre banque ou remplacez-les par un équivalent disponible.", icon="🧪")
        if len(check):
            st.info(f"Accès à vérifier auprès de votre intermédiaire : {', '.join(check['Code'])}.", icon="🔎")
        st.dataframe(at, hide_index=True, width="stretch")
    why(f"- **Méthode 1** : 2 000 avenirs tirés au hasard (loi normale) avec un rendement espéré de "
        f"**{pct(s.rendement_attendu)}** et une volatilité de **{pct(s.volatilite)}**.\n"
        "- **Méthode 2** : 2 000 avenirs construits en recollant des **blocs de 6 mois réels** de l'historique du "
        "portefeuille (krachs compris), recentrés sur le même rendement espéré.\n"
        "- Le rendement espéré est **volontairement modéré** : moitié historique sur 5 ans, moitié hypothèse de long "
        "terme par classe.\n"
        f"- Frais identiques à ceux des tests de stratégies : {pct(res['entry'], 2)} à chaque versement (achat + change) "
        f"et {pct(f['annuels'], 2)} par an. Inflation : {pct(m.inflation)} par an.",
        "❓ Comment ces chiffres sont-ils calculés ?")
    st.page_link("views/investor/method.py", label="Comment les calculs sont faits (sources, frais, hypothèses)",
                 icon="🔍")
    nav()


def step_risks() -> None:
    res = results_numbers()
    if res is None:
        nav(False)
        return
    c, p = ccy(), PROFILES[inv["profile"]]
    amount = max(inv["initial"], 1000 * scale() / 10)
    rk = risk_report(res["r"], amount)
    accepted = ACCEPTED_LOSS[inv["answers"]["perte"]] if "perte" in inv.get("answers", {}) else p.perte_max
    assistant(f"Vérifions que vous êtes à l'aise avec les **baisses possibles**. Ces chiffres sont ce qui serait "
              f"arrivé à ce portefeuille entre {rk['debut']:%Y} et {rk['fin']:%Y}, pour {money(amount, c)} investis "
              "(change compris).")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Mauvais mois (1 sur 20)", money(amount * rk["var_mois"], c), pct(rk["var_mois"]),
              delta_color="off", help="VaR 95 % sur 1 mois : 95 % des mois ont fait mieux.")
    k2.metric("Pire mois observé", money(amount * rk["pire_mois"], c), pct(rk["pire_mois"]),
              delta_color="off", help=f"{rk['date_pire_mois']:%d/%m/%Y}")
    k3.metric("Pire baisse depuis un sommet", money(rk["perte_drawdown"], c), pct(rk["drawdown"]), delta_color="off")
    k4.metric("Perte que vous acceptez", money(-amount * accepted, c), pct(-accepted), delta_color="off",
              help="Votre réponse à la question sur la perte acceptable.")
    if not rk["crises"].empty:
        cr = rk["crises"]
        st.dataframe(pd.DataFrame({"Crise": cr["Période"],
                                   "Période": [f"{a:%d/%m/%Y} – {b:%d/%m/%Y}" for a, b in zip(cr["Du"], cr["Au"])],
                                   "Variation": cr["Variation"].map(lambda v: pct(v, 1, True)),
                                   "Gain ou perte": cr["Gain ou perte"].map(lambda v: money(v, c))}),
                     hide_index=True, width="stretch")
    takeaway(risk_takeaway(rk["drawdown"], rk["perte_drawdown"], accepted, c))
    st.markdown(f"##### 📉 Et si votre portefeuille baissait ? (sur {money(amount, c)})")
    ds = drop_scenarios(amount, accepted=accepted)
    st.dataframe(pd.DataFrame({
        "Baisse du portefeuille": ds["Baisse"].map(lambda v: f"−{pct(v, 0)}").values,
        f"Perte en {c}": ds["Perte"].map(lambda v: money(v, c)).values,
        "Il vous resterait": ds["Valeur restante"].map(lambda v: money(v, c)).values,
        "Hausse nécessaire pour revenir": ds["Hausse nécessaire pour revenir"].map(lambda v: f"+{pct(v, 0)}").values,
        "Votre limite": ds["Au-delà de votre limite"].map(lambda b: "⚠️ au-delà" if b else "✅ dans la limite").values}),
        hide_index=True, width="stretch")
    over = ds[ds["Au-delà de votre limite"]]
    st.caption("Une baisse de 30 % demande ensuite une hausse de 43 % pour revenir au point de départ : c'est pour cela "
               "qu'il faut pouvoir attendre." + (f" Vous avez dit accepter jusqu'à {pct(accepted, 0)} : les lignes ⚠️ "
                                                  "dépassent cette limite." if len(over) else ""))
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
            inv["q"] = SCREENS.index("perte")
            go_to(1)
            st.rerun()
    q = f"Si votre placement perdait **{money(-rk['perte_drawdown'], c)}** pendant plusieurs mois, resteriez-vous investi ?"
    opts = ["oui", "non"]
    ans = st.radio(q, opts, index=opts.index(inv["comfort"]) if inv.get("comfort") in opts else None,
                   format_func=lambda x: "Oui, je reste investi" if x == "oui" else "Non, c'est trop pour moi")
    if ans:
        inv["comfort"] = ans
    if ans == "non":
        st.warning("Je vous conseille de réduire le risque :", icon="🧭")
        b1, b2 = st.columns(2)
        if res["s"].cle != "securite" and b1.button("Passer à la stratégie Sécurité"):
            inv["strategy"] = "securite"
            inv.pop("comfort", None)
            st.rerun()
        order = ["conservateur", "modere", "agressif"]
        i = order.index(inv["profile"])
        if i > 0 and b2.button(f"Choisir le profil {PROFILES[order[i - 1]].nom}"):
            inv.update(profile=order[i - 1], strategy=None, stocks=None)
            inv.pop("comfort", None)
            go_to(2)
            st.rerun()
    nav(ans is not None, help_blocked="Répondez à la question pour continuer.")


def step_news() -> None:
    m = market()
    if st.session_state.get("demo"):
        st.info("Mode démo : les cours sont fictifs, mais les actualités ci-dessous sont réelles.", icon="🧪")
    assistant("Avant de décider, jetez un œil à l'**actualité économique** et à celle de vos placements "
                "(source : Yahoo Finance). Une actualité ne doit pas faire changer un plan de long terme, mais elle "
                "aide à comprendre les mouvements de marché.")
    res = results_numbers()
    held = [] if res is None else [t for t in res["w"].index if not m.asset(t).synthetique]
    tabs = st.tabs(["Économie"] + (["Maroc"] if m.code == "MA" else []) + held[:8])
    with tabs[0]:
        show_news(news("economy", 10))
    i = 1
    if m.code == "MA":
        with tabs[1]:
            show_news(news("Morocco", 8))
        i = 2
    for t, tab in zip(held[:8], tabs[i:]):
        with tab:
            show_news(news(t, 6), f"https://finance.yahoo.com/quote/{t}/news/")
    nav()


def build_plan(res: dict) -> dict:
    m, p, c, f = market(), PROFILES[inv["profile"]], ccy(), res["f"]
    s, pj, pb, alloc, pr = res["s"], res["pj"], res["pb"], res["alloc"], res["pr"]
    rk = risk_report(res["r"], max(inv["initial"], 1))
    h = inv["horizon"]
    comfort_ok = inv.get("comfort") == "oui"
    if comfort_ok:
        decision = (f"Investir {money(inv['initial'], c)} selon la stratégie {NAMES[s.cle]}, puis "
                    f"{money(inv['monthly'], c)} par mois pendant {h} ans.")
    else:
        decision = "Reporter l'investissement : le niveau de risque ne vous convient pas. Réduisez le risque avant d'investir."
    allocation = []
    for t in res["w"].index:
        a = m.asset(t)
        allocation.append({"ticker": t, "nom": a.nom, "classe": CLASSES[a.classe], "poids": float(res["w"][t]),
                           "montant": float(inv["initial"] * res["w"][t]), "statut": status(t)[0],
                           "titres": int(alloc.loc[t, "Nombre de titres"]) if alloc is not None else 0})
    reliquat = (inv["initial"] - alloc["Coût des titres"].sum() - alloc["Frais d'achat"].sum()) if alloc is not None else 0.0
    sim = [x["ticker"] for x in allocation if x["statut"] == SIMULATION]
    rn = pj.resume.loc[h]
    sy = pr.synthese.loc[s.cle]
    choix = (f"Stratégie dominante sur {pr.n_fenetres} périodes testées : {NAMES[pr.recommandee]}" if pr.recommandee
             else f"Aucune stratégie ne domine sur {pr.n_fenetres} périodes testées : plusieurs options présentées")
    proj = [{"horizon": int(hh), "verse": float(r_["Total versé"]), "p10": float(r_["Pessimiste (10 %)"]),
             "p50": float(r_["Médian"]), "p90": float(r_["Optimiste (90 %)"])} for hh, r_ in pj.resume.iterrows()]
    fx_lines = [f"Change {src}/{c} : une baisse de 10 % du {src} réduirait le portefeuille d'environ "
                f"{pct(0.10 * share, 1)} ({pct(share, 0)} exposés)" for src, (share, _, _) in res["fx"].items()]
    risques = [f"Pire baisse historique de ce portefeuille : {pct(rk['drawdown'])} ({money(rk['perte_drawdown'], c)})",
               f"Un mois sur 20 fait pire que {pct(rk['var_mois'])}",
               f"Cas défavorable des tests (1 période sur 10) : {pct(sy['rendement_defavorable'])} par an",
               *fx_lines, *m.risques[:2], "Les rendements passés ne garantissent pas les rendements futurs."]
    if sim:
        risques.insert(0, f"Accès non confirmé (simulation) pour : {', '.join(sim)}")
    hyp = [f"Rendement espéré modéré : {pct(s.rendement_attendu)} par an ; volatilité : {pct(s.volatilite)}",
           f"{choix} (en tête {pct(sy['en_tete'], 0)} du temps, rendement médian {pct(sy['rendement_median'])})",
           f"Taux sans risque : {pct(f['rf'], 2)} ; inflation : {pct(m.inflation)}",
           f"Prix et cours de change Yahoo Finance au {res['d']['prix'].index[-1]:%d/%m/%Y}",
           "Impôts non simulés ; nombre entier de parts achetées"]
    if pb is not None:
        rb = pb.resume.loc[h]
        hyp.insert(1, f"À {h} ans, scénario défavorable : {money(rn['Pessimiste (10 %)'], c)} (loi normale) et "
                      f"{money(rb['Pessimiste (10 %)'], c)} (rééchantillonnage historique)")
    total = rn["Total versé"]
    resume = {"total_verse": float(total), "frais": float(rn["Frais payés (médian)"]),
              "defavorable": float(rn["Pessimiste (10 %)"]), "median": float(rn["Médian"]),
              "favorable": float(rn["Optimiste (90 %)"]), "sous_verse": float(rn["Probabilité de finir sous le total versé"]),
              "risques": [f"Une forte baisse est possible : jusqu'à {money(rk['perte_drawdown'], c)} sur "
                          f"{money(max(inv['initial'], 1), c)} dans le passé de ce portefeuille",
                          f"{pct(rn['Probabilité de finir sous le total versé'], 0)} de risque de finir sous le total "
                          f"versé après {h} ans",
                          (fx_lines[0] if fx_lines else "Les rendements passés ne garantissent pas l'avenir")]}
    fi = fee_impact(res["gross"].resume.loc[h, "Médian"], rn["Médian"], rn["Total versé"])
    resume["risques"].append(f"Les frais réduisent le résultat médian de {money(fi['ecart'], c)} "
                             f"({money(fi['sans_frais'], c)} sans frais, {money(fi['avec_frais'], c)} avec frais)")
    resume["risques"] += [concentration_text(a).replace("**", "") for a in concentration(res["w"])]
    return {
        "resume": resume, "demo": bool(st.session_state.get("demo")),
        "date": datetime.now().strftime("%d/%m/%Y %H:%M"), "investisseur": st.session_state.get("user_name", "Invité"),
        "marche": m.nom, "marche_code": m.code, "devise": c, "profil": p.nom, "profil_cle": p.cle,
        "score": float(inv.get("score", 0)), "profil_desc": p.description, "horizon": h,
        "initial": float(inv["initial"]), "mensuel": float(inv["monthly"]), "strategie": NAMES[s.cle],
        "strategie_cle": s.cle, "methode": METHODS[s.cle], "decision": decision, "recommandee": pr.recommandee,
        "options": list(pr.options), "simulation": sim,
        "poids": {t: float(v) for t, v in res["w"].items()}, "mu": s.rendement_attendu, "sigma": s.volatilite,
        "allocation": allocation, "reliquat": float(reliquat),
        "frais_num": {**{k: float(v) for k, v in f.items()}, "entree": float(res["entry"])},
        "perte_acceptee": float(ACCEPTED_LOSS[inv["answers"]["perte"]] if "perte" in inv.get("answers", {})
                                else p.perte_max),
        "inflation": m.inflation, "date_prix": f"{res['d']['prix'].index[-1]:%Y-%m-%d}",
        "frais": [f"Frais d'achat : {pct(f['achat'], 2)} de chaque versement",
                  f"Conversion de devise : {pct(f['change'], 2)} sur la part en devise étrangère ({pct(res['foreign'], 0)})",
                  f"Frais annuels : {pct(f['annuels'], 2)} par an",
                  f"Total estimé sur {h} ans (médian) : {money(rn['Frais payés (médian)'], c)} pour "
                  f"{money(rn['Total versé'], c)} versés"],
        "projection": proj,
        "risques": risques, "hypotheses": hyp,
        "suivi": [f"Verser {money(inv['monthly'], c)} chaque mois, selon la même répartition",
                  "Rééquilibrer une fois par an, ou dès qu'un placement s'écarte de plus de 5 points de sa part cible",
                  "Refaire le questionnaire de profil en cas de changement de situation (revenus, projet, âge)",
                  "Suivre le plan dans la page « Mon suivi »"],
    }


def step_decision() -> None:
    res = results_numbers()
    if res is None:
        return
    plan = build_plan(res)
    c, h, r = ccy(), inv["horizon"], plan["resume"]
    assistant("Voici votre plan **en une page**. Lisez-le, puis confirmez votre décision.")
    data_banner(res["d"])
    with st.container(border=True):
        st.markdown(f"#### 📄 Mon plan en une page — stratégie {strat_name(res['s'].cle)}, profil "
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
            col.metric(lab, money(v, c), money(v - r["total_verse"], c),
                       help="Écart avec la somme investie : gain (+) ou perte (−).")
        st.markdown("**Principaux risques**\n" + "\n".join(f"- {x}" for x in r["risques"]))
    ok = inv.get("comfort") == "oui"
    (st.success if ok else st.warning)(f"**Décision proposée :** {plan['decision']}", icon="✅" if ok else "⏸️")
    rec = res["pr"].recommandee
    if rec and res["s"].cle != rec:
        st.info(f"Vous avez choisi une stratégie différente de celle qui domine dans les tests ({strat_name(rec)}).")
    if plan["simulation"]:
        st.warning(f"Simulation : l'accès à {', '.join(plan['simulation'])} n'est pas confirmé. Vérifiez auprès de "
                   "votre intermédiaire avant d'investir.", icon="🧪")
    with st.expander("📋 Détails complets (risques, frais, hypothèses, suivi)"):
        c1, c2 = st.columns(2)
        c1.markdown("**Risques**\n" + "\n".join(f"- {x}" for x in plan["risques"]))
        c1.markdown("**Frais**\n" + "\n".join(f"- {x}" for x in plan["frais"]))
        c2.markdown("**Hypothèses**\n" + "\n".join(f"- {x}" for x in plan["hypotheses"]))
        c2.markdown("**Plan de suivi**\n" + "\n".join(f"- {x}" for x in plan["suivi"]))
    st.markdown("**Avant de confirmer**")
    checks = [st.checkbox("J'ai compris que je peux perdre une partie de l'argent investi."),
              st.checkbox("J'ai compris que les projections sont des scénarios, pas des promesses."),
              st.checkbox("J'ai compris qu'aucun ordre réel n'est passé : je dois investir auprès de ma banque ou de mon courtier.")]
    ready = all(checks)
    sheet = build_sheet(plan)
    b1, b2 = st.columns(2)
    b1.download_button("📄 Télécharger ma fiche (une page + détails)", sheet,
                       file_name=f"fiche_decision_{datetime.now():%Y%m%d}.html", mime="text/html",
                       width="stretch", disabled=not ready, type="primary")
    user = st.session_state.get("user")
    if user:
        if b2.button("💾 Enregistrer mon plan pour le suivi", width="stretch", disabled=not ready):
            acc.Accounts().save_plan(user, plan)
            st.success("Plan enregistré. Retrouvez-le dans « Mon suivi ».")
    else:
        b2.caption("Mode invité : créez un compte pour enregistrer et suivre votre plan.")
    if not ready:
        st.caption("Cochez les trois cases pour télécharger ou enregistrer la fiche.")
    st.caption("La fiche s'ouvre dans le navigateur ; « Imprimer → Enregistrer en PDF » pour un PDF.")
    st.divider()
    st.markdown("#### 🙋 Votre avis nous aide (1 minute, anonyme)")
    if inv.get("feedback_sent"):
        st.success("Merci pour votre avis !")
    else:
        with st.form("feedback"):
            note = st.select_slider("Le parcours était-il facile à comprendre ?", options=[1, 2, 3, 4, 5], value=4,
                                    format_func=lambda n: {1: "1 · Très difficile", 2: "2", 3: "3", 4: "4",
                                                           5: "5 · Très facile"}[n])
            hard = st.multiselect("Quels écrans étaient difficiles à comprendre ?", LABELS)
            comment = st.text_area("Une remarque ? (facultatif)", max_chars=1000)
            if st.form_submit_button("Envoyer mon avis"):
                save_feedback(note, hard, comment)
                inv["feedback_sent"] = True
                st.rerun()
    nav()


# --------------------------------------------------------------------------- #
# Affichage
# --------------------------------------------------------------------------- #
page_header("Mon parcours", "De votre profil à votre décision, une étape par écran.", "Investir")
demo_banner()
if st.session_state.pop("resumed", None):
    st.toast("Parcours repris là où vous l'aviez laissé.", icon="💾")
step = inv["step"]
if step >= 3 and not inv.get("profile"):
    go_to(1)
    step = 1
progress(step, LABELS)
[step_market, step_questions, step_profile, step_stocks, step_strategies, step_results, step_risks, step_news,
 step_decision][step]()

# Sauvegarde automatique (compte connecté) : le parcours peut être repris plus tard
user = st.session_state.get("user")
if user:
    snap = {k: v for k, v in inv.items() if k != "dk"}
    if snap != st.session_state.get("_saved_draft"):
        acc.Accounts().save_draft(user, snap)
        st.session_state["_saved_draft"] = dict(snap)
    c1, c2 = st.columns([3, 1])
    c1.caption("💾 Parcours sauvegardé automatiquement : vous pourrez le reprendre à votre prochaine connexion.")
    if c2.button("Recommencer à zéro", key="restart"):
        acc.Accounts().clear_draft(user)
        st.session_state["inv"] = {"step": 0, "reached": 0}
        for key_ in [k for k in st.session_state if str(k).startswith(("q_", "w_"))]:
            del st.session_state[key_]
        st.rerun()
else:
    st.caption("💾 En invité, le parcours n'est pas sauvegardé : créez un compte pour le reprendre plus tard.")
disclaimer()
