"""Formulaires de connexion et d'inscription, communs à l'accueil, au plan et à la page Mon compte."""
from __future__ import annotations

import streamlit as st

from backend.db import BackendUnavailable
from components.session import enter
from core.investor.accounts import Accounts


@st.dialog("Votre code de secours", dismissible=False)
def show_recovery_code() -> None:
    """Affiché une seule fois : c'est le seul moyen de retrouver un compte sans mot de passe."""
    code = st.session_state["recovery_code"]
    st.markdown("Si vous oubliez votre mot de passe, ce code vous rendra votre compte. **Il ne sera plus jamais affiché.** "
                "Notez-le sur papier ou téléchargez-le.")
    st.code(code, language=None)
    st.download_button("Télécharger le code", f"Invest Décision\nIdentifiant : {st.session_state.get('user')}\n"
                       f"Code de secours : {code}\n", file_name="code_de_secours.txt", mime="text/plain", width="stretch",
                       icon=":material/download:", on_click="ignore")
    if st.button("C'est noté", type="primary", width="stretch"):
        del st.session_state["recovery_code"]
        st.rerun()


def _reset_form(key: str) -> bool:
    """Mot de passe oublié. Vrai si le compte est retrouvé (et la session ouverte)."""
    with st.form(f"reset_{key}", border=False):
        u = st.text_input("Identifiant", autocomplete="username")
        code = st.text_input("Code de secours", placeholder="ABCD-EFGH-JKMN-PQRS", autocomplete="off",
                             help="Il vous a été donné à la création du compte.")
        p1 = st.text_input("Nouveau mot de passe", type="password", autocomplete="new-password",
                           help="8 caractères au moins, avec une lettre et un chiffre.")
        p2 = st.text_input("Le même, une deuxième fois", type="password", autocomplete="new-password")
        if not st.form_submit_button("Changer le mot de passe", width="stretch"):
            return False
    try:
        acc = Accounts()
        errs = acc.reset_password(u, code, p1, p2)
        for e in errs:
            st.error(e)
        if not errs:
            name = u.strip().lower()
            enter(name)
            st.session_state["recovery_code"] = acc.new_recovery_code(name)      # l'ancien code a servi
            return True
    except BackendUnavailable as exc:
        st.error(str(exc))
    return False


def login_form(key: str) -> bool:
    """Vrai si la connexion vient de réussir (ou si le compte vient d'être retrouvé)."""
    done = _login(key)
    with st.expander("Mot de passe oublié ?"):
        return _reset_form(key) or done


def _login(key: str) -> bool:
    with st.form(f"login_{key}", border=False):
        u = st.text_input("Identifiant", autocomplete="username")
        p = st.text_input("Mot de passe", type="password", autocomplete="current-password")
        keep = st.checkbox("Rester connecté sur cet appareil", value=True)
        if not st.form_submit_button("Se connecter", type="primary", width="stretch"):
            return False
    if not u or not p:
        st.error("Remplissez l'identifiant et le mot de passe.")
        return False
    try:
        r = Accounts().login(u, p)
        if r.ok:
            enter(r.username, keep)
            return True
        st.error(r.message)
    except BackendUnavailable as exc:
        st.error(str(exc))
    return False


def signup_form(key: str, label: str = "Créer mon compte") -> bool:
    """Vrai si le compte vient d'être créé (et la session ouverte)."""
    with st.form(f"signup_{key}", border=False):
        name = st.text_input("Votre prénom", max_chars=80)
        u = st.text_input("Identifiant", placeholder="ex. fatima.c", autocomplete="username")
        p1 = st.text_input("Mot de passe", type="password", help="8 caractères au moins, avec une lettre et un chiffre.",
                           autocomplete="new-password")
        p2 = st.text_input("Le même, une deuxième fois", type="password", autocomplete="new-password")
        if not st.form_submit_button(label, type="primary", width="stretch"):
            return False
    try:
        errs = Accounts().create(u, p1, p2, name)
        for e in errs:
            st.error(e)
        if not errs:
            name = u.strip().lower()
            enter(name)
            st.session_state["recovery_code"] = Accounts().new_recovery_code(name)
            return True
    except BackendUnavailable as exc:
        st.error(str(exc))
    return False
