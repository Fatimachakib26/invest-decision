"""Mon plan : 8 questions, puis une seule page de résultat."""
from __future__ import annotations

from datetime import datetime

import streamlit as st

from components.account_forms import login_form, signup_form
from components.investor_ui import disclaimer, load_market, money, pct, sources_text
from components.plan_data import strategies
from components.simple_ui import (
    allocation,
    choices,
    growth_chart,
    hero,
    panel_title,
    scenarios_bar,
)
from components.theme import html
from core.investor import simple_plan as S
from core.investor.accounts import Accounts
from core.investor.decision import build_sheet
from core.investor.feedback import save_feedback
from core.investor.markets import MARKETS
from core.investor.planner import Planner
from core.investor.profile import LETTERS, ORDER

ss = st.session_state
inv = ss.setdefault("inv", {"step": 0, "reached": 0})
inv.setdefault("market", "MA")
inv.setdefault("currency", "MAD")
inv.setdefault("residence", "MA")
answers = inv.setdefault("answers", {})
user = ss.get("user")
N = len(S.SCREENS)


def go(screen: int) -> None:
    inv["ecran"] = max(0, min(screen, N))
    ss.pop("want_save", None)
    inv.pop("depart", None)


def save_draft() -> None:
    """Sauvegarde automatique : le questionnaire reprend au même endroit à la prochaine connexion."""
    if user and inv != ss.get("_saved_draft"):
        Accounts().save_draft(user, inv)
        ss["_saved_draft"] = dict(inv, answers=dict(answers))


def restart() -> None:
    keep = {k: inv[k] for k in ("market", "currency", "residence")}
    ss["inv"] = {"step": 0, "reached": 0, "ecran": 0, **keep}
    for k in [k for k in ss if str(k).startswith(("w_", "q_", "sit_"))]:
        del ss[k]
    ss.pop("want_save", None)
    if user:
        Accounts().clear_draft(user)


# --------------------------------------------------------------------------- questions
def question(i: int) -> None:
    key, title, helper, options = S.SCREENS[i]
    c = inv["currency"]
    with st.container(key="topline", horizontal=True, vertical_alignment="center"):
        if i:
            st.button("←", key="back", on_click=go, args=(i - 1,), help="Question précédente")
        st.progress((i + 1) / N, text=f"{i + 1} sur {N}")
    html(f'<h1 class="s-h1 sm">{title.replace("-", chr(0x2011))}</h1>' + (f'<p class="s-lead">{helper}</p>' if helper else ""))

    if key == "montants":
        k = 1 if c == "MAD" else 0.1
        a, b = st.columns(2)
        first = a.number_input(f"Pour commencer ({c})", 0.0, 1e9, float(inv.get("initial", 10_000 * k)), 1000.0 * k,
                               format="%.0f", key="w_s_initial")
        monthly = b.number_input(f"Puis chaque mois ({c})", 0.0, 1e8, float(inv.get("monthly", 500 * k)), 100.0 * k,
                                 format="%.0f", key="w_s_monthly", help="Mettez 0 si vous ne voulez pas verser chaque mois.")
        if st.button("Continuer", type="primary", width="stretch", disabled=first <= 0):
            inv.update(initial=first, monthly=monthly)
            go(i + 1)
            st.rerun()
        with st.expander("Je n'habite pas au Maroc"):
            pick = st.radio("Devise", ["MAD", "USD", "EUR"], horizontal=True, index=["MAD", "USD", "EUR"].index(c),
                            format_func={"MAD": "Dirham (Maroc)", "USD": "Dollar", "EUR": "Euro"}.get)
            if pick != c:
                abroad = pick != "MAD"
                inv.update(currency=pick, market="INT" if abroad else "MA", residence="AUTRE" if abroad else "MA", fees={})
                for w in ("initial", "monthly"):
                    inv.pop(w, None)
                    ss.pop(f"w_s_{w}", None)
                st.rerun()
    elif key == "duree":
        years = st.slider("Années", 1, 30, int(inv.get("horizon", 8)), key="w_s_years", label_visibility="collapsed")
        html(f'<p class="s-big">{years} an{"s" if years > 1 else ""}</p>')
        if st.button("Continuer", type="primary", width="stretch"):
            inv["horizon"] = int(years)
            go(i + 1)
            st.rerun()
    else:
        current = answers.get(key)
        if key == "compromis":
            options = S.loss_options(float(inv.get("initial", 0) or 0), c)
        pick = choices([f"{x} · {o}" for x, o in zip(LETTERS, options)], key, current)
        if pick is not None:
            answers[key] = pick
            go(i + 1)
            st.rerun()


