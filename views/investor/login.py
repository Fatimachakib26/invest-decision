"""Accueil : connexion, création de compte ou essai sans compte."""
from __future__ import annotations

import streamlit as st

from components.example import EXAMPLE, FEES, example_done, render_example
from components.investor_ui import disclaimer, money, pct
from components.theme import html
from core.investor.accounts import Accounts
from core.investor.profile import PROFILES
from core.investor.projection import project

html("""<div class="qi-hero qi-hero-compact"><div class="qi-hero-kicker">Plateforme d'aide à la décision d'investissement · outil pédagogique</div>
<h1>Invest Décision</h1>
<p class="qi-hero-tag">Votre aide à la décision pour investir à long terme.</p>
<p>Comprenez votre profil et explorez des stratégies d'investissement adaptées à vos objectifs.
Comparez les risques et obtenez une fiche récapitulative pour préparer votre décision.</p></div>""")

accounts = Accounts()


def enter(user: str | None, name: str, demo: bool = False) -> None:
    st.session_state.update(user=user, user_name=name, authenticated=True, demo=demo)
    # Sans plan enregistré : directement au parcours ; sinon : tableau de bord
    st.session_state["landing"] = "dashboard" if (user and accounts.plans(user)) else "journey"
    draft = accounts.draft(user) if user else None
    if draft:  # reprise du parcours sauvegardé automatiquement
        draft.pop("sauve_le", None)
        st.session_state["inv"] = draft
        st.session_state["_saved_draft"] = dict(draft)
        st.session_state["resumed"] = True
    st.rerun()


mode = st.session_state.get("home_mode")


def _set_mode(m: str | None) -> None:
    st.session_state["home_mode"] = m


@st.cache_data(show_spinner=False)
def _example_result() -> dict:
    """Aperçu de fiche, calculé avec le même modèle que la démonstration (Salma, données fictives)."""
    mix, mu, sigma = EXAMPLE["modere"]
    r = project(20_000, 0, 10, mu, sigma, fee_buy=FEES[0], fee_annual=FEES[1], horizons=(10,)).resume.loc[10]
    return {"mix": mix, "bas": r["Pessimiste (10 %)"], "med": r["Médian"], "haut": r["Optimiste (90 %)"],
            "perte": PROFILES["modere"].perte_max}


if mode is None:
    c1, c2 = st.columns(2)
    with c1:
        html("""<div class="qi-choice"><div class="qi-choice-icon">👀</div><h3>Découvrir avec un exemple · 2 min</h3>
<p>Suivez Salma, une investisseuse fictive, de ses réponses à sa fiche. Sans compte, sans rien saisir.</p></div>""")
        st.button("Voir l'exemple", width="stretch", on_click=_set_mode, args=("decouvrir",), key="cta_demo")
    with c2:
        html("""<div class="qi-choice main"><div class="qi-choice-icon">🧭</div><h3>Créer mon profil · 10 min</h3>
<p>Vos réponses, votre profil, des stratégies comparées et votre fiche de décision. Sans engagement, aucun ordre
réel.</p></div>""")
        st.button("Créer mon profil →", type="primary", width="stretch", on_click=_set_mode, args=("construire",),
                  key="cta_main")

    st.markdown("#### Le parcours en 3 étapes")
    html('<div class="qi-steps">' + "".join(
        f'<div class="qi-step"><span>{i}</span><b>{t}</b><small>{d}</small></div>'
        for i, (t, d) in enumerate([("Mon profil", "marché, objectif, durée, risque accepté"),
                                    ("Mes placements", "stratégies comparées et scénarios"),
                                    ("Ma synthèse", "résumé à conserver")], 1))
         + "</div>")

    ex = _example_result()
    st.markdown("#### Exemple de résultat")
    rep = " · ".join(f"{k} {pct(v, 0)}" for k, v in ex["mix"].items())
    html(f"""<div class="qi-preview"><div class="qi-preview-tag">Données fictives</div>
<div class="qi-preview-h">Profil : <b>Modéré</b> · Horizon : <b>10 ans</b> · Montant : <b>{money(20_000, "MAD")}</b></div>
<div class="qi-preview-g">
<div><small>Répartition étudiée</small><p>{rep}</p></div>
<div><small>Risque principal</small><p>Une mauvaise année : baisse possible d'environ {pct(ex["perte"], 0)}
({money(20_000 * ex["perte"], "MAD")})</p></div>
<div><small>Scénarios dans 10 ans (frais déduits)</small><p>Défavorable {money(ex["bas"], "MAD")} · Médian
{money(ex["med"], "MAD")} · Favorable {money(ex["haut"], "MAD")}</p></div></div></div>""")
    st.button("Voir l'exemple complet →", on_click=_set_mode, args=("decouvrir",), key="cta_example")

    st.markdown("**Marchés disponibles** : 🇲🇦 Maroc (montants en MAD) · 🌍 International (devise au choix). "
                "Vous choisirez au début du parcours.")
    st.page_link("views/investor/presentation.py", label="Présentation du projet (problème, méthode, limites)",
                 icon="📄")
