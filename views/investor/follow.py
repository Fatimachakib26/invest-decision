"""Mon suivi : retrouver ses plans, modifier ses versements, surveiller l'écart à l'allocation."""
from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import assistant, disclaimer, load_market, money, page_header, pct, takeaway
from components.market_charts import bar_ranking, price_chart
from config import COLORS
from core.investor.accounts import Accounts
from core.investor.decision import build_sheet
from core.investor.market_view import drawdown, portfolio_value
from core.investor.markets import MARKETS
from core.investor.notify import plan_alerts, send_email, smtp_config
from core.investor.plan_update import projection_for, recompute
from core.investor.selection import drift

page_header("Mes plans", "Plans enregistrés (simulations) : versements, écarts, alertes.", "Mon portefeuille")
user = st.session_state.get("user")
if not user:
    st.info("Le suivi est réservé aux comptes : en mode invité, rien n'est enregistré. Déconnectez-vous puis "
              "créez un compte gratuit.")
    st.stop()
accounts = Accounts()
plans = accounts.plans(user)
if not plans:
    st.info("Aucun plan enregistré. Terminez « Construire mon plan » puis cliquez sur « Enregistrer mon plan ».")
    st.page_link("views/investor/journey.py", label="Aller à mon parcours", icon="🧭")
    st.stop()

idx = st.selectbox("Plan", range(len(plans)), index=len(plans) - 1,
                   format_func=lambda i: f"{plans[i]['enregistre_le'][:10]} · {plans[i]['strategie']} · "
                                         f"{money(plans[i]['initial'], plans[i]['devise'])}")
plan = plans[idx]
c = plan["devise"]
if plan.get("versions"):
    st.caption(f"Version {plan.get('version', len(plan['versions']) + 1)} du plan · "
               f"{len(plan['versions'])} version(s) précédente(s) conservée(s).")
k1, k2, k3, k4 = st.columns(4)
k1.metric("Profil", plan["profil"])
k2.metric("Stratégie", plan["strategie"])
k3.metric("Montant initial", money(plan["initial"], c))
k4.metric("Horizon", f"{plan['horizon']} ans")

# 1. Versements
st.subheader("1. Mes versements")
c1, c2 = st.columns([1, 2])
new_monthly = c1.number_input(f"Versement mensuel ({c})", 0.0,
                              value=float(plan["mensuel"]), step=100.0, format="%.0f")
new_h = c1.number_input("Horizon (années)", 1, 40, int(plan["horizon"]))
# Mêmes frais d'entrée que le parcours (achat + change sur la part étrangère)
pj = projection_for(plan, new_monthly, int(new_h))
old = projection_for(plan, plan["mensuel"], int(new_h))
r_new, r_old = pj.resume.loc[int(new_h)], old.resume.loc[int(new_h)]
c2.metric(f"Valeur médiane dans {new_h} ans", money(r_new["Médian"], c),
          money(r_new["Médian"] - r_old["Médian"], c) if new_monthly != plan["mensuel"] else None)
c2.caption(f"Scénarios : défavorable {money(r_new['Pessimiste (10 %)'], c)} · favorable "
           f"{money(r_new['Optimiste (90 %)'], c)}, pour {money(r_new['Total versé'], c)} versés. Ce ne sont pas des promesses.")
if (new_monthly != plan["mensuel"] or new_h != plan["horizon"]) and c1.button("Enregistrer la modification", type="primary"):
    accounts.replace_plan(user, idx, recompute(plan, float(new_monthly), int(new_h)))
    st.success("Plan recalculé (projections, synthèse et fiche). L'ancienne version est conservée.")
    st.rerun()

# 2. Écart à l'allocation
st.subheader("2. Performance et répartition")
d = load_market(plan["marche_code"], c)
if d is None:
    st.stop()
prices = d["prix"]
w = pd.Series(plan["poids"])
w = w[w.index.isin(prices.columns)]
w = w / w.sum()
saved = pd.Timestamp(plan.get("date_prix", plan["enregistre_le"][:10]))
ref = st.date_input("Date d'achat (modifiable pour simuler un achat plus ancien)",
                    value=min(saved.date(), date.today()), min_value=prices.index[0].date(), max_value=date.today(),
                    format="DD/MM/YYYY")
since = prices.loc[pd.Timestamp(ref):]
if len(since) < 2:
    st.info("Pas encore assez de séances depuis l'achat : le suivi s'affichera dès les prochaines cotations. "
            "Choisissez une date plus ancienne pour voir une simulation.")
