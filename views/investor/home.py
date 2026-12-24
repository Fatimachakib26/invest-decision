"""Accueil : où en est mon plan, et la seule chose à faire maintenant."""
from __future__ import annotations

import html as h

import streamlit as st

from components.investor_ui import disclaimer, load_market, money, pct, plan_names
from components.simple_ui import allocation, big_number, panel_title, title
from components.theme import html
from core.investor.accounts import Accounts
from core.investor.markets import MARKETS
from core.investor.notify import plan_alerts
from core.investor.review import snapshot
from core.investor.simple_plan import SIMPLE_NAMES, SIMPLE_TEXT

ss = st.session_state
user, name = ss.get("user"), h.escape(ss.get("user_name", ""))      # inséré dans du HTML
inv = ss.get("inv", {})
plans = Accounts().plans(user) if user else []

# Conseils courts selon l'alerte la plus importante (détail : page de suivi)
ADVICE = {
    "perte": ("Votre plan a beaucoup baissé", "Ne vendez pas dans l'urgence : vendre maintenant rend la perte définitive. Relisez d'abord votre plan."),
    "reequilibrage": ("Un placement a pris de l'avance", "Mettez vos prochains versements sur ceux qui sont en retard. Rien à vendre."),
    "concentration": ("Un placement prend trop de place", "Mettez vos prochains versements sur les autres."),
}


def empty() -> None:
    started = bool(inv.get("answers"))
    title(f"Bonjour {name}." if user and name else "Votre plan commence ici.",
          "Vos réponses vous attendent là où vous les avez laissées." if started else
          "4 questions, 2 minutes. Vous verrez ce que votre argent peut devenir.")
    if st.button("Reprendre" if started else "Faire mon plan", type="primary", key="cta_start"):
        st.switch_page("views/investor/plan.py")


def pick_plan() -> dict:
    if len(plans) == 1:
        return plans[0]
    labels = plan_names(plans)
    with st.container(key="pick_plan"):
        pick = st.selectbox("Plan", list(labels)[::-1], format_func=labels.get, label_visibility="collapsed")
    return next(q for q in plans if q["id"] == pick)


def headline(p: dict, s: dict) -> None:
    """Le chiffre du jour : la valeur du plan, ou la somme placée avant la première séance."""
    c = p["devise"]
    day = f'{p["enregistre_le"][8:10]}/{p["enregistre_le"][5:7]}/{p["enregistre_le"][:4]}'
    side = []
    if s["valeur"] is None:
        label, value = "Votre plan", money(p["initial"], c)
        sub = f"Enregistré le {day}. Sa valeur s'affichera ici dès le prochain jour de bourse."
    else:
        gain = s["gain_net"]
        label, value = "Votre investissement vaut aujourd'hui", money(s["valeur"], c)
        sub = f"Pour {money(p['initial'], c)} investis le {day}. Vos versements de chaque mois ne sont pas comptés ici."
        side += [("Gain" if gain >= 0 else "Perte", f'{"+" if gain >= 0 else ""}{money(gain, c)}', "good" if gain >= 0 else "bad"),
                 ("Rendement (ROI)", pct(gain / p["initial"], 1, True), "good" if gain >= 0 else "bad")] if p["initial"] else []
    nd, amount = s["prochain_versement"]
    if amount:
        side.append((f"Prochain versement, le {nd:%d/%m/%Y}", money(amount, c), ""))
    big_number(f"Bonjour {name}. {label}" if name else label, value, sub, side)


def overview() -> None:
    p = pick_plan()
    c, m = p["devise"], MARKETS[p["marche_code"]]
    d = load_market(p["marche_code"], c)
    if d is None:
        return
    headline(p, snapshot(p, d["prix"]))
    known = {a.ticker for a in m.assets}
    names = {t: SIMPLE_NAMES.get(t, m.asset(t).nom) for t in p["poids"] if t in known}
    kinds = {a["id"].split(":")[0]: a for a in plan_alerts(p, d["prix"], names)}
    kind = next((k for k in ADVICE if k in kinds), None)
    with st.container(key="cols_home"):
        left, right = st.columns([1.15, 1])
    with left.container(key="card_alloc", height="stretch"):
        panel_title("Où est investi votre argent")
        allocation([{"nom": names.get(t, t), "classe": m.asset(t).classe if t in known else "", "part": w,
                     "montant": p["initial"] * w, "aide": SIMPLE_TEXT.get(t, "")} for t, w in sorted(p["poids"].items(), key=lambda x: -x[1])], c)
    with right.container(key="card_todo", height="stretch"):
        head, text = ADVICE[kind] if kind else ("Rien à faire aujourd'hui", "Tout suit son cours. Continuez vos versements, sans regarder tous les jours.")
        html(f'<div class="s-todo{" warn" if kind else ""}"><b>{head}</b><p>{text}</p></div>')
        if kind:
            with st.expander("Voir les chiffres"):
                st.markdown(kinds[kind]["texte"])
        if st.button("Modifier mon plan", width="stretch", type="primary" if kind else "secondary"):
            ss["follow_id"] = p["id"]
            st.switch_page("views/investor/follow.py")
        if st.button("Noter un achat", width="stretch"):
            st.switch_page("views/investor/portfolio.py")
    st.caption("Ce suivi suppose que vous avez acheté ces placements le jour du plan. Pour suivre vos vrais achats : « Noter un achat »."
               + (" Données inventées." if ss.get("demo") else ""))


with st.container(key="wide_dash" if plans else "narrow_dash"):
    if ss.get("flash"):
        st.toast(ss.pop("flash"), icon=":material/check_circle:")
    if plans:
        overview()
    else:
        empty()
    disclaimer()
