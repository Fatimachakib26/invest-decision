"""Accueil : où en est mon plan, et la seule chose à faire maintenant."""
from __future__ import annotations

import streamlit as st

from components.investor_ui import disclaimer, load_market, money
from components.simple_ui import allocation
from components.theme import html
from core.investor.accounts import Accounts
from core.investor.markets import MARKETS
from core.investor.notify import plan_alerts
from core.investor.review import snapshot
from core.investor.simple_plan import SIMPLE_NAMES

ss = st.session_state
user, name = ss.get("user"), ss.get("user_name", "")
inv = ss.get("inv", {})
plans = Accounts().plans(user) if user else []

# Conseils courts selon l'alerte la plus importante (détail : page de suivi)
ADVICE = {
    "perte": ("Votre plan a beaucoup baissé", "Ne vendez pas dans l'urgence. Relisez votre plan et votre durée avant toute décision."),
    "reequilibrage": ("Votre répartition a bougé", "Dirigez vos prochains versements vers les placements en retard."),
    "concentration": ("Un placement prend trop de place", "Répartissez vos prochains versements sur les autres."),
}


def empty() -> None:
    started = bool(inv.get("answers"))
    html(f'<h1 class="s-h1 sm">{"Bonjour " + name if user else "Bienvenue"}</h1>'
         f'<p class="s-lead">{"Votre questionnaire vous attend là où vous l\'avez laissé." if started else "Vous n\'avez pas encore de plan. Il se construit en 2 minutes."}</p>')
    if st.button("Reprendre" if started else "Faire mon plan →", type="primary", width="stretch"):
        st.switch_page("views/investor/plan.py")


def overview() -> None:
    html(f'<h1 class="s-h1 sm">Bonjour {name}</h1>')
    p = plans[-1]
    if len(plans) > 1:
        labels = {q["id"]: f"Plan du {q['enregistre_le'][8:10]}/{q['enregistre_le'][5:7]}/{q['enregistre_le'][:4]} · "
                           f"{money(q['initial'], q['devise'])}" for q in reversed(plans)}
        pick = st.selectbox("Plan", list(labels), format_func=labels.get, label_visibility="collapsed")
        p = next(q for q in plans if q["id"] == pick)
    c, m = p["devise"], MARKETS[p["marche_code"]]
    d = load_market(p["marche_code"], c)
    if d is None:
        return
    s = snapshot(p, d["prix"])
    with st.container(border=True):
        if s["valeur"] is None:
            html(f'<div class="s-label">Montant du plan</div><div class="s-value">{money(p["initial"], c)}</div>'
                 '<p class="s-sub">Le suivi de valeur commence à la prochaine séance de bourse.</p>')
        else:
            gain = s["gain_net"]
            html(f'<div class="s-label">Valeur estimée aujourd\'hui</div><div class="s-value">{money(s["valeur"], c)}</div>'
                 f'<p class="s-sub"><b class="{"qi-up" if gain >= 0 else "qi-down"}">{"+" if gain >= 0 else ""}{money(gain, c)}</b> '
                 f'depuis le {p["enregistre_le"][8:10]}/{p["enregistre_le"][5:7]}/{p["enregistre_le"][:4]}, hors versements mensuels</p>')
        nd, amount = s["prochain_versement"]
        if amount:
            html(f'<div class="s-next">Prochain versement prévu : <b>{money(amount, c)}</b> le {nd:%d/%m/%Y}</div>')

    known = {a.ticker for a in m.assets}
    names = {t: SIMPLE_NAMES.get(t, m.asset(t).nom) for t in p["poids"] if t in known}
    kinds = {a["id"].split(":")[0]: a for a in plan_alerts(p, d["prix"], names)}
    kind = next((k for k in ADVICE if k in kinds), None)
    html('<h2 class="s-h2">À faire</h2>')
    with st.container(border=True):
        if kind:
            title, text = ADVICE[kind]
            html(f'<div class="s-todo warn"><b>{title}</b><p>{text}</p></div>')
            with st.expander("Voir les chiffres"):
                st.markdown(kinds[kind]["texte"])
        else:
            html('<div class="s-todo"><b>Rien pour le moment</b><p>Votre plan suit son cours. Continuez vos versements.</p></div>')
    html('<h2 class="s-h2">Ma répartition</h2>')
    with st.container(border=True):
        allocation([{"nom": names.get(t, t), "classe": m.asset(t).classe if t in known else "", "part": w,
                     "montant": p["initial"] * w} for t, w in sorted(p["poids"].items(), key=lambda x: -x[1])], c)
    a, b = st.columns(2)
    if a.button("Modifier ce plan", width="stretch"):
        ss["follow_id"] = p["id"]
        st.switch_page("views/investor/follow.py")
    if b.button("Noter mes achats réels", width="stretch"):
        st.switch_page("views/investor/portfolio.py")
    st.caption("Valeur simulée à partir des cours de clôture : seuls vos achats réels, chez votre banque, comptent."
               + (" Données fictives." if ss.get("demo") else ""))


with st.container(key="narrow_dash"):
    if ss.get("flash"):
        st.toast(ss.pop("flash"), icon="✅")
    if plans:
        overview()
    else:
        empty()
    disclaimer()