# --------------------------------------------------------------------------- résultat
def store(plan: dict) -> None:
    acc, same = Accounts(), ("poids", "initial", "mensuel", "horizon", "devise")
    last = (acc.plans(ss["user"]) or [{}])[-1]
    known = all(last.get(k) == plan[k] for k in same)
    if not known:
        acc.save_plan(ss["user"], plan)
    acc.save_draft(ss["user"], inv)                       # « Mon plan » reste consultable à la prochaine visite
    ss.pop("want_save", None)
    ss["flash"] = "Ce plan est déjà enregistré." if known else "Plan enregistré."
    st.switch_page("views/investor/home.py")


def no_market(p: S.SimplePlan) -> None:
    c = inv["currency"]
    html('<h1 class="s-h1 sm">La bourse ne convient pas à ce projet.</h1>')
    drop = float(inv.get("initial", 0) or 0) * p.worst
    if p.worst > p.accepted:
        why = (f"Même le plan le plus prudent a déjà baissé de {pct(p.worst, 0)} "
               f'({money(drop, c)} sur {money(inv.get("initial", 0), c)}). Vous acceptez {pct(p.accepted, 0)}.')
    else:
        why = " ".join(x.detail for x in S.blocking(p.suit))
    html(f'<p class="s-lead">{why}</p>')
    with st.container(border=True):
        st.markdown("**À la place**\n\n- Un compte sur carnet : argent disponible, capital garanti.\n"
                    "- Un dépôt à terme : un peu plus rémunéré, argent bloqué quelques mois.\n\n"
                    "Comparez les taux auprès de votre banque.")
    a, b = st.columns(2)
    a.button("Changer mes réponses", type="primary", width="stretch", on_click=go, args=(0,))
    b.button("Revoir la baisse acceptée", width="stretch", on_click=go, args=([k for k, *_ in S.SCREENS].index("compromis"),))