elif mode == "decouvrir":
    st.button("← Retour à l'accueil", on_click=_set_mode, args=(None,))
    render_example("login")
    if example_done("login"):
        st.success("C'est tout ! À vous maintenant.", icon="🎉")
        e1, e2 = st.columns(2)
        e1.button("Créer mon profil →", type="primary", width="stretch", on_click=_set_mode,
                  args=("construire",))
        if e2.button("Essayer le parcours complet en mode démo", width="stretch"):
            enter(None, "Invité (démo)", demo=True)
else:
    st.button("← Retour à l'accueil", on_click=_set_mode, args=(None,))
    st.markdown("### 🧭 Créer mon profil et explorer des stratégies")
    tab_in, tab_new, tab_guest = st.tabs(["Se connecter", "Créer un compte", "Continuer sans compte"])
    with tab_in:
        with st.form("login"):
            u = st.text_input("Identifiant")
            p = st.text_input("Mot de passe", type="password")
            if st.form_submit_button("Se connecter", type="primary", width="stretch"):
                if not u or not p:
                    st.error("Remplissez l'identifiant et le mot de passe.")
                elif accounts.authenticate(u, p):
                    enter(u.strip().lower(), accounts.display_name(u.strip().lower()))
                else:
                    st.error("Identifiant ou mot de passe incorrect. Vérifiez les majuscules, ou créez un compte "
                               "dans l'onglet voisin.")
    with tab_new:
        with st.form("signup"):
            name = st.text_input("Votre prénom")
            u = st.text_input("Identifiant (ex. fatima.c)")
            p1 = st.text_input("Mot de passe (8 caractères minimum, avec lettre et chiffre)",
                               type="password")
            p2 = st.text_input("Confirmez le mot de passe", type="password")
            if st.form_submit_button("Créer mon compte", type="primary", width="stretch"):
                errs = accounts.create(u, p1, p2, name)
                for e in errs:
                    st.error(e)
                if not errs:
                    enter(u.strip().lower(), name.strip() or u.strip().lower())
        st.caption("Compte de démonstration enregistré sur cet ordinateur ; mot de passe chiffré (PBKDF2).")
    with tab_guest:
        st.markdown("Découvrez tout le parcours sans créer de compte. Votre plan ne sera pas enregistré, mais vous "
                    "pourrez télécharger la fiche de décision.")
        g1, g2 = st.columns(2)
        with g1:
            st.markdown("**Avec les vrais cours** (Yahoo Finance, Internet nécessaire)")
            if st.button("Commencer en invité", type="primary", width="stretch"):
                enter(None, "Invité")
        with g2:
            st.markdown("**Mode démo** : cours **fictifs**, pour tester sans risque de se tromper")
            if st.button("Essayer le mode démo", width="stretch"):
                enter(None, "Invité (démo)", demo=True)
disclaimer()
