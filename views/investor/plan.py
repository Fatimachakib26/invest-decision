"""Mon plan : 4 questions, puis une seule page de résultat."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from components.account_forms import login_form, signup_form
from components.investor_ui import disclaimer, load_market, money, pct, prefetch_market, sources_text
from components.plan_data import strategies
from components.simple_ui import (
    allocation,
    big_number,
    choices,
    figures,
    loading,
    outcomes,
    panel_title,
    profile_scale,
    text,
    title,
    word,
    yearly,
)
from components.theme import html
from core.investor import simple_plan as S
from core.investor.accounts import Accounts
from core.investor.decision import build_sheet
from core.investor.feedback import save_feedback
from core.investor.markets import MARKETS
from core.investor.planner import Planner
from core.investor.profile import ORDER
from core.investor.projection import annual_rate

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
def leave_questions() -> None:
    st.session_state["quit_plan"] = True


def question(i: int) -> None:
    key, ask, helper, options = S.SCREENS[i]
    c = inv["currency"]
    if not ss.get("demo"):
        prefetch_market(inv["market"], c)                 # les cours arrivent pendant que la personne répond
    with st.container(key="topline", horizontal=True, vertical_alignment="center"):
        if i:
            st.button("", icon=":material/arrow_back:", key="back", on_click=go, args=(i - 1,), help="Question précédente")
        st.progress((i + 1) / N, text=f"{i + 1} sur {N}")
        st.button("", icon=":material/close:", key="quit", on_click=leave_questions, help="Quitter")
    title(ask.replace("-", chr(0x2011)), helper)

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
        shown = st.empty()
        years = st.slider("Années", 1, 30, int(inv.get("horizon", 8)), key="w_s_years", label_visibility="collapsed")
        with shown:
            html(f'<div class="s-big">{years}<small>an{"s" if years > 1 else ""}</small></div>')
        if st.button("Continuer", type="primary", width="stretch"):
            inv["horizon"] = int(years)
            go(i + 1)
            st.rerun()
    else:
        pick = choices(S.answer_cards(key, float(inv.get("initial", 0) or 0), c), key, answers.get(key))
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
    drop = float(inv.get("initial", 0) or 0) * p.worst
    if p.worst > p.accepted:
        why = (f"Même le plan le plus prudent a déjà baissé de {pct(p.worst, 0)} "
               f'({money(drop, c)} sur {money(inv.get("initial", 0), c)}). Vous acceptez {pct(p.accepted, 0)}.')
    else:
        why = " ".join(x.detail for x in S.blocking(p.suit))
    title("La bourse ne convient pas à ce projet.", why)
    with st.container(border=True):
        st.markdown("**À la place, demandez à votre banque**\n\n- Un compte sur carnet : vous reprenez l'argent quand vous voulez, "
                    "il ne baisse pas.\n- Un dépôt à terme : il rapporte un peu plus, mais l'argent est bloqué quelques mois.")
    a, b = st.columns(2)
    a.button("Changer mes réponses", type="primary", width="stretch", on_click=go, args=(0,))
    b.button("Revoir la baisse acceptée", width="stretch", on_click=go, args=([k for k, *_ in S.SCREENS].index("compromis"),))


def decision(p: S.SimplePlan) -> bool:
    """La seule question de l'écran : garder ce plan ? Vrai si la réponse est oui."""
    c, first = inv["currency"], p.inv["initial"]
    since = f'{p.res["r"].index[0]:%Y}'
    panel_title("Et si la bourse baisse ?")
    html(f'<div class="m-fall"><span>{money(first, c)}</span><i></i><b>{money(first * (1 - p.worst), c)}</b></div>'
         f'<p class="m-drop-s">C\'est le pire moment de ce plan depuis {since} : une baisse de {pct(p.worst, 0)}. '
         'Elle peut durer des mois, et une baisse plus forte reste possible.</p>')
    html('<p class="m-ask">Si cela arrivait, garderiez-vous ce plan ?</p>')
    yes = st.button("Oui, enregistrer mon plan", type="primary", width="stretch", key="yes")
    lower = ORDER.index(p.profile) > 0
    if st.button("Non, moins de risque", width="stretch", key="no", disabled=not lower,
                 help=None if lower else "C'est déjà la version la plus prudente."):
        inv["depart"] = ORDER[ORDER.index(p.profile) - 1]
        ss.pop("want_save", None)
        st.rerun()
    return yes


