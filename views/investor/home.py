"""Accueil : où en est mon plan, et la seule chose à faire maintenant."""
from __future__ import annotations

import streamlit as st

from components.investor_ui import disclaimer, load_market, money
from components.simple_ui import allocation, hero, panel_title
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
    p = plans[-1]
    if len(plans) > 1:
        labels = {q["id"]: f"Plan du {q['enregistre_le'][8:10]}/{q['enregistre_le'][5:7]}/{q['enregistre_le'][:4]} · "
                           f"{money(q['initial'], q['devise'])}" for q in reversed(plans)}
        with st.container(key="pick_plan"):
            pick = st.selectbox("Plan", list(labels), format_func=labels.get, label_visibility="collapsed")
        p = next(q for q in plans if q["id"] == pick)
    c, m = p["devise"], MARKETS[p["marche_code"]]
    d = load_market(p["marche_code"], c)
    if d is None:
        html(f'<h1 class="s-h1 sm">Bonjour {name}</h1>')
        return
    s = snapshot(p, d["prix"])
    day = f'{p["enregistre_le"][8:10]}/{p["enregistre_le"][5:7]}/{p["enregistre_le"][:4]}'
    if s["valeur"] is None:
        lead = "Le suivi de valeur commence à la prochaine séance de bourse."
        tiles = [("Montant du plan", money(p["initial"], c), f"enregistré le {day}")]
    else:
        gain = s["gain_net"]
        lead = f"Votre plan est suivi depuis le {day}. Les gains sont calculés hors versements mensuels."
        tiles = [("Valeur estimée aujourd'hui", money(s["valeur"], c), "cours de clôture"),
                 ("Gain ou perte", f'<em class="{"qi-up" if gain >= 0 else "qi-down"}">{"+" if gain >= 0 else ""}{money(gain, c)}</em>',
                  f"depuis le {day}")]
    nd, amount = s["prochain_versement"]
    if amount:
        tiles.append(("Prochain versement", money(amount, c), f"prévu le {nd:%d/%m/%Y}"))
    if years := int(p.get("horizon") or 0):
        tiles.append(("Durée prévue", f'{years} an{"s" if years > 1 else ""}', "choisie dans votre plan"))
    hero("Mon plan", f"Bonjour {name}", lead, tiles)

    known = {a.ticker for a in m.assets}
    names = {t: SIMPLE_NAMES.get(t, m.asset(t).nom) for t in p["poids"] if t in known}
    kinds = {a["id"].split(":")[0]: a for a in plan_alerts(p, d["prix"], names)}
    kind = next((k for k in ADVICE if k in kinds), None)
    with st.container(key="cols_home"):
        left, right = st.columns([1.7, 1])
    with left.container(border=True, height="stretch"):
        panel_title("Ma répartition", "Part de chaque placement dans la somme de départ")
        allocation([{"nom": names.get(t, t), "classe": m.asset(t).classe if t in known else "", "part": w,
                     "montant": p["initial"] * w} for t, w in sorted(p["poids"].items(), key=lambda x: -x[1])], c)
    with right.container(border=True, height="stretch"):
        panel_title("À faire")
        if kind:
            title, text = ADVICE[kind]
            html(f'<div class="s-todo warn"><b>{title}</b><p>{text}</p></div>')
            with st.expander("Voir les chiffres"):
                st.markdown(kinds[kind]["texte"])
        else:
            html('<div class="s-todo"><b>Rien pour le moment</b><p>Votre plan suit son cours. Continuez vos versements.</p></div>')
        if st.button("Modifier ce plan", width="stretch"):
            ss["follow_id"] = p["id"]
            st.switch_page("views/investor/follow.py")
        if st.button("Noter mes achats réels", width="stretch"):
            st.switch_page("views/investor/portfolio.py")
    st.caption("Valeur simulée à partir des cours de clôture : seuls vos achats réels, chez votre banque, comptent."
               + (" Données fictives." if ss.get("demo") else ""))


with st.container(key="wide_dash" if plans else "narrow_dash"):
    if ss.get("flash"):
        st.toast(ss.pop("flash"), icon=":material/check_circle:")
    if plans:
        overview()
    else:
        empty()
    disclaimer()