else:
    dr = drift(w, since)
    growth = float((since[w.index].iloc[-1] / since[w.index].iloc[0] * w).sum())
    value_now = plan["initial"] * growth
    m1, m2, m3 = st.columns(3)
    m1.metric("Valeur estimée de l'investissement initial", money(value_now, c),
              pct(growth - 1, 1, True))
    m2.metric("Écart maximal", pct(dr["Écart"].abs().max(), 1))
    m3.metric("Depuis", f"{since.index[0]:%d/%m/%Y}")
    # Analyse du portefeuille : valeur, baisse depuis le sommet, contribution de chaque placement
    v = portfolio_value(plan["poids"], prices, since.index[0], plan["initial"])
    st.plotly_chart(price_chart(v.to_frame("PF"), v.index[0], {"PF": "Mon portefeuille"}, c, "Prix", (), True, 380),
                    width="stretch", key="pf_value")
    contrib = (since[w.index].iloc[-1] / since[w.index].iloc[0] - 1) * w
    mk = MARKETS[plan["marche_code"]]
    a1, a2 = st.columns([1.3, 1])
    with a1:
        st.markdown("**Contribution de chaque placement** (points de performance)")
        st.plotly_chart(bar_ranking(contrib, {t: mk.asset(t).nom for t in contrib.index if t in mk.tickers},
                                    height=60 + 34 * len(contrib)), width="stretch",
                        config={"displayModeBar": False}, key="pf_contrib")
    with a2:
        best, worst = contrib.idxmax(), contrib.idxmin()
        takeaway(f"Depuis le {since.index[0]:%d/%m/%Y}, {mk.asset(best).nom} a le plus apporté "
                 f"({pct(contrib[best], 1, True)}) et {mk.asset(worst).nom} le moins ({pct(contrib[worst], 1, True)}). "
                 f"Pire baisse du portefeuille sur la période : {pct(float(drawdown(v).min()), 1)}.")
    st.markdown("**Répartition choisie et actuelle**")
    fig = go.Figure([go.Bar(name="Choisi", x=dr.index, y=dr["Poids choisi"], marker_color=COLORS["violet2"]),
                     go.Bar(name="Actuel", x=dr.index, y=dr["Poids actuel"], marker_color=COLORS["cyan"])])
    fig.update_layout(barmode="group", height=320, yaxis_tickformat=".0%")
    st.plotly_chart(fig, width="stretch")
    big = dr[dr["Écart"].abs() > 0.05]
    if big.empty:
        assistant("✅ Votre portefeuille reste proche de l'allocation choisie (aucun écart de plus de 5 points). "
                    "Rien à faire : continuez vos versements.")
    else:
        trades = pd.DataFrame({
            "Placement": dr.index,
            "Écart": dr["Écart"].map(lambda v: pct(v, 1, True)).values,
            "À acheter (+) ou vendre (−)": ((dr["Poids choisi"] - dr["Poids actuel"]) * value_now)
            .map(lambda v: money(v, c)).values})
        assistant(f"⚠️ {', '.join(big.index)} s'écarte(nt) de plus de 5 points de la part choisie : il est temps de "
                    "**rééquilibrer**. Le plus simple : orienter vos prochains versements vers les placements en retard, "
                    "ou acheter et vendre les montants ci-dessous.")
        st.dataframe(trades, hide_index=True, width="stretch")

# 3. Alertes par e-mail
st.subheader("3. Me prévenir par e-mail")
cfg = smtp_config()
settings = accounts.alert_settings(user)
mk = MARKETS[plan["marche_code"]]
now_alerts = plan_alerts(plan, prices, {t: mk.asset(t).nom for t in plan["poids"] if t in mk.tickers})
if now_alerts:
    st.warning("**Alertes actives sur ce plan :**\n\n" + "\n\n".join(f"- **{a['titre']}** — {a['texte']}"
                                                                     for a in now_alerts), icon="🔔")
else:
    st.success("Aucune alerte active sur ce plan en ce moment.", icon="🔔")
with st.form("alertes"):
    email = st.text_input("Adresse e-mail", value=settings.get("email", ""), placeholder="vous@exemple.com")
    on = st.toggle("M'envoyer un e-mail dès qu'une nouvelle alerte apparaît", value=settings.get("actif", False))
    if st.form_submit_button("Enregistrer", type="primary"):
        errs = accounts.set_alerts(user, email, on)
        for e in errs:
            st.error(e)
        if not errs:
            st.success("Réglage enregistré." + (" Vous recevrez un e-mail à chaque nouvelle alerte (rééquilibrage, "
                                                "perte au-delà de votre limite, concentration)." if on else ""))
st.caption("Alertes surveillées : écart de plus de 5 points à la répartition choisie, perte au-delà de la limite "
           "que vous avez acceptée, action de plus de 10 % ou secteur de plus de 20 %. Chaque alerte n'est envoyée "
           "qu'une fois tant qu'elle reste active.")
if cfg is None:
    st.info("L'envoi d'e-mails n'est pas encore configuré sur cet ordinateur (serveur SMTP). Les réglages sont "
            "enregistrés et serviront dès que ce sera fait — voir le README, section « Alertes par e-mail ».",
            icon="✉️")
elif settings.get("email") and st.button("Envoyer un e-mail de test"):
    try:
        send_email(settings["email"], "[QuantInvest Pro] E-mail de test", "Les alertes par e-mail fonctionnent.\n")
        st.success(f"E-mail de test envoyé à {settings['email']}.")
    except Exception as exc:
        st.error(f"Envoi impossible : {exc}")

st.subheader("4. Ma fiche")
b1, b2 = st.columns(2)
b1.download_button("📄 Télécharger la fiche de décision", build_sheet(plan),
                   file_name=f"fiche_{plan['enregistre_le'][:10]}.html", mime="text/html", width="stretch")
with b2.popover("🗑️ Supprimer ce plan", width="stretch"):
    st.write("La suppression est définitive.")
    if st.button("Confirmer la suppression", type="primary"):
        accounts.delete_plan(user, idx)
        st.rerun()
disclaimer()
