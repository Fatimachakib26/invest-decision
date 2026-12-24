"""Plus : ce qui sert à tous d'abord, puis l'espace expert, séparé et annoncé."""
from __future__ import annotations

import streamlit as st

from components.investor_ui import disclaimer
from components.simple_ui import text, title
from components.theme import html

V, L = "views/investor/", "views/"
MAIN = [(V + "simulator.py", "Et si… ?", "Changez un montant ou une durée et voyez l'effet.", ":material/tune:"),
        (V + "compare.py", "Comparer", "Deux placements côte à côte.", ":material/compare_arrows:"),
        (V + "portfolio.py", "Mes achats", "Notez ce que vous avez vraiment acheté.", ":material/account_balance_wallet:"),
        (V + "follow.py", "Mes plans", "Changez un versement ou une durée.", ":material/flag:"),
        (V + "markets_page.py", "La bourse aujourd'hui", "Ce qui monte et ce qui baisse.", ":material/show_chart:"),
        (V + "glossary.py", "Les mots expliqués", "Action, panier, risque… avec un exemple.", ":material/menu_book:")]
SMALL = [(V + "news_page.py", "Actualités", ":material/newspaper:"),
         (V + "example.py", "Un exemple pas à pas", ":material/visibility:"),
         (V + "presentation.py", "Présentation du projet", ":material/slideshow:")]
# Titre en clair, puis le nom technique
EXPERT = {
    "Étudier un plan ou un placement": [
        (V + "journey.py", "Mon plan, avec tous les réglages", "Analyse détaillée", ":material/query_stats:"),
        (V + "decision_help.py", "Ce placement est-il pour moi ?", "Synthèse et note", ":material/fact_check:"),
        (V + "explorer.py", "Chercher ou ajouter un placement", "Recherche, import de cours", ":material/search:"),
        (V + "dashboard.py", "Tout sur un seul écran", "Tableau de bord complet", ":material/space_dashboard:"),
        (V + "method.py", "Comment tout est calculé", "Méthode et hypothèses", ":material/calculate:")],
    "Laboratoire de recherche (méthode de Markowitz)": [
        (L + "dashboard.py", "La méthode marche-t-elle ?", "Vue d'ensemble", ":material/science:"),
        (L + "optimization.py", "Trouver le meilleur mélange", "Frontière efficiente", ":material/ssid_chart:"),
        (L + "backtesting.py", "Et si j'avais investi avant ?", "Test rétrospectif", ":material/history:"),
        (L + "risk_analysis.py", "Combien peut-on perdre ?", "Analyse des risques", ":material/warning:"),
        (L + "portfolios.py", "Un mélange à la loupe", "Portefeuilles", ":material/pie_chart:"),
        (L + "comparator.py", "Comparer plusieurs mélanges", "Comparateur", ":material/balance:"),
        (L + "indicators.py", "Chaque chiffre expliqué", "Indicateurs", ":material/functions:"),
        (L + "asset_analysis.py", "Une entreprise à la loupe", "Analyse d'un actif, comptes officiels", ":material/insights:"),
        (L + "settings.py", "Réglages du laboratoire", "Paramètres", ":material/settings:"),
        (L + "sources.py", "D'où viennent les données ?", "Sources et méthodologie", ":material/library_books:")],
}
with st.container(key="wide_tools"):
    title("Plus d'outils", "Rien ici n'est nécessaire pour faire votre plan.")
    with st.container(key="tools_main"):
        for path, name, what, icon in MAIN:
            st.page_link(path, label=f"**{name}** {what}", icon=icon)
    with st.container(key="links_tools", horizontal=True):
        for path, label, icon in SMALL:
            st.page_link(path, label=label, icon=icon)
    html('<h2 class="m-panel x-title">Espace expert</h2>')
    text("Ces pages utilisent des mots techniques. Chacune commence par une explication simple.")
    for i, (group, items) in enumerate(EXPERT.items()):
        with st.expander(group), st.container(key=f"more_{i}"):
            for path, name, technical, icon in items:
                st.page_link(path, label=f"**{name}** {technical}", icon=icon)
    disclaimer()
