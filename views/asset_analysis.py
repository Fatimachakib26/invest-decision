"""Page — Actifs : fiche détaillée de chaque action."""
from datetime import timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.charts import (
    PLOTLY_CONFIG,
    base100_chart,
    base_figure,
    capm_chart,
    distribution_chart,
    drawdown_chart,
    grouped_bars,
)
from components.data_service import MarketBundle, render_data_alerts, source_text
from components.explain import explain
from components.formatting import num, pct
from components.kpi_cards import banner, card_title, empty_state
from components.metric import metric_row
from components.navbar import render_navbar
from components.state import get_market, get_params
from components.workspace import get_library
from config import ASSET_UNIVERSE
from core.analysis import cumulative_attribution
from core.capm import capm, descriptive_stats
from core.fundamentals import get_profile, sector_fr, with_price
from core.indicators import calculer_indicateurs
from core.portfolio import buy_and_hold_returns, risk_contributions
from core.returns import simple_returns

bundle: MarketBundle = get_market()
params = get_params()
render_navbar("Actifs", "Fiche détaillée de chaque action")
render_data_alerts(bundle)
if not bundle.ok:
    empty_state("Aucune donnée exploitable", "Cliquez sur Actualiser ou modifiez la sélection d'actifs.", "📡")
    st.stop()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def profile(t: str) -> dict:
    return get_profile(t)


assets = bundle.assets
focus = st.session_state.get("focus_asset", assets[0])
t = st.selectbox("Action étudiée", assets, index=assets.index(focus) if focus in assets else 0,
                 format_func=lambda x: f"{x} · {ASSET_UNIVERSE.get(x, x)}", key="asset_choice")
st.session_state["focus_asset"] = t
daily = simple_returns(bundle.clean.prices)
r_all = daily[t]
bench = daily[bundle.benchmark] if bundle.benchmark else None
prices = bundle.clean.prices[t]
SRC = source_text(bundle)
rf = params.risk_free_rate
cur = bundle.raw.currencies.get(t) or "devise inconnue"

tabs = st.tabs(["🏢 Profil", "📈 Prix et performance", "🛡️ Risque", "📑 Données fondamentales",
                "🧩 Rôle dans les portefeuilles", "🆚 Comparaison", "🧾 Qualité des données"])


def nd(v, fmt=lambda x: x):
    return "non disponible" if v is None or (isinstance(v, float) and np.isnan(v)) else fmt(v)


# ------------------------------------------------------------------ Profil
with st.spinner("Lecture des comptes…"):
    prof = with_price(profile(t), float(prices.iloc[-1]), bundle.raw.currencies.get(t))
billions = lambda v: f"{num(v / 1e9, 0 if abs(v) >= 1e12 else 1)} Md {prof.get('currency') or ''}".strip()
day = lambda x: f"{pd.Timestamp(x):%d/%m/%Y}"
with tabs[0]:
    c1, c2 = st.columns([1, 1.6], gap="medium")
    with c1, st.container(border=True):
        card_title(ASSET_UNIVERSE.get(t) or prof.get("longName") or t, t)
        rows = {"Secteur": sector_fr(prof.get("sector")), "Pays": nd(prof.get("country")),
                "Capitalisation": nd(prof.get("marketCap"), billions), "Devise de cotation": cur}
        if prof.get("fullTimeEmployees"):
            rows["Effectif"] = num(prof["fullTimeEmployees"], 0)
        st.dataframe(pd.Series(rows, name="Valeur").to_frame(), width="stretch")
    with c2, st.container(border=True):
        card_title("Activité")
        desc = prof.get("longBusinessSummary") or prof.get("industry")
        st.markdown((desc[:900] + ("…" if len(desc) > 900 else "")) if desc else "Description non disponible.")
        if prof.get("filing"):
            st.link_button(f"Lire le dernier rapport officiel ({day(prof['filing']['filed'])})", prof["filing"]["url"],
                           icon=":material/open_in_new:")
        st.caption(f"Source : {prof['_source']}")

