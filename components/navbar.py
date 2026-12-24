"""Barre supérieure : titre de page, statut des données, actualisation."""
from __future__ import annotations

from datetime import datetime

import streamlit as st

from components.data_service import request_refresh
from components.simple_ui import expert_intro
from components.theme import html

# Pages du laboratoire : la question en clair, ce que la page apporte à l'investissement, les mots à connaître
INTRO = {
    "Tableau de bord": ("La méthode marche-t-elle ?", "On répartit de l'argent avec la méthode de Markowitz, puis on regarde son "
                        "rendement sur des années qu'elle n'a pas vues. On le compare à une répartition toute simple : la même somme partout.",
                        ("Markowitz", "Test sur le passé", "Ratio de Sharpe")),
    "Optimisation Markowitz": ("Trouver le meilleur mélange", "Pour chaque niveau de risque, cette page cherche la répartition qui a le "
                               "rendement attendu le plus élevé.", ("Frontière efficiente", "Volatilité", "Corrélation", "Ratio de Sharpe")),
    "Test rétrospectif": ("Et si j'avais investi avant ?", "On refait le passé : on choisit une répartition avec d'anciens cours, puis on "
                          "mesure le rendement réellement obtenu ensuite, frais compris.", ("Test sur le passé", "Rééquilibrage", "Ratio de Sharpe")),
    "Analyse du risque": ("Combien peut-on perdre ?", "Cette page mesure les pertes possibles : un mauvais jour, une mauvaise année, une "
                          "crise comme 2008 ou 2020.", ("VaR", "Pire baisse", "Bêta", "Monte-Carlo")),
    "Portefeuilles": ("Un mélange à la loupe", "Choisissez une répartition : vous verrez son rendement, son risque et ce qu'apporte chaque "
                      "action.", ("Portefeuille", "Diversification", "Pire baisse")),
    "Comparateur": ("Comparer plusieurs mélanges", "Les mêmes mesures de rendement et de risque pour chaque répartition, côte à côte.",
                    ("Rendement", "Volatilité", "Ratio de Sharpe")),
    "Indicateurs": ("Chaque chiffre expliqué", "Choisissez une mesure : à quoi elle sert, comment elle se calcule, et ce qu'elle dit de "
                    "votre rendement ou de votre risque.", ("Ratio de Sharpe", "Bêta", "VaR")),
    "Actifs": ("Une entreprise à la loupe", "Le cours, le risque et les comptes officiels d'une entreprise : ses ventes, son bénéfice, et "
               "si son action est chère.", ("PER", "Marge nette", "Capitalisation", "Dividende")),
    "Paramètres": ("Régler le laboratoire", "Choisissez les actions, les années et les règles utilisées par les pages d'expert. Ces réglages "
                   "ne changent pas « Mon plan ».", ()),
    "Sources et méthodologie": ("D'où viennent les données ?", "L'origine de chaque chiffre, les formules et les limites du calcul.", ()),
}

# Statuts possibles des données (renseignés par core/data_loader à l'étape 2)
_STATUS = {
    "idle": ("idle", "Données non chargées"),
    "live": ("live", "Cours à jour"),
    "cache": ("cache", "Données en cache"),
    "error": ("error", "Échec du téléchargement"),
}


def render_navbar(title: str, subtitle: str = "") -> bool:
    """Affiche la barre supérieure. Retourne True si « Actualiser » est cliqué."""
    question, answer, terms = INTRO.get(title, (title, "", ()))
    status = st.session_state.get("data_status", {"state": "idle", "fetched_at": None})
    dot, label = _STATUS.get(status.get("state", "idle"), _STATUS["idle"])
    fetched_at: datetime | None = status.get("fetched_at")
    stamp = fetched_at.strftime("%d/%m/%Y %H:%M") if fetched_at else "—"

    left, right, btn = st.columns([5, 4.2, 1.9], vertical_alignment="center")
    with left:
        html(f"""
            <div class="qi-navbar-title">
              <span class="qi-page-title">{question}</span>
              <span class="qi-page-sub">{title}{f" · {subtitle}" if subtitle else ""}</span>
            </div>
            """)
    with right:
        html(f"""
            <div class="qi-navbar-right">
              <span class="qi-pill"><span class="qi-dot {dot}"></span>{label}</span>
              <span class="qi-pill">Mise à jour : {stamp}</span>
            </div>
            """)
    with btn:
        # on_click s'exécute avant la réexécution : app.py retélécharge alors les données
        clicked = st.button("⟳ Actualiser", key=f"refresh_{title}", width="stretch",
                            on_click=request_refresh, help="Télécharger de nouveau les cours")
    if answer:
        expert_intro("En clair", answer, terms)
    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    return clicked
