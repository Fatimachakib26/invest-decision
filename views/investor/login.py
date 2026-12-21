"""Accueil : connexion, création de compte ou essai sans compte."""
from __future__ import annotations

import streamlit as st

from components.example import example_done, render_example
from components.investor_ui import disclaimer
from components.theme import html
from core.investor.accounts import Accounts

html(f"""<div class="qi-hero"><div class="qi-hero-kicker">QuantInvest Pro</div>
<h1>Investir à long terme, avec un assistant qui vous guide</h1>
<p>{"Profil d'investisseur, stratégies adaptées, choix des actions, actualités Yahoo Finance et fiche de décision. "
      "Deux modes : Maroc et international."}</p>
<div class="qi-hero-badges"><span class="qi-hero-badge">🇲🇦 Maroc · MAD</span>
<span class="qi-hero-badge">🌍 International</span>
<span class="qi-hero-badge">🧭 Parcours débutant</span></div></div>""")
st.write("")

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


if mode is None:
    st.button("🎯  Trouver ma stratégie d'investissement", type="primary", width="stretch", on_click=_set_mode,
              args=("construire",), key="cta_main")
    st.caption("Environ 10 minutes : votre situation, votre profil, une stratégie testée sur le passé et votre fiche "
               "de décision. Sans engagement, aucun ordre réel.")
    st.markdown("### Par où commencer ?")
    c1, c2 = st.columns(2)
    with c1:
        html("""<div class="qi-choice"><div class="qi-choice-icon">👀</div><h3>Découvrir</h3>
<p>Une démonstration guidée de <b>2 minutes</b>, avec un investisseur fictif. Sans compte, sans rien saisir
de personnel.</p></div>""")
        st.button("Voir la démonstration", width="stretch", on_click=_set_mode, args=("decouvrir",))
    with c2:
        html("""<div class="qi-choice main"><div class="qi-choice-icon">🧭</div><h3>Trouver ma stratégie</h3>
<p>Le parcours complet : vos réponses, votre profil, une stratégie testée, vos scénarios et votre fiche de
décision. Environ 10 minutes.</p></div>""")
        st.button("Commencer le parcours →", width="stretch", on_click=_set_mode,
                  args=("construire",))
    st.page_link("views/investor/presentation.py", label="Présentation du projet (problème, méthode, limites)",
                 icon="📄")
elif mode == "decouvrir":
    st.button("← Retour à l'accueil", on_click=_set_mode, args=(None,))
    render_example("login")
    if example_done("login"):
        st.success("C'est tout ! À vous maintenant.", icon="🎉")
        e1, e2 = st.columns(2)
        e1.button("Trouver ma stratégie d'investissement →", type="primary", width="stretch", on_click=_set_mode,
                  args=("construire",))
        if e2.button("Essayer le parcours complet en mode démo", width="stretch"):
            enter(None, "Invité (démo)", demo=True)
else:
    st.button("← Retour à l'accueil", on_click=_set_mode, args=(None,))
    st.markdown("### 🎯 Trouver ma stratégie d'investissement")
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