# ------------------------------------------------------------------ Prix et performance
with tabs[1]:
    c1, c2, c3 = st.columns([3, 1.2, 1.2])
    per = c1.segmented_control("Période", ["1 mois", "6 mois", "1 an", "3 ans", "Depuis le début", "Personnalisée"],
                               default="1 an", required=True, key="asset_per")
    log_y = c2.toggle("Échelle logarithmique", key="asset_log")
    as_price = c3.toggle("Prix (sinon base 100)", key="asset_price")
    end = prices.index[-1]
    starts = {"1 mois": end - timedelta(days=31), "6 mois": end - timedelta(days=183), "1 an": end - timedelta(days=365),
              "3 ans": end - timedelta(days=3 * 365), "Depuis le début": prices.index[0]}
    if per == "Personnalisée":
        rng = st.date_input("Dates", (prices.index[0].date(), end.date()), format="DD/MM/YYYY", key="asset_rng")
        s0, s1 = (pd.Timestamp(rng[0]), pd.Timestamp(rng[1])) if len(rng) == 2 else (prices.index[0], end)
    else:
        s0, s1 = starts[per], end
    seg = prices.loc[s0:s1]
    with st.container(border=True):
        if as_price:
            card_title(f"Prix ajusté de {t} et moyennes mobiles", f"{seg.index[0]:%d/%m/%Y} – {seg.index[-1]:%d/%m/%Y} · {cur}")
            fig = base_figure("", 400)
            fig.add_trace(go.Scatter(x=seg.index, y=seg, name=t, line=dict(color="#E3C17A", width=2)))
            for w_, col in ((50, "#8CB8E8"), (200, "#9FB8AC")):
                ma = prices.rolling(w_).mean().loc[s0:s1]  # moyenne des w_ séances précédentes (aucune donnée future)
                fig.add_trace(go.Scatter(x=ma.index, y=ma, name=f"Moyenne mobile {w_} séances", line=dict(color=col, width=1.4, dash="dot")))
            fig.update_layout(hovermode="x unified", legend=dict(orientation="h", y=-0.12, yanchor="top", xanchor="left", x=0))
            if log_y:
                fig.update_yaxes(type="log")
        else:
            card_title(f"{t} contre {bundle.benchmark or 'l’indice'} (base 100)", f"{seg.index[0]:%d/%m/%Y} – {seg.index[-1]:%d/%m/%Y}")
            b = bundle.clean.prices[bundle.benchmark].loc[s0:s1] if bundle.benchmark else None
            fig = base100_chart(seg.to_frame(t), b, 400, log_y=log_y)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        perf = float(seg.iloc[-1] / seg.iloc[0] - 1)
        bperf = float(b.iloc[-1] / b.iloc[0] - 1) if (not as_price and b is not None) else None
        explain("Prix ajusté : dividendes et divisions d'actions intégrés. Les moyennes mobiles lissent le prix sur 50 et "
                "200 séances (lecture de tendance, sans valeur prédictive démontrée).",
                f"Sur la période : {t} {pct(perf, 1, signed=True)}" + (f" contre {pct(bperf, 1, signed=True)} pour "
                f"{bundle.benchmark}." if bperf is not None else "."))
    yearly = (1 + r_all).groupby(r_all.index.year).prod() - 1
    with st.container(border=True):
        card_title("Rendements annuels", "Années civiles (l'année en cours est partielle)")
        fig = base_figure("", 280)
        fig.add_trace(go.Bar(x=[str(y) for y in yearly.index], y=yearly.values,
                             marker_color=["#63D9A4" if v >= 0 else "#FF9277" for v in yearly.values],
                             text=[pct(v, 0) for v in yearly.values], textposition="outside",
                             hovertemplate="%{x} : %{y:.1%}<extra></extra>"))
        fig.update_traces(cliponaxis=False)
        fig.update_yaxes(tickformat=".0%")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

