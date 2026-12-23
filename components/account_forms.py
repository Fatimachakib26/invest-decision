"""Formulaires de connexion et d'inscription, communs à l'accueil, au plan et à la page Mon compte."""
from __future__ import annotations

import streamlit as st

from backend.db import BackendUnavailable
from components.session import enter
from core.investor.accounts import Accounts


def login_form(key: str) -> bool:
    """Vrai si la connexion vient de réussir."""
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
            enter(u.strip().lower())
            return True
    except BackendUnavailable as exc:
        st.error(str(exc))
    return False
