"""Application installable : icône sur l'écran d'accueil du téléphone ou du bureau, ouverture sans barre d'adresse."""
from __future__ import annotations

import streamlit as st

_HEAD = """<script>
if (!document.querySelector('link[rel="manifest"]')) {
  const add = (tag, attrs) => document.head.appendChild(Object.assign(document.createElement(tag), attrs));
  add('link', {rel: 'manifest', href: '/app/static/manifest.json'});
  add('link', {rel: 'apple-touch-icon', href: '/app/static/apple-touch-icon.png'});
  add('meta', {name: 'theme-color', content: '#0A2A1F'});
  add('meta', {name: 'apple-mobile-web-app-title', content: 'Invest'});
  document.documentElement.lang = 'fr';
}
</script>"""


def render_head() -> None:
    """Ajoute le manifeste à la page (une seule fois par chargement)."""
    st.html(_HEAD, unsafe_allow_javascript=True)
