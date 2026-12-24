"""
Invest Décision — point d'entrée.

Lancement :  streamlit run app.py

Rôle de ce fichier :
  1. configurer la page et appliquer le thème (CSS + template Plotly) ;
  2. initialiser l'état de session (paramètres utilisateur, statut des données) ;
  3. reprendre la session du navigateur, sinon afficher l'accueil public ;
  4. déclarer les pages (3 entrées de menu et le compte, le reste dans « Plus d'outils ») ;
  5. exécuter la page sélectionnée.
"""
from __future__ import annotations

import streamlit as st

from backend.db import BackendUnavailable
from backend.jobs import start_daily_alerts
from components.account_forms import show_recovery_code
from components.pwa import render_head
from components.session import render_cookie, restore
from components.sidebar import render_nav
from components.theme import apply_theme
from config import APP_NAME, LOGO_PATH, AppParams
from core.investor.accounts import Accounts

st.set_page_config(
    page_title=f"{APP_NAME} · Aide à la décision d'investissement",
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else "💠",
    layout="wide",
    initial_sidebar_state="auto",
)
apply_theme()
render_head()


def init_state() -> None:
    """Valeurs initiales, créées une seule fois par session utilisateur."""
    st.session_state.setdefault("params", AppParams())
    st.session_state.setdefault("data_status", {"state": "idle", "fetched_at": None, "source": None})


init_state()

V = "views/investor/"
HOME = st.Page(V + "home.py", title="Accueil", icon=":material/home:", default=True)
PLAN = st.Page(V + "plan.py", title="Mon plan", icon=":material/flag:")
MAIN = [HOME, PLAN, st.Page(V + "assets.py", title="Placements", icon=":material/category:")]
ACCOUNT = st.Page(V + "account.py", title="Mon compte", icon=":material/person:")
TOOLS = st.Page(V + "tools.py", title="Plus d'outils", icon=":material/apps:")
# Pages avancées : rangées dans « Plus d'outils », jamais dans le menu
ADVANCED = {"follow": "Mes plans", "portfolio": "Mes achats", "simulator": "Et si… ?", "compare": "Comparer",
            "journey": "Mon plan, avec tous les réglages", "decision_help": "Ce placement est-il pour moi ?",
            "explorer": "Chercher un placement", "dashboard": "Tableau de bord complet",
            "markets_page": "La bourse aujourd'hui", "news_page": "Actualités", "glossary": "Les mots expliqués",
            "example": "Exemple", "method": "Comment tout est calculé",
            "presentation": "Présentation du projet"}
# Laboratoire Markowitz : l'optimisation, les tests hors échantillon et les risques, sur des actions réelles
LAB = {"dashboard": "Vue d'ensemble", "optimization": "Frontière efficiente", "backtesting": "Test rétrospectif",
       "risk_analysis": "Analyse des risques", "portfolios": "Portefeuilles", "comparator": "Comparateur",
       "indicators": "Indicateurs", "asset_analysis": "Analyse d'un actif", "settings": "Paramètres",
       "sources": "Sources et méthodologie"}

# 1. Reconnexion automatique (cookie), sinon page d'accueil publique
if not st.session_state.get("authenticated") and not restore():
    if st.session_state.pop("_db_down", False):
        st.error("Votre compte est momentanément inaccessible. Vos données enregistrées ne sont pas touchées : "
                 "rechargez la page dans une minute.", icon=":material/cloud_off:")
    private = ["home", "plan", "assets", "account", "tools", *(k for k in ADVANCED if k != "presentation"),
               *(f"labo_{k}" for k in LAB)]
    # Une adresse interne ouverte sans session mène à l'accueil, pas à « Page not found »
    st.navigation([st.Page(V + "login.py", title="Accueil", default=True),
                   *[st.Page(V + "login.py", title="Accueil", url_path=u) for u in private],
                   st.Page(V + "presentation.py", title="Présentation du projet")], position="hidden").run()
    render_cookie()
    st.stop()

# 2. Espace investisseur : trois entrées et le compte, le reste dans « Plus d'outils »
extra = {k: st.Page(f"{V}{k}.py", title=t) for k, t in ADVANCED.items()}
extra |= {f"labo_{k}": st.Page(f"views/{k}.py", title=t, url_path=f"labo_{k}") for k, t in LAB.items()}
current = st.navigation([*MAIN, ACCOUNT, TOOLS, *extra.values()], position="hidden")
if st.session_state.pop("landing", False):
    user = st.session_state.get("user")
    has_plan = bool(user and Accounts().plans(user))
    st.switch_page(HOME if has_plan else PLAN)
start_daily_alerts()
render_nav(MAIN, ACCOUNT, TOOLS, current)
if current.url_path in extra:
    st.page_link(TOOLS, label="Tous les outils", icon=":material/arrow_back:")
if st.session_state.get("recovery_code"):               # compte créé ou retrouvé : à noter tout de suite
    show_recovery_code()
try:
    current.run()
except BackendUnavailable as exc:
    st.error(f"{exc} Vos données déjà enregistrées ne sont pas touchées.", icon=":material/cloud_off:")
render_cookie()
