"""Plus d'outils : tout ce qui n'est pas nécessaire pour décider, rangé au même endroit."""
from __future__ import annotations

import streamlit as st

from components.investor_ui import disclaimer
from components.theme import html

V = "views/investor/"
GROUPS = {
    "Suivre": [("follow.py", "Modifier et suivre mes plans", ":material/monitoring:"),
               ("portfolio.py", "Noter mes achats réels", ":material/account_balance_wallet:")],
    "Simuler et comparer": [("simulator.py", "Simulateur", ":material/tune:"),
                            ("compare.py", "Comparer des placements", ":material/compare_arrows:"),
                            ("journey.py", "Analyse détaillée de mon plan", ":material/query_stats:"),
                            ("decision_help.py", "Synthèse d'un placement", ":material/fact_check:"),
                            ("explorer.py", "Recherche avancée", ":material/search:")],
    "Marchés": [("dashboard.py", "Tableau de bord complet", ":material/space_dashboard:"),
                ("markets_page.py", "Graphiques des marchés", ":material/candlestick_chart:"),
                ("news_page.py", "Actualités", ":material/newspaper:")],
    "Comprendre": [("glossary.py", "Glossaire", ":material/menu_book:"),
                   ("example.py", "Exemple pas à pas", ":material/visibility:"),
                   ("method.py", "Méthode et calculs", ":material/calculate:"),
                   ("presentation.py", "Présentation du projet", ":material/slideshow:")],
}
with st.container(key="wide_tools"):
    html('<h1 class="s-h1 sm">Plus d\'outils</h1><p class="s-lead">Pour aller plus loin. Rien ici n\'est nécessaire '
         'pour faire votre plan.</p>')
    with st.container(key="grid_tools"):
        for title, items in GROUPS.items():
            with st.container(border=True, key=f"tools_{title.split()[0].lower()}"):
                html(f'<h2 class="m-panel">{title}</h2>')
                for path, label, icon in items:
                    st.page_link(V + path, label=label, icon=icon)
    disclaimer()
