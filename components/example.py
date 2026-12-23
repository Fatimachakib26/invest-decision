"""Démonstration guidée (≈ 2 minutes) : un investisseur FICTIF, étape par étape, sans compte."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import money, pct, signed, takeaway
from config import COLORS
from core.investor.insights import risk_level
from core.investor.profile import PROFILES
from core.investor.projection import project
from core.investor.opportunity import loss_gap

# Portefeuilles fictifs (répartition par type de placement) et hypothèses fictives (rendement, volatilité)
EXAMPLE = {
    "conservateur": ({"Obligations": .55, "Monétaire": .30, "Actions": .10, "Or": .05}, .03, .04),
    "modere": ({"Obligations": .50, "Actions": .25, "Monétaire": .20, "Or": .05}, .045, .07),
    "equilibre": ({"Actions": .50, "Obligations": .35, "Or": .10, "Monétaire": .05}, .055, .10),
    "agressif": ({"Actions": .80, "Obligations": .10, "Or": .05, "Immobilier": .05}, .07, .16),
}
STEPS = ["Ses réponses", "Son profil", "Sa répartition", "Ses scénarios", "Ses risques", "Sa décision"]
FEES = (.006, .004)  # achat, annuels (fictifs)


ACCEPTED = {"0 %": 0.0, "5 %": 0.05, "15 %": 0.15, "Plus de 20 %": 0.35}


def _profile(loss: str, years: int) -> str:
    """Profil fictif de Salma : le plus dynamique dont la baisse possible RESTE dans la perte acceptée
    (sinon le plus prudent, avec alerte), limité à Modéré sous 5 ans."""
    ok = [k for k in ("conservateur", "modere", "equilibre", "agressif") if PROFILES[k].perte_max <= ACCEPTED[loss]]
    key = ok[-1] if ok else "conservateur"
    return "modere" if years < 5 and key in ("equilibre", "agressif") else key


def _loss_check(loss: str, p) -> None:
    gap = loss_gap(p.perte_max, ACCEPTED[loss]) if loss != "Plus de 20 %" else loss_gap(p.perte_max, 0.35)
    if gap["depasse"]:
        st.error(f"{gap['texte']}. Même le profil le plus prudent peut baisser de {pct(p.perte_max, 0)} : "
                 "la part que Salma ne peut pas risquer doit rester sur un compte ou un dépôt sans risque.", icon=":material/block:")
    else:
        st.success(f"✓ Cohérent : baisse possible du profil {pct(p.perte_max, 0)} ≤ perte acceptée "
                   f"{'plus de 20 %' if loss == 'Plus de 20 %' else loss}.")


def _go(key: str, delta: int) -> None:
    st.session_state[key] = min(max(st.session_state.get(key, 0) + delta, 0), len(STEPS) - 1)


def render_example(prefix: str = "ex") -> None:
    """Affiche la démonstration guidée. Les boutons de fin sont gérés par la page appelante."""
    k = f"{prefix}_step"
    i = st.session_state.setdefault(k, 0)
    st.markdown("#### Démonstration : Salma, 32 ans (personnage fictif)")
    st.progress((i + 1) / len(STEPS), text=f"Étape {i + 1} sur {len(STEPS)} — {STEPS[i]} · environ 2 minutes en tout")
    # Valeurs conservées hors des widgets (Streamlit efface la clé d'un widget qui n'est plus affiché)
    amount = st.session_state.setdefault(f"{prefix}_v_amt", 20_000)
    years = st.session_state.setdefault(f"{prefix}_v_y", 10)
    loss = st.session_state.setdefault(f"{prefix}_v_loss", "15 %")
    if loss not in ACCEPTED:
        loss = st.session_state[f"{prefix}_v_loss"] = "15 %"
    key = _profile(loss, years)
    p = PROFILES[key]
    mix, mu, sigma = EXAMPLE[key]
    with st.container(border=True):
        if i == 0:
            st.markdown("Salma veut placer une somme à long terme. Elle répond à **trois questions** "
                        "(vous pouvez changer ses réponses) :")
            c1, c2, c3 = st.columns(3)
            amount = c1.select_slider("Combien placer au départ ?", [5_000, 10_000, 20_000, 50_000, 100_000], amount,
                             format_func=lambda v: money(v, "MAD"), key=f"{prefix}_amt")
            years = c2.select_slider("Pendant combien de temps ?", [3, 5, 8, 10, 15, 20], years,
                             format_func=lambda v: f"{v} ans", key=f"{prefix}_y")
            loss = c3.select_slider("Quelle perte sur un an pourrait-elle supporter ?", list(ACCEPTED), loss,
                             key=f"{prefix}_loss")
            st.session_state.update({f"{prefix}_v_amt": amount, f"{prefix}_v_y": years, f"{prefix}_v_loss": loss})
            key = _profile(loss, years)
            p = PROFILES[key]
            mix, mu, sigma = EXAMPLE[key]
            st.caption("Dans le vrai parcours, il y a une question par écran et un bouton « Je ne sais pas ».")
        elif i == 1:
            st.markdown(f"Avec ces réponses, le profil de Salma est **{p.nom}**.")
            st.markdown(f"- Elle accepte de perdre jusqu'à **{loss}** sur un an\n- Elle peut attendre **{years} ans**"
                        + ("\n- Moins de 5 ans : le profil est limité à Modéré, quel que soit le reste." if years < 5 else ""))
            _loss_check(loss, p)
            takeaway(f"Le profil retenu est le plus dynamique dont la baisse possible (environ {pct(p.perte_max, 0)}) "
                     "reste dans la perte acceptée par Salma.")
        elif i == 2:
            fig = go.Figure(go.Pie(labels=list(mix), values=list(mix.values()), hole=.6, sort=False,
                                   marker=dict(colors=[COLORS["violet2"], COLORS["blue"], COLORS["amber"],
                                                       COLORS["cyan"]])))
            fig.update_layout(height=260, margin=dict(l=0, r=0, t=10, b=10))
            st.plotly_chart(fig, width="stretch", key=f"{prefix}_pie")
            takeaway("Son argent est réparti entre plusieurs types de placements : si l'un baisse, les autres "
                     "amortissent la chute.")
        elif i == 3:
            pj = project(amount, 0, years, mu, sigma, fee_buy=FEES[0], fee_annual=FEES[1], horizons=(years,))
            r = pj.resume.loc[years]
            a, b, c = st.columns(3)
            for col, lab, v in [(a, "Défavorable (1 sur 10)", r["Pessimiste (10 %)"]), (b, "Médian", r["Médian"]),
                                (c, "Favorable (1 sur 10)", r["Optimiste (90 %)"])]:
                col.metric(lab, money(v, "MAD"), signed(money(v - amount, "MAD")))
            takeaway(f"Dans {years} ans, trois scénarios possibles, frais déduits "
                     f"({money(r['Frais payés (médian)'], 'MAD')}). Ce ne sont pas des promesses.")
        elif i == 4:
            st.metric("Niveau de risque", risk_level(sigma), f"variations d'environ {pct(sigma, 0)} par an",
                      delta_color="off")
            _loss_check(loss, p)
            takeaway(f"Une mauvaise année, son portefeuille pourrait perdre environ {pct(p.perte_max, 0)}, soit "
                     f"{money(amount * p.perte_max, 'MAD')}. Elle doit pouvoir attendre que ça remonte sans vendre.")
        else:
            st.markdown("Salma lit son **résumé de décision** : montant investi, stratégie, niveau de risque, frais et "
                        "limites. Elle coche trois confirmations, puis télécharge sa fiche.")
            takeaway("Aucun ordre réel n'est passé : la décision et l'achat restent entre Salma et sa banque.")
    b1, _, b2 = st.columns([1, 2, 1])
    b1.button("← Précédent", key=f"{prefix}_prev", disabled=i == 0, on_click=_go, args=(k, -1),
              width="stretch")
    if i < len(STEPS) - 1:
        b2.button("Suivant →", key=f"{prefix}_next", type="primary", on_click=_go, args=(k, 1),
                  width="stretch")


def example_done(prefix: str) -> bool:
    return st.session_state.get(f"{prefix}_step", 0) == len(STEPS) - 1