# ------------------------------------------------------------------ Risque
with tabs[2]:
    ind = calculer_indicateurs(r_all, bench, rf, 252, source=SRC, sujet=t, nom_benchmark=bundle.benchmark or "SPY")
    metric_row([dict(res=ind.get("volatilite"), key="a_vol", icon="🌊"), dict(res=ind.get("var95_hist"), key="a_var", icon="⚠️"),
                dict(res=ind.get("cvar95"), key="a_cvar", icon="🧨"), dict(res=ind.get("beta"), key="a_beta", icon="🔗")])
    c1, c2 = st.columns(2, gap="medium")
    with c1, st.container(border=True):
        card_title("Volatilité glissante (63 séances) et bêta glissant (126 séances)")
        vol = r_all.rolling(63).std() * np.sqrt(252)
        fig = base_figure("", 300)
        fig.add_trace(go.Scatter(x=vol.index, y=vol, name="Volatilité annualisée", line=dict(color="#E3C17A")))
        if bench is not None:
            beta = r_all.rolling(126).cov(bench) / bench.rolling(126).var()
            fig.add_trace(go.Scatter(x=beta.index, y=beta, name="Bêta (axe de droite)", yaxis="y2", line=dict(color="#8CB8E8")))
            fig.update_layout(yaxis2=dict(overlaying="y", side="right", showgrid=False, title="Bêta"))
        fig.update_yaxes(tickformat=".0%", selector=dict(anchor="x"))
        fig.update_layout(hovermode="x unified", legend=dict(orientation="h", y=-0.15, yanchor="top", xanchor="left", x=0))
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with c2, st.container(border=True):
        card_title("Drawdown")
        st.plotly_chart(drawdown_chart(r_all.to_frame(t), 300), width="stretch", config=PLOTLY_CONFIG)
    c1, c2 = st.columns(2, gap="medium")
    with c1, st.container(border=True):
        card_title("Distribution des rendements contre loi normale")
        st.plotly_chart(distribution_chart(r_all, ind["var95_hist"].valeur, ind["var95_param"].valeur, 320), width="stretch",
                        config=PLOTLY_CONFIG)
    with c2, st.container(border=True):
        if bench is not None:
            cp = capm(r_all, bench, rf)
            card_title(f"CAPM — {t} contre {bundle.benchmark}")
            st.plotly_chart(capm_chart(cp, t, bundle.benchmark, 320), width="stretch", config=PLOTLY_CONFIG)
    explain("La volatilité et le bêta varient dans le temps : une estimation unique (celle de Markowitz) les fige.",
            f"Volatilité glissante entre {pct(vol.min(), 0)} et {pct(vol.max(), 0)} ; excès de kurtosis "
            f"{num(ind['kurtosis'].valeur)} : les pertes extrêmes sont {'plus fréquentes' if ind['kurtosis'].valeur > 1 else 'proches de ce'} "
            "que prévoit la loi normale.")

