"""Exemple pas à pas : Salma, personnage FICTIF, de ses réponses à sa décision. Sans compte."""
from __future__ import annotations

import streamlit as st

from components.investor_ui import money, pct
from components.simple_ui import allocation, figures, outcomes, profile_scale, text, word
from components.theme import html
from core.investor.profile import ORDER, PROFILES
from core.investor.projection import project
from core.investor.simple_plan import SHORT_PROFILE

# Portefeuilles fictifs (répartition par type de placement) et hypothèses fictives (rendement, volatilité)
EXAMPLE = {
    "conservateur": ({"Obligations": .55, "Monétaire": .30, "Actions": .10, "Or": .05}, .03, .04),
    "modere": ({"Obligations": .50, "Actions": .25, "Monétaire": .20, "Or": .05}, .045, .07),
    "equilibre": ({"Actions": .50, "Obligations": .35, "Or": .10, "Monétaire": .05}, .055, .10),
    "agressif": ({"Actions": .80, "Obligations": .10, "Or": .05, "Immobilier": .05}, .07, .16),
}
STEPS = ["Ses réponses", "Son profil", "Où elle investit", "Son rendement", "Son risque", "Sa décision"]
FEES = (.006, .004)  # achat, annuels (fictifs)


ACCEPTED = {"5 %": 0.05, "10 %": 0.10, "20 %": 0.20, "35 %": 0.35}
KINDS = {"Actions": "actions", "Obligations": "obligations", "Monétaire": "monetaire", "Or": "or", "Immobilier": "immobilier"}


def _profile(loss: str, years: int) -> str:
    """Même règle que « Mon plan » : le profil le plus élevé dont la baisse possible est acceptée et la durée atteinte."""
    ok = [k for k in ORDER if PROFILES[k].perte_max <= ACCEPTED[loss] and PROFILES[k].horizon_conseille <= years]
    return ok[-1] if ok else ORDER[0]


def _go(key: str, delta: int) -> None:
    st.session_state[key] = min(max(st.session_state.get(key, 0) + delta, 0), len(STEPS) - 1)


def render_example(prefix: str = "ex") -> None:
    """Affiche la démonstration guidée. Les boutons de fin sont gérés par la page appelante."""
    k = f"{prefix}_step"
    i = st.session_state.setdefault(k, 0)
    st.progress((i + 1) / len(STEPS), text=f"Étape {i + 1} sur {len(STEPS)} · {STEPS[i]}")
    # Valeurs conservées hors des widgets (Streamlit efface la clé d'un widget qui n'est plus affiché)
    amount = st.session_state.setdefault(f"{prefix}_v_amt", 20_000)
    years = st.session_state.setdefault(f"{prefix}_v_y", 10)
    loss = st.session_state.setdefault(f"{prefix}_v_loss", "20 %")
    if loss not in ACCEPTED:
        loss = st.session_state[f"{prefix}_v_loss"] = "20 %"
    key = _profile(loss, years)
    p = PROFILES[key]
    mix, mu, sigma = EXAMPLE[key]
    with st.container(border=True):
        if i == 0:
            text("Salma a 32 ans. C'est un personnage inventé. Changez ses réponses pour voir ce qui se passe.")
            c1, c2, c3 = st.columns(3)
            amount = c1.select_slider("Combien investit-elle ?", [5_000, 10_000, 20_000, 50_000, 100_000], amount,
                                      format_func=lambda v: money(v, "MAD"), key=f"{prefix}_amt")
            years = c2.select_slider("Pendant combien d'années ?", [3, 5, 8, 10, 15, 20], years, format_func=lambda v: f"{v} ans",
                                     key=f"{prefix}_y")
            loss = c3.select_slider("Quelle baisse accepte-t-elle ?", list(ACCEPTED), loss, key=f"{prefix}_loss")
            st.session_state.update({f"{prefix}_v_amt": amount, f"{prefix}_v_y": years, f"{prefix}_v_loss": loss})
        elif i == 1:
            profile_scale(SHORT_PROFILE[key], f"Salma accepte une baisse de {loss} et peut attendre {years} ans. C'est le profil le plus "
                          "élevé dont elle remplit les conditions.", "Le profil de Salma")
            if p.perte_max > ACCEPTED[loss]:
                st.warning(f"Même ce profil, le plus prudent, peut baisser de {pct(p.perte_max, 0)}. Salma doit garder une partie de son "
                           "argent sur un compte.", icon=":material/shield:")
        elif i == 2:
            allocation([{"nom": name, "classe": KINDS[name], "part": x, "montant": amount * x}
                        for name, x in sorted(mix.items(), key=lambda m: -m[1])], "MAD")
            text(f"C'est la {word('Diversification', 'diversification')} : si un placement baisse, les autres amortissent.")
        elif i == 3:
            r = project(amount, 0, years, mu, sigma, fee_buy=FEES[0], fee_annual=FEES[1], horizons=(years,)).resume.loc[years]
            gain = r["Médian"] - amount
            figures([("Capital investi", money(amount, "MAD"), ""), ("Gain", money(gain, "MAD"), "frais déjà retirés"),
                     ("Rendement (ROI)", pct(gain / amount, 0, True), f"en {years} ans")])
            html(outcomes(amount, r["Pessimiste (10 %)"], r["Médian"], r["Optimiste (90 %)"], "MAD"))
        elif i == 4:
            html(f'<div class="m-fall"><span>{money(amount, "MAD")}</span><i></i><b>{money(amount * (1 - p.perte_max), "MAD")}</b></div>')
            text(f"Une mauvaise année, son argent peut baisser de {pct(p.perte_max, 0)}. Si elle vend à ce moment, la perte devient "
                 "définitive. Si elle attend, il peut remonter, sans garantie.")
        else:
            text("Salma garde son plan, télécharge sa fiche et la montre à sa banque. L'application n'achète rien à sa place.")
    b1, _, b2 = st.columns([1, 2, 1])
    b1.button("← Précédent", key=f"{prefix}_prev", disabled=i == 0, on_click=_go, args=(k, -1),
              width="stretch")
    if i < len(STEPS) - 1:
        b2.button("Suivant →", key=f"{prefix}_next", type="primary", on_click=_go, args=(k, 1),
                  width="stretch")


def example_done(prefix: str) -> bool:
    return st.session_state.get(f"{prefix}_step", 0) == len(STEPS) - 1
