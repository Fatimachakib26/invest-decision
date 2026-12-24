"""Configuration : variables d'environnement d'abord, puis secrets Streamlit. Aucune valeur secrète dans le code."""
from __future__ import annotations

import os

NAMES = ("DATABASE_URL", "TIINGO_API_KEY", "TWELVE_DATA_API_KEY", "SEC_CONTACT",
         "QI_SMTP_HOST", "QI_SMTP_PORT", "QI_SMTP_USER", "QI_SMTP_PASSWORD", "QI_SMTP_FROM")


def get(name: str, default: str = "") -> str:
    """Valeur d'un réglage, ou `default` s'il est absent."""
    value = os.environ.get(name)
    if value:
        return value.strip()
    try:
        import streamlit as st
        return str(st.secrets.get(name, default)).strip()
    except Exception:           # pas de fichier de secrets, ou exécution hors Streamlit
        return default


def database_url() -> str | None:
    """Adresse de la base, au format attendu par SQLAlchemy avec le pilote psycopg 3."""
    url = get("DATABASE_URL")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url or None
