"""Mon compte : alertes, sécurité, données."""
from __future__ import annotations

import json
from datetime import date
from urllib.parse import urlsplit

import streamlit as st

from backend.db import dumps
from components.account_forms import login_form, signup_form
from components.investor_ui import disclaimer
from components.session import enter, leave
from components.simple_ui import title
from core.investor.accounts import Accounts
from core.investor.notify import send_email, smtp_config

ss = st.session_state
user = ss.get("user")
acc = Accounts()


def data_mode() -> None:
    demo = st.toggle("Utiliser des données fictives", value=bool(ss.get("demo")),
                     help="Pour essayer sans connexion aux marchés. Les montants affichés sont alors inventés.")
    if demo != bool(ss.get("demo")):
        ss["demo"] = demo
        st.rerun()


def guest() -> None:
    title("Gardez votre plan", "Un compte enregistre votre plan et vos réponses.")
    with st.container(border=True):
        new, old = st.tabs(["Créer un compte", "J'ai déjà un compte"])
        with new:
            done = signup_form("account")
        with old:
            done = login_form("account") or done
        if done:
            st.switch_page("views/investor/home.py")
    data_mode()
    st.button("Quitter", on_click=leave, type="tertiary", icon=":material/logout:")


def alerts() -> None:
    s = acc.alert_settings(user)
    with st.form("alerts", border=False):
        email = st.text_input("Adresse e-mail", s["email"], placeholder="vous@exemple.com", autocomplete="email")
        on = st.toggle("Me prévenir si mon plan demande une action", value=s["actif"])
        if st.form_submit_button("Enregistrer", type="primary"):
            errs = acc.set_alerts(user, email, on)
            for e in errs:
                st.error(e)
            if not errs:
                st.success("Réglage enregistré.")
    if smtp_config() is None:
        st.caption("L'envoi d'e-mails n'est pas encore activé sur ce site : votre réglage est gardé et servira dès qu'il le sera.")
    elif s["email"] and st.button("Envoyer un e-mail de test"):
        try:
            send_email(s["email"], "[Invest Décision] E-mail de test", "Les alertes par e-mail fonctionnent.\n")
            st.success("E-mail de test envoyé.")
        except Exception as exc:                       # réseau, identifiants SMTP refusés…
            st.error(f"Envoi impossible : {exc}")


def security() -> None:
    with st.form("password", border=False, clear_on_submit=True):
        cur = st.text_input("Mot de passe actuel", type="password", autocomplete="current-password")
        n1 = st.text_input("Nouveau mot de passe", type="password", autocomplete="new-password")
        n2 = st.text_input("Le même, une deuxième fois", type="password", autocomplete="new-password")
        if st.form_submit_button("Changer le mot de passe"):
            errs = acc.change_password(user, cur, n1, n2)
            for e in errs:
                st.error(e)
            if not errs:
                enter(user, remember="_token" in ss)          # les autres appareils sont déconnectés
                st.success("Mot de passe changé. Vos autres appareils ont été déconnectés.")


def recovery() -> None:
    st.write("Ce code vous rend votre compte si vous oubliez votre mot de passe. "
             + ("Vous en avez déjà un. En créer un autre annule l'ancien." if acc.has_recovery_code(user) else
                "**Vous n'en avez pas encore.**"))
    with st.form("recovery", border=False, clear_on_submit=True):
        pw = st.text_input("Mot de passe actuel", type="password", autocomplete="current-password", key="rec_pw")
        if st.form_submit_button("Créer un code de secours"):
            check = acc.login(user, pw)
            if check.ok:
                ss["recovery_code"] = acc.new_recovery_code(user)
                st.rerun()
            st.error(check.message if check.locked else "Mot de passe incorrect.")


def my_data() -> None:
    st.download_button("Télécharger toutes mes données", lambda: json.dumps(json.loads(dumps(acc.export(user))), ensure_ascii=False, indent=1),
                       file_name=f"mes_donnees_{date.today():%Y%m%d}.json", mime="application/json")
    with st.popover("Supprimer mon compte"):
        st.write("Vos plans, vos achats notés et vos réglages seront effacés définitivement.")
        with st.form("delete", border=False):
            pw = st.text_input("Mot de passe", type="password", key="del_pw")
            sure = st.form_submit_button("Supprimer définitivement", type="primary")
        if sure:
            errs = acc.delete_account(user, pw)
            for e in errs:
                st.error(e)
            if not errs:
                leave()
                st.rerun()


with st.container(key="narrow_account"):
    if not user:
        guest()
    else:
        title("Mon compte", f"Connecté : {user}")
        with st.expander("Alertes par e-mail", icon=":material/notifications:"):
            alerts()
        with st.expander("Mot de passe", icon=":material/lock:"):
            security()
        with st.expander("Code de secours", icon=":material/key:"):
            recovery()
        with st.expander("Mes données", icon=":material/folder:"):
            my_data()
        if not acc.db.permanent:
            local = urlsplit(st.context.url or "").hostname in ("localhost", "127.0.0.1")
            st.caption("Vos données sont enregistrées sur cet ordinateur, dans le dossier de l'application." if local else
                       "Les comptes sont enregistrés dans un fichier de ce serveur : ils peuvent être perdus s'il redémarre. "
                       "Téléchargez vos données pour en garder une copie.")
        data_mode()
        st.button("Se déconnecter", on_click=leave, icon=":material/logout:")
    disclaimer()
