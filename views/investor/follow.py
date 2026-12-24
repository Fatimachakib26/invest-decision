"""Mes plans : changer un versement ou une durée ; le rendement depuis l'achat est replié."""
from __future__ import annotations

import html as h
from datetime import date

import pandas as pd
import streamlit as st

from components.investor_ui import disclaimer, load_market, money, page_header, pct, plan_names
from components.simple_ui import (
    big_number,
    figures,
    money_line,
    panel_title,
    ranking,
    text,
    word,
)
from components.theme import html
from core.investor.accounts import Accounts
from core.investor.decision import build_sheet
from core.investor.market_view import drawdown, portfolio_value
from core.investor.markets import MARKETS
from core.investor.notify import plan_alerts
from core.investor.plan_update import projection_for, recompute
from core.investor.selection import drift
from core.investor.simple_plan import SIMPLE_NAMES

page_header("Mes plans", "Changez un versement ou une durée : votre rendement se recalcule.")
user = st.session_state.get("user")
if not user:
    st.info("Créez un compte pour enregistrer et suivre un plan.")
    st.page_link("views/investor/account.py", label="Créer un compte", icon=":material/person:")
    st.stop()
accounts = Accounts()
plans = accounts.plans(user)
if not plans:
    st.info("Vous n'avez pas encore de plan.")
    st.page_link("views/investor/plan.py", label="Faire mon plan", icon=":material/flag:")
    st.stop()

wanted = next((i for i, p in enumerate(plans) if p["id"] == st.session_state.get("follow_id")), len(plans) - 1)
names = list(plan_names(plans).values())
idx = wanted if len(plans) == 1 else st.selectbox(
    "Plan", range(len(plans)), index=wanted,
    format_func=names.__getitem__)
plan = plans[idx]
st.session_state["follow_id"] = plan["id"]
c = plan["devise"]

# 1. Versements et durée
c1, c2 = st.columns([1, 1.5], gap="large", vertical_alignment="center")
with c1.container(border=True):
    new_monthly = st.number_input(f"Chaque mois ({c})", 0.0, value=float(plan["mensuel"]), step=100.0, format="%.0f")
    new_h = st.number_input("Années", 1, 40, int(plan["horizon"]))
    changed = new_monthly != plan["mensuel"] or new_h != plan["horizon"]
    if st.button("Enregistrer", type="primary", width="stretch", disabled=not changed,
                 help=None if changed else "Changez d'abord un chiffre."):
        accounts.replace_plan(user, plan["id"], recompute(plan, float(new_monthly), int(new_h)))
        st.session_state["follow_saved"] = True
        st.rerun()
if st.session_state.pop("follow_saved", False):
    st.toast("Plan enregistré. L'ancienne version est conservée.", icon=":material/check:")
# Mêmes frais d'entrée que le parcours (achat + change sur la part étrangère)
r_new = projection_for(plan, new_monthly, int(new_h)).resume.loc[int(new_h)]
with c2:
    gain = r_new["Médian"] - r_new["Total versé"]
    big_number(f"Dans {int(new_h)} an{'s' if new_h > 1 else ''}, vous pourriez avoir", money(r_new["Médian"], c),
               f"avec {money(plan['initial'], c)} au départ, soit {money(r_new['Total versé'], c)} investis en tout.")
    figures([("Gain", money(gain, c), "frais déjà retirés"),
             ("Rendement (ROI)", pct(gain / r_new["Total versé"], 0, True), f"en {int(new_h)} an{'s' if new_h > 1 else ''}"),
             ("Risque", f"{money(r_new['Pessimiste (10 %)'], c)}", "si ça se passe mal")])
d = load_market(plan["marche_code"], c)
if d is None:
    st.stop()
prices = d["prix"]
mk = MARKETS[plan["marche_code"]]
for a in plan_alerts(plan, prices, {t: SIMPLE_NAMES.get(t, mk.asset(t).nom) for t in plan["poids"] if t in {x.ticker for x in mk.assets}}):
    st.warning(f"**{a['titre']}** : {a['texte']}", icon=":material/notifications:")