def details(p: S.SimplePlan, plan: dict, d: dict, demo: bool) -> None:
    """Tout ce qui n'est pas nécessaire pour décider."""
    c, years = inv["currency"], int(inv["horizon"])
    unit = "an" if years == 1 else "ans"
    r = p.res["pj"].resume.loc[years]
    with st.expander("Année par année", icon=":material/bar_chart:"):
        html(yearly(p.res["pj"], years, c))
        text("Chaque colonne montre votre argent à la fin d'une année, si ça se passe normalement. La partie dorée grandit de plus en "
             f"plus vite : ce sont les {word('Intérêts composés', 'intérêts composés')}. En vrai, il y aura des années de baisse.")
    with st.expander("Comment acheter ces placements ?", icon=":material/shopping_bag:"):
        m = MARKETS[inv["market"]]
        text("L'application n'achète rien à votre place. Montrez cette liste à votre banque ou à votre "
             f"{word('Courtier', 'courtier')} et demandez : « Pouvez-vous m'acheter ces placements, ou des équivalents ? »")
        st.dataframe(pd.DataFrame([{"Placement": S.SIMPLE_NAMES.get(t, m.asset(t).nom),
                                    "Nom exact": "Fonds monétaire en dirhams" if m.asset(t).synthetique else m.asset(t).nom,
                                    "Code": "—" if m.asset(t).synthetique else t, "Montant": money(p.inv["initial"] * v, c)}
                                   for t, v in p.res["w"].sort_values(ascending=False).items()]), hide_index=True, width="stretch")
        st.markdown("\n".join(f"- {x}" for x in p.checks))
    with st.expander("D'où viennent ces chiffres ?", icon=":material/help:"):
        lost = r["Probabilité de finir sous le total versé"]
        st.markdown(
            f"- **Le calcul** : nous inventons 2 000 avenirs possibles à partir des prix passés, puis nous regardons "
            "ceux qui reviennent le plus souvent. C'est une estimation, pas une promesse.\n"
            f"- **Le rendement supposé** : {pct(p.res['s'].rendement_attendu)} par an avant les frais. Il est choisi prudent, "
            "à mi-chemin entre les 5 dernières années et la moyenne de long terme.\n"
            f"- **Les frais** : environ {money(r['Frais payés (médian)'], c)} en {years} {unit}, déjà retirés du résultat.\n"
            f"- **Le risque de perte** (finir avec moins que votre capital investi) : "
            + ("moins de 1 cas sur 100.\n" if lost < .01 else f"{round(lost * 100)} cas sur 100.\n")
            + "- **Votre profil** : une baisse acceptée de 10 % donne Prudent, 20 % Équilibré, 35 % Dynamique. Une durée de 5 ans "
            "ou moins, ou pas d'épargne de précaution, le rend un cran plus prudent.\n"
            f"- **Les prix utilisés** : {sources_text(d, demo)}, jusqu'au {d['prix'].index[-1]:%d/%m/%Y}.")
        st.markdown("Ce profil est un repère, pas un conseil personnalisé. Pour comparer, essayez le "
                    "[test de l'AMMC](https://education.ammc.ma/outils-et-jeux/simulateurs/profil-dinvestisseur/), "
                    "l'autorité qui surveille la bourse au Maroc.")
        if st.button("Voir l'analyse d'expert", icon=":material/tune:"):
            inv.update(step=4, reached=max(4, inv.get("reached", 0)))
            st.switch_page("views/investor/journey.py")
        rate = st.feedback("stars", key="rate_plan")
        if rate is not None and not ss.get("rated"):
            save_feedback(rate + 1, ["Résultat simple"], "")
            ss["rated"] = True
        st.caption("Ce résultat est-il clair ? Votre note est anonyme." if rate is None else "Merci.")
    with st.container(key="links_plan", horizontal=True):
        st.button("Modifier mes réponses", type="tertiary", on_click=go, args=(0,), icon=":material/edit:")
        st.download_button("Télécharger la fiche", build_sheet(plan), file_name=f"plan_{datetime.now():%Y%m%d}.html",
                           mime="text/html", type="tertiary", icon=":material/download:")
        st.button("Recommencer", type="tertiary", on_click=restart, icon=":material/restart_alt:")