# ------------------------------------------------------------------ Données fondamentales
with tabs[3]:
    end_of = f"au {day(prof['mostRecentQuarter'])}" if prof.get("mostRecentQuarter") else "date non disponible"
    ratio = lambda k, d=1: nd(prof.get(k), lambda v: pct(v, d))
    with st.container(border=True):
        card_title(f"Comptes : {ASSET_UNIVERSE.get(t, t)}", f"12 derniers mois, {end_of} · {prof['_source']} · Md = milliards")
        k = st.columns(4)
        k[0].metric("Chiffre d'affaires", nd(prof.get("revenue"), billions),
                    pct(prof["revenueGrowth"], 1, signed=True) + " sur un an" if prof.get("revenueGrowth") is not None else None)
        k[1].metric("Bénéfice net", nd(prof.get("netIncome"), billions))
        k[2].metric("Bénéfice par action", nd(prof.get("eps"), lambda v: f"{num(v, 2)} {prof.get('currency') or ''}"))
        k[3].metric("PER", nd(prof.get("trailingPE"), lambda v: num(v, 1)),
                    help="Cours ÷ bénéfice par action. À 20, l'action vaut 20 ans du bénéfice actuel.")
        k = st.columns(4)
        k[0].metric("Marge nette", ratio("profitMargins"), help="Bénéfice net ÷ chiffre d'affaires.")
        k[1].metric("Rentabilité", ratio("returnOnEquity"),
                    help="Bénéfice net ÷ moyenne des capitaux propres d'aujourd'hui et d'il y a un an.")
        k[2].metric("Rendement du dividende", ratio("dividendYield", 2), help="Dividendes de 12 mois ÷ cours.")
        k[3].metric("Capitalisation", nd(prof.get("marketCap"), billions), help="Cours × nombre d'actions.")
        st.caption(f"Cours utilisé : {num(float(prices.iloc[-1]), 2)} {cur}, clôture du {prices.index[-1]:%d/%m/%Y}. "
                   "« Non disponible » : la société ne publie pas ce chiffre, ou il n'a pas pu être vérifié.")
    if prof.get("annual"):
        years = pd.DataFrame(prof["annual"])
        with st.container(border=True):
            card_title("Les derniers exercices", "Chiffre d'affaires et bénéfice net, en milliards")
            fig = grouped_bars(pd.DataFrame({"Chiffre d'affaires": years["revenue"].astype(float) / 1e9,
                                             "Bénéfice net": years["netIncome"].astype(float) / 1e9})
                               .set_axis([day(x) for x in years["exercice"]]), 300, pct_axis=False,
                               colors=["#E3C17A", "#63D9A4"])
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    if prof.get("facts"):
        facts = pd.DataFrame(prof["facts"])[["chiffre", "valeur", "unite", "lien", "du", "au", "rapport", "publie", "ligne"]]
        facts["du"] = facts["du"].fillna("")                  # un solde a une date, pas une période
        with st.expander("Vérifier chaque chiffre dans son rapport officiel"):
            st.dataframe(facts, hide_index=True, width="stretch", column_config={
                "chiffre": "Chiffre", "du": "Du", "au": "Au", "valeur": st.column_config.NumberColumn("Valeur", format="localized"),
                "unite": "Unité", "ligne": "Ligne du rapport", "rapport": "Rapport", "publie": "Publié le",
                "lien": st.column_config.LinkColumn("Document", display_text="Ouvrir")})
            st.download_button("Télécharger (CSV)", facts.to_csv(index=False, sep=";").encode("utf-8-sig"),
                               f"comptes_{t}.csv", "text/csv", icon=":material/download:")
    explain("Ces comptes ne servent pas à l'optimisation de Markowitz, qui ne regarde que les rendements passés. Ils aident à "
            "comprendre pourquoi une action est chère ou agitée.",
            "12 derniers mois = dernier exercice + trimestres publiés depuis − mêmes trimestres de l'année précédente.")

# ------------------------------------------------------------------ Rôle dans les portefeuilles
with tabs[4]:
    library = get_library(params, bundle)
    test_r = daily[assets].loc[daily.index > pd.Timestamp(params.split_date)]
    cov = daily[assets].loc[:pd.Timestamp(params.split_date)].cov() * 252
    rows = []
    for n, e in library.items():
        if e.type == "reference" or t not in e.poids:
            continue
        w = e.weights.reindex(assets).fillna(0)
        contrib = cumulative_attribution(test_r, w).iloc[-1]
        total = float((1 + buy_and_hold_returns(test_r, w)).prod() - 1)
        rows.append({"Portefeuille": n, "Poids": w[t], "Contribution au rendement (test)": contrib[t],
                     "Part du rendement": contrib[t] / total if total else np.nan,
                     "Part du risque (estimation)": risk_contributions(w, cov).loc[t, "Part du risque"]})
    role = pd.DataFrame(rows).set_index("Portefeuille")
    with st.container(border=True):
        card_title(f"Rôle de {t} dans chaque portefeuille de la bibliothèque",
                   "Poids estimés jusqu'à la date de séparation · contribution mesurée sur la période de test")
        st.dataframe(role.map(lambda v: pct(v, 1)), width="stretch")
        corr = daily[assets].corr()[t].drop(t).sort_values()
        st.plotly_chart(grouped_bars(corr.to_frame("Corrélation avec " + t), 260, pct_axis=False, colors=["#E3C17A"]),
                        width="stretch", config=PLOTLY_CONFIG)
        if len(role):
            heavy = role["Poids"].idxmax()
            explain("Part du rendement : fraction du gain total du portefeuille due à cet actif. Part du risque : "
                    "fraction de la volatilité du portefeuille due à cet actif (décomposition d'Euler).",
                    f"{t} pèse le plus dans <b>{heavy}</b> ({pct(role.loc[heavy, 'Poids'], 0)} du capital, "
                    f"{pct(role.loc[heavy, 'Part du risque (estimation)'], 0)} du risque). Actif le moins corrélé à {t} : "
                    f"<b>{corr.index[0]}</b> ({num(corr.iloc[0])}).")