@st.fragment
def performance() -> None:
    """2. Valeur depuis l'achat, ce qui a fait le rendement, et écart avec la répartition choisie."""
    known = {x.ticker for x in mk.assets}
    label = lambda t: SIMPLE_NAMES.get(t, mk.asset(t).nom if t in known else t)
    w = pd.Series(plan["poids"])
    w = w[w.index.isin(prices.columns)]
    w = w / w.sum()
    saved = pd.Timestamp(plan.get("date_prix", plan["enregistre_le"][:10]))
    ref = st.date_input("Compter depuis le", value=min(saved.date(), date.today()), min_value=prices.index[0].date(),
                        max_value=date.today(), format="DD/MM/YYYY",
                        help="Choisissez une date plus ancienne pour voir ce que ce plan aurait donné.")
    since = prices.loc[pd.Timestamp(ref):]
    if len(since) < 2:
        st.info("Votre plan est tout récent : son rendement s'affichera dès le prochain jour de bourse. Pour voir un exemple, "
                "choisissez une date plus ancienne.")
        return
    dr = drift(w, since)
    v = portfolio_value(plan["poids"], prices, since.index[0], plan["initial"])
    value_now = float(v.iloc[-1])
    figures([("Capital investi", money(plan["initial"], c), f"le {since.index[0]:%d/%m/%Y}"),
             ("Gain", money(value_now - plan["initial"], c), f"valeur : {money(value_now, c)}"),
             ("Rendement (ROI)", pct(value_now / plan["initial"] - 1, 1, True), "frais non comptés"),
             ("Pire baisse", pct(float(drawdown(v).min()), 1), "sur la période")])
    money_line({"Mon plan": v}, c, "pf_value", height=280, amount=float(plan["initial"]))
    contrib = (since[w.index].iloc[-1] / since[w.index].iloc[0] - 1) * w * plan["initial"]
    panel_title("Qui a fait gagner ou perdre ?")
    html(ranking({label(t): x for t, x in contrib.sort_values(ascending=False).items()}, lambda x: money(x, c)))
    big = dr[dr["Écart"].abs() > 0.05]
    panel_title("Faut-il rééquilibrer ?")
    if big.empty:
        text(f"Non. Chaque placement garde à peu près la place prévue. Le {word('Rééquilibrage', 'rééquilibrage')} sert "
             "quand l'un d'eux s'éloigne de plus de 5 points.")
        return
    late = [label(t) for t in dr.index if dr.at[t, "Écart"] < 0]
    text(f"Oui : {h.escape(', '.join(label(t) for t in big.index))} {'a' if len(big) == 1 else 'ont'} quitté la place prévue. "
         f"Le plus simple : mettez vos prochains versements sur {h.escape(', '.join(late))}, sans rien vendre.")
    st.dataframe(pd.DataFrame({"Placement": [label(t) for t in dr.index], "Prévu": dr["Poids choisi"].map(lambda x: pct(x, 0)).values,
                               "Aujourd'hui": dr["Poids actuel"].map(lambda x: pct(x, 0)).values,
                               "À acheter (+) ou vendre (−)": ((dr["Poids choisi"] - dr["Poids actuel"]) * value_now)
                               .map(lambda x: money(x, c)).values}), hide_index=True, width="stretch")


with st.expander("Rendement depuis l'achat", icon=":material/monitoring:"):
    st.caption(f"Plan du {names[idx].split(' · ')[0].removeprefix('Plan du ')}, profil {plan['profil']}"
               + (f" · {len(plan['versions'])} ancienne(s) version(s) conservée(s)" if plan.get("versions") else ""))
    performance()
with st.container(key="links_follow", horizontal=True):
    st.download_button("Télécharger la fiche", build_sheet(plan), file_name=f"fiche_{plan['enregistre_le'][:10]}.html",
                       mime="text/html", type="tertiary", icon=":material/download:")
    st.page_link("views/investor/account.py", label="Me prévenir par e-mail", icon=":material/notifications:")
    with st.popover("Supprimer ce plan", type="tertiary", icon=":material/delete:"):
        st.write("La suppression est définitive.")
        if st.button("Supprimer définitivement", type="primary"):
            accounts.delete_plan(user, plan["id"])
            st.rerun()
disclaimer()