def result() -> None:
    demo = bool(ss.get("demo"))
    wait = st.empty()
    with wait:
        loading("Nous testons votre plan sur les vrais prix depuis 2015." if not demo else "Nous calculons votre plan.")
    d = load_market(inv["market"], inv["currency"], spinner=False)
    if d is None:
        wait.empty()
        st.button("Continuer avec des données fictives", on_click=lambda: ss.update(demo=True))
        return
    start = inv.get("depart")            # « moins de risque » demandé
    if not start:
        S.set_profile(inv)
    try:
        p = S.build(inv, d, strategies, demo, start)
    except ValueError as exc:
        st.error(f"Le plan n'a pas pu être calculé : {exc}")
        return
    finally:
        wait.empty()
    if not p.ok:
        no_market(p)
        return
    c, years = inv["currency"], int(inv["horizon"])
    first, monthly = p.inv["initial"], p.inv["monthly"]
    r = p.res["pj"].resume.loc[years]
    unit = f'an{"s" if years > 1 else ""}'
    if demo:
        html('<div class="s-tag">Données fictives</div>')
    profile_scale(S.SHORT_PROFILE[p.investor], S.why_profile(inv["answers"]))
    first_step = ("À faire d'abord : gardez 3 à 6 mois de dépenses de côté. Commencez ce plan seulement ensuite."
                  if inv["answers"]["capacite"] == 0 else "")
    with st.container(key="cols_result"):
        left, right = st.columns([1.05, 1], gap="large", vertical_alignment="center")
    with left:
        big_number(f"Dans {years} {unit}, vous pourriez avoir", money(r["Médian"], c),
                   f'en plaçant <b>{money(first, c)}</b>'
                   + (f' puis <b>{money(monthly, c)} par mois</b>, soit {money(r["Total versé"], c)} en tout.' if monthly else ".")
                   + (f' Gardez <b>{money(inv["initial"] - first, c)}</b> sur votre compte.' if p.share < 1 else ""))
        gain = r["Médian"] - r["Total versé"]
        figures([("Gain", money(gain, c), "frais déjà retirés"),
                 ("Rendement (ROI)", pct(gain / r["Total versé"], 0, True), f"en {years} {unit}"),
                 ("Rendement par an", pct(annual_rate(first, monthly, years, r["Médian"]), 1, True), "en moyenne")])
        notes = [note for note in (first_step, p.adapted) if note]
        if notes:
            html(f'<div class="s-note">{"".join(f"<p>{note}</p>" for note in notes)}</div>')
    with right:
        html(outcomes(r["Total versé"], r["Pessimiste (10 %)"], r["Médian"], r["Optimiste (90 %)"], c))
    m = MARKETS[inv["market"]]
    w = p.res["w"].sort_values(ascending=False)
    rows = [{"nom": S.SIMPLE_NAMES.get(t, m.asset(t).nom), "classe": m.asset(t).classe, "part": float(v),
             "montant": first * float(v), "aide": S.SIMPLE_TEXT.get(t, "")} for t, v in w.items()]
    with st.container(key="cols_growth"):
        left, right = st.columns([1.15, 1])
    with left.container(key="card_alloc", height="stretch"):
        panel_title(f"Où investir vos {money(first, c)}")
        allocation(rows, c)
        text(f"C'est la {word('Diversification', 'diversification')} : si un placement baisse, les autres amortissent.")
    with right.container(key="card_risk", height="stretch"):
        yes = decision(p)

    p.inv["comfort"] = "oui"
    engine = Planner(p.inv, demo, ss.get("user_name", "Invité"))
    plan = engine.build_plan(p.res)
    if yes and user:
        store(plan)
    if yes:
        ss["want_save"] = True
    if ss.get("want_save"):
        save_dialog(plan)
    details(p, plan, d, demo)


@st.dialog("Un compte pour garder votre plan", on_dismiss=lambda: ss.pop("want_save", None))
def save_dialog(plan: dict) -> None:
    t_new, t_old = st.tabs(["Créer un compte", "J'ai déjà un compte"])
    with t_new:
        done = signup_form("plan", "Créer mon compte et enregistrer")
    with t_old:
        done = login_form("plan") or done
    if done:
        store(dict(plan, investisseur=ss.get("user_name", "")))


if ss.pop("quit_plan", False):
    save_draft()
    st.switch_page("views/investor/home.py")
screen = inv.get("ecran", N if S.complete(inv) else 0)
if screen >= N and not S.complete(inv):                     # réponse manquante : retour à la première
    done = {"montants": (inv.get("initial") or 0) > 0, "duree": bool(inv.get("horizon"))}
    screen = next(i for i, (k, *_) in enumerate(S.SCREENS) if not done.get(k, k in answers))
with st.container(key="focus_plan" if screen < N else "wide_plan"):
    if screen < N:
        question(screen)
    else:
        result()
        disclaimer()
    save_draft()
