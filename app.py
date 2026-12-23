"""
Invest Décision — point d'entrée.

Lancement :  streamlit run app.py

Rôle de ce fichier :
  1. configurer la page et appliquer le thème (CSS + template Plotly) ;
  2. initialiser l'état de session (paramètres utilisateur, statut des données) ;
  3. page de connexion tant que l'investisseur n'est pas connecté ;
  4. déclarer les pages de l'espace investisseur avec st.navigation
     (menu natif masqué) et afficher la sidebar personnalisée ;
  5. exécuter la page sélectionnée.
"""
from __future__ import annotations

import streamlit as st

from components.sidebar import render_sidebar
from components.theme import apply_theme
from config import APP_NAME, LOGO_PATH, AppParams

st.set_page_config(
    page_title=f"{APP_NAME} · Aide à la décision d'investissement",
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else "💠",
    layout="wide",
    initial_sidebar_state="auto",
)
apply_theme()


def init_state() -> None:
    """Valeurs initiales, créées une seule fois par session utilisateur."""
    st.session_state.setdefault("params", AppParams())
    st.session_state.setdefault("data_status", {"state": "idle", "fetched_at": None, "source": None})


init_state()

# 1. Pas encore connecté : seule la page d'accueil (connexion) est accessible
if not st.session_state.get("authenticated"):
    # Les adresses des pages connectées (ex. après un rechargement, qui ferme la session) mènent à l'accueil
    # au lieu d'un message « Page not found ».
    private = ["dashboard", "journey", "follow", "markets_page", "news_page", "example", "glossary", "method",
               "simulator", "portfolio", "explorer", "compare", "decision_help"]
    st.navigation([st.Page("views/investor/login.py", title="Accueil", icon=":material/login:", default=True),
                   *[st.Page("views/investor/login.py", title="Accueil", url_path=u) for u in private],
                   st.Page("views/investor/presentation.py", title="Présentation du projet",
                           icon=":material/slideshow:")],
                  position="hidden").run()
    st.stop()

# 2. Espace investisseur uniquement (parcours guidé, suivi, actualités, glossaire)
SECTIONS = {
    "Accueil": [
        st.Page("views/investor/dashboard.py", title="Tableau de bord", icon=":material/space_dashboard:",
                default=True),
    ],
    "1 · Mon profil": [
        st.Page("views/investor/journey.py", title="Mon parcours", icon=":material/explore:"),
    ],
    "2 · Découvrir les placements": [
        st.Page("views/investor/explorer.py", title="Placements", icon=":material/search:"),
        st.Page("views/investor/compare.py", title="Comparer", icon=":material/compare_arrows:"),
    ],
    "3 · Ma synthèse": [
        st.Page("views/investor/decision_help.py", title="Synthèse", icon=":material/fact_check:"),
    ],
    "Simulation": [
        st.Page("views/investor/simulator.py", title="Simulateur", icon=":material/tune:"),
    ],
    "Aide": [
        st.Page("views/investor/example.py", title="Démonstration", icon=":material/visibility:"),
        st.Page("views/investor/glossary.py", title="Glossaire", icon=":material/menu_book:"),
        st.Page("views/investor/method.py", title="Méthode et calculs", icon=":material/calculate:"),
        st.Page("views/investor/presentation.py", title="Présentation du projet", icon=":material/slideshow:"),
    ],
    "Pour aller plus loin": [
        st.Page("views/investor/markets_page.py", title="Marchés", icon=":material/candlestick_chart:"),
        st.Page("views/investor/news_page.py", title="Actualités", icon=":material/newspaper:"),
    ],
}
# Suivi d'investissements existants : retiré du menu (pages conservées, accessibles par lien direct)
HIDDEN = [st.Page("views/investor/portfolio.py", title="Portefeuille réel", icon=":material/account_balance_wallet:"),
          st.Page("views/investor/follow.py", title="Mes plans", icon=":material/monitoring:")]
INVEST = [pg for pages in SECTIONS.values() for pg in pages] + HIDDEN

current = st.navigation(INVEST, position="hidden")
if st.session_state.pop("landing", None) == "journey" and current.url_path != "journey":
    st.switch_page("views/investor/journey.py")
render_sidebar(SECTIONS)
current.run()
