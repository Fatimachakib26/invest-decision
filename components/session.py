"""Session du navigateur : connexion conservée après un rechargement (cookie), entrée et sortie du compte."""
from __future__ import annotations

import streamlit as st

from backend.auth import SESSION_DAYS
from backend.db import BackendUnavailable
from core.investor.accounts import Accounts

COOKIE = "invest_session"
STATE = ("authenticated", "user", "user_name", "inv", "demo", "_saved_draft", "home_mode", "_token", "want_save",
         "guest_tx", "guest_watch", "recovery_code")


def _queue_cookie(value: str, max_age: int) -> None:
    st.session_state["_cookie"] = (value, max_age)


def render_cookie() -> None:
    """Écrit le cookie en attente. Le jeton (caractères sûrs pour une adresse) n'est jamais affiché."""
    pending = st.session_state.pop("_cookie", None)
    if pending:
        value, age = pending
        st.html(f"<script>document.cookie = '{COOKIE}={value}; path=/; max-age={age}; SameSite=Lax'"
                " + (location.protocol === 'https:' ? '; Secure' : '');</script>", unsafe_allow_javascript=True)


def _load(user: str, name: str) -> None:
    """Ouvre la session Streamlit et reprend le questionnaire en cours, s'il y en a un."""
    acc = Accounts()
    st.session_state.update(user=user, user_name=name, authenticated=True)
    st.session_state.setdefault("demo", False)
    draft = acc.draft(user)
    if draft and not st.session_state.get("inv", {}).get("answers"):
        draft.pop("sauve_le", None)
        st.session_state["inv"] = draft


def enter(user: str, remember: bool = True) -> None:
    """Après une connexion ou une inscription réussie."""
    acc = Accounts()
    _load(user, acc.display_name(user))
    if remember:
        token = acc.open_session(user)
        st.session_state["_token"] = token
        _queue_cookie(token, SESSION_DAYS * 86400)
    st.session_state.pop("signed_out", None)


def enter_guest(demo: bool = False) -> None:
    st.session_state.update(user=None, user_name="Invité", authenticated=True, demo=demo)


def restore() -> bool:
    """Reconnexion automatique avec le cookie. Vrai si une session a été retrouvée."""
    if st.session_state.get("signed_out"):          # le cookie lu au chargement peut être encore visible
        return False
    token = st.context.cookies.get(COOKIE)
    if not token:
        return False
    try:
        acc = Accounts()
        user = acc.resume_session(token)
        if not user:
            return False
        _load(user, acc.display_name(user))
    except BackendUnavailable:
        st.session_state["_db_down"] = True         # sinon le visiteur croirait son compte perdu
        return False
    st.session_state["_token"] = token
    return True


def leave() -> None:
    """Déconnexion : le jeton est révoqué dans la base et le cookie effacé."""
    token = st.session_state.get("_token") or st.context.cookies.get(COOKIE)
    try:
        Accounts().close_session(token)
    except BackendUnavailable:
        pass
    for k in STATE:
        st.session_state.pop(k, None)
    for k in [k for k in st.session_state if str(k).startswith(("q_", "w_", "sit_", "s_"))]:
        del st.session_state[k]
    st.session_state["signed_out"] = True
    _queue_cookie("", 0)