def result() -> None:
    demo = bool(ss.get("demo"))
    d = load_market(inv["market"], inv["currency"])
    if d is None:
        st.button("Continuer avec des données fictives", on_click=lambda: ss.update(demo=True))
        return
    start = inv.get("depart")            # « moins de risque » demandé
    if not start:
        S.set_profile(inv)
    with st.spinner("Nous testons votre plan sur les dix dernières années…"):
        try:
            p = S.build(inv, d, strategies, demo, start)
        except ValueError as exc:
            st.error(f"Le plan n'a pas pu être calculé : {exc}")
            return
    if not p.ok:
        no_market(p)
        return
    c, years = inv["currency"], int(inv["horizon"])
    first, monthly = p.inv["initial"], p.inv["monthly"]
    r = p.res["pj"].resume.loc[years]
    paid, low, mid, high = r["Total versé"], r["Pessimiste (10 %)"], r["Médian"], r["Optimiste (90 %)"]
    if demo:
        html('<div class="s-tag">Données fictives</div>')
    loss, unit = first * p.worst, f'an{"s" if years > 1 else ""}'
    hero(f"Résultat · {p.inv['profil_detail']}", f"Votre profil\u00a0: {S.SHORT_PROFILE[p.investor]}",
         f'Placez <b>{money(first, c)}</b>' + (f', puis <b>{money(monthly, c)} par mois</b>' if monthly else "")
         + f', pendant <b>{years} {unit}</b>.'
         + (f' Gardez <b>{money(inv["initial"] - first, c)}</b> sur votre compte.' if p.share < 1 else ""),
         [("Le plus probable", money(mid, c), f"dans {years} {unit}, selon la simulation"),
          ("Vous aurez versé", money(paid, c), f"en {years} {unit}"),
          ("Si ça se passe mal", money(low, c), "1 cas sur 10 fait pire"),
          ("Pire baisse passée", "−" + pct(p.worst, 0), f'depuis {p.res["r"].index[0]:%Y}')])
    first_step = ("À faire d'abord : gardez 3 à 6 mois de dépenses de côté. Commencez ce plan seulement ensuite."
                  if inv["answers"]["capacite"] == 0 else "")
    for note in [first_step, *inv.get("limites", []), p.adapted]:
        if note:
            html(f'<div class="s-note">{note}</div>')

    m = MARKETS[inv["market"]]
    w = p.res["w"].sort_values(ascending=False)
    rows = [{"nom": S.SIMPLE_NAMES.get(t, m.asset(t).nom), "classe": m.asset(t).classe, "part": float(v),
             "montant": first * float(v)} for t, v in w.items()]
    with st.container(key="cols_growth"):
        left, right = st.columns([1.7, 1])
    with left.container(border=True, height="stretch"):
        panel_title("Évolution possible", f"Simulation sur {years} {unit}, frais déduits")
        growth_chart(p.res["pj"], years, c, "plan_growth", 340)
    with right.container(border=True, height="stretch"):
        panel_title("Où placer l'argent", "Part et montant de départ")
        allocation(rows, c)

    with st.container(key="cols_risk"):
        left, right = st.columns([1.25, 1])
    with left.container(border=True, height="stretch"):
        panel_title(f"Ce que vous pourriez avoir dans {years} {unit}")
        scenarios_bar(paid, low, mid, high, c)
    with right.container(border=True, height="stretch"):
        panel_title("Le risque à accepter")
        html(f'<p class="s-risk">Dans le pire moment depuis {p.res["r"].index[0]:%Y}, ce plan aurait baissé de '
             f'<b>{pct(p.worst, 0)}</b> : <span>{money(first, c)}</span> seraient devenus <b>{money(first - loss, c)}</b>. '
             'Une baisse plus forte reste possible.</p>')
        st.markdown("**Si cela arrivait, garderiez-vous votre\u00a0plan\u00a0?**")
        a, b = st.columns(2)
        yes = a.button("Oui, enregistrer mon plan", type="primary", width="stretch", key="yes")
        lower = ORDER.index(p.profile) > 0
        if b.button("Non, moins de risque", width="stretch", key="no", disabled=not lower,
                    help=None if lower else "C'est déjà la version la plus prudente."):
            inv["depart"] = ORDER[ORDER.index(p.profile) - 1]
            ss.pop("want_save", None)
            st.rerun()

    p.inv["comfort"] = "oui"
    engine = Planner(p.inv, demo, ss.get("user_name", "Invité"))
    plan = engine.build_plan(p.res)
    if yes and user:
        store(plan)
    if yes or ss.get("want_save"):
        ss["want_save"] = True
        with st.container(border=True, key="save_box"):
            st.markdown("**Un compte pour garder votre plan**")
            t_new, t_old = st.tabs(["Créer un compte", "J'ai déjà un compte"])
            with t_new:
                done = signup_form("plan", "Créer mon compte et enregistrer")
            with t_old:
                done = login_form("plan") or done
            if done:
                store(dict(plan, investisseur=ss.get("user_name", "")))

    with st.container(border=True):
        panel_title("Avant d'investir")
        st.markdown("\n".join(f"- {x}" for x in [*p.checks, "Cette plateforme ne passe aucun ordre : vous achetez "
                                                 "auprès de votre banque ou de votre courtier."]))
    with st.expander("Comprendre ces chiffres"):
        st.markdown(
            f"- **Votre profil** : {' · '.join(f'{n} réponse' + ('s' if n > 1 else '') + f' {x}' for x, n in p.inv['compte'].items())}. "
            "Une majorité de A donne Prudent, de B Équilibré, de C Dynamique ; à égalité, le plus prudent est retenu.\n"
            f"- **Frais comptés** : environ {money(r['Frais payés (médian)'], c)} sur {years} ans, déjà déduits.\n"
            f"- **Rendement supposé** : {pct(p.res['s'].rendement_attendu)} par an avant frais annuels. "
            "C'est une hypothèse, pas une promesse.\n"
            f"- **Risque de finir avec moins que la somme versée** : "
            f"{pct(r['Probabilité de finir sous le total versé'], 0)} selon la simulation.\n"
            f"- **Cours utilisés** : {sources_text(d, demo)}, jusqu'au {d['prix'].index[-1]:%d/%m/%Y}.")
        st.markdown("Ce profil est un repère, pas un conseil personnalisé. Pour comparer, essayez le "
                    "[simulateur de profil de l'AMMC](https://education.ammc.ma/outils-et-jeux/simulateurs/profil-dinvestisseur/), "
                    "l'autorité marocaine du marché des capitaux.")
        if st.button("Ouvrir l'analyse détaillée", icon=":material/tune:"):
            inv.update(step=4, reached=max(4, inv.get("reached", 0)))
            st.switch_page("views/investor/journey.py")
        rate = st.feedback("stars", key="rate_plan")
        if rate is not None and not ss.get("rated"):
            save_feedback(rate + 1, ["Résultat simple"], "")
            ss["rated"] = True
        st.caption("Ce résultat est-il clair ? Votre note est anonyme." if rate is None else "Merci.")
    with st.container(key="links_plan", horizontal=True):
        st.download_button("Télécharger la fiche", build_sheet(plan), file_name=f"plan_{datetime.now():%Y%m%d}.html",
                           mime="text/html", type="tertiary", icon=":material/download:")
        st.button("Modifier mes réponses", type="tertiary", on_click=go, args=(0,), icon=":material/edit:")
        st.button("Recommencer", type="tertiary", on_click=restart, icon=":material/restart_alt:")


screen = inv.get("ecran", N if S.complete(inv) else 0)
if screen >= N and not S.complete(inv):                     # réponse manquante : retour à la première
    done = {"montants": (inv.get("initial") or 0) > 0, "duree": bool(inv.get("horizon"))}
    screen = next(i for i, (k, *_) in enumerate(S.SCREENS) if not done.get(k, k in answers))
with st.container(key="narrow_plan" if screen < N else "wide_plan"):
    if screen < N:
        question(screen)
    else:
        result()
    save_draft()
    disclaimer()