# ------------------------------------------------------------------ Comparaison
with tabs[5]:
    chosen = st.multiselect("Actions à comparer", assets, default=assets[:4], key="asset_cmp", placeholder="Choisir")
    show_bench = st.toggle("Afficher l'indice de référence", value=bundle.benchmark is not None,
                           disabled=bundle.benchmark is None, key="asset_cmp_b")
    with st.container(border=True):
        card_title("Performance comparée (base 100)", "Valeur de 100 investis au début de l'historique commun")
        if chosen:
            st.plotly_chart(base100_chart(bundle.prices[chosen], bundle.benchmark_prices if show_bench else None, 420, log_y=True),
                            width="stretch", config=PLOTLY_CONFIG)
        ds = descriptive_stats(daily[chosen or assets])
        st.dataframe(pd.DataFrame({"Rendement annualisé": ds.iloc[:, 0].map(pct), "Volatilité": ds.iloc[:, 1].map(pct),
                                   "Pire séance": ds["Pire séance"].map(pct), "Excès de kurtosis": ds["Excès de kurtosis"].map(num)}),
                     width="stretch")

# ------------------------------------------------------------------ Qualité des données
with tabs[6]:
    raw = bundle.raw
    q = bundle.clean.quality.loc[[t]] if t in bundle.clean.quality.index else None
    z = (r_all - r_all.mean()) / r_all.std()
    extremes = r_all[z.abs() > 5]
    with st.container(border=True):
        card_title(f"Qualité des données — {t}", f"Source : {raw.source.get(t, '?')} · devise {cur}")
        if q is not None:
            qq = q.copy()
            for c in ("Première date", "Dernière date"):
                qq[c] = pd.to_datetime(qq[c]).dt.strftime("%d/%m/%Y")
            st.dataframe(qq, width="stretch",
                         column_config={"% manquantes": st.column_config.NumberColumn(format="percent")})
        st.markdown(f"**Rendements extrêmes (au-delà de 5 écarts-types)** : {len(extremes)} séance(s)")
        if len(extremes):
            st.dataframe(pd.DataFrame({"Date": extremes.index.strftime("%d/%m/%Y"), "Rendement": extremes.map(lambda v: pct(v, 2)),
                                       "Écarts-types": z[extremes.index].map(lambda v: num(v, 1))}), hide_index=True, width="stretch")
        explain("Un rendement au-delà de 5 écarts-types n'arrive presque jamais avec une loi normale (une fois tous les "
                "millions d'années). Ici, ce sont de vrais événements (résultats trimestriels, krach), pas des erreurs : "
                "ils sont conservés.",
                f"{len(extremes)} séance(s) extrême(s) sur {num(len(r_all), 0)} pour {t}.")
    banner("Règles de nettoyage : prix ≤ 0 supprimés ; report de la dernière valeur limité à 3 séances (jours fériés) ; "
           "actif exclu au-delà de 10 % de valeurs manquantes ; seules les dates communes à tous les actifs sont "
           "conservées. Aucun report vers l'arrière : pas d'information future.", "info", "🧹")
