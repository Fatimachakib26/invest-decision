"""Formats français : espace pour les milliers, virgule décimale, dates jour/mois/année."""
from __future__ import annotations

import re

import pandas as pd


def money(x: float, ccy: str, d: int = 0) -> str:
    x = 0.0 if round(x, d) == 0 else x          # jamais « −0 »
    s = f"{x:,.{d}f}".replace(",", "\u00a0").replace(".", ",")
    return f"{s.replace('-', '−')}\u00a0{ccy}"


def fr(s: str) -> str:
    """Espaces insécables de la typographie française : « : », « ? » ou « » » ne passent jamais seuls à la ligne."""
    for mark in (":", ";", "?", "!", "»", "%"):
        s = s.replace(f" {mark}", f"\u00a0{mark}")
    return s.replace("« ", "«\u00a0")


def day(d) -> str:
    """Date en clair : 24/12/2026, à partir d'une date ou du texte 2026-12-24…"""
    return f"{pd.Timestamp(str(d)[:10]):%d/%m/%Y}"


def ago(n: int) -> str:
    return "aujourd'hui" if n <= 0 else "hier" if n == 1 else f"il y a {n} jours"


def pct(x: float, d: int = 1, signed: bool = False) -> str:
    x = 0.0 if round(x * 100, d) == 0 else x                # jamais « −0,0 % »
    s = f"{x * 100:{'+' if signed else ''}.{d}f}".replace(".", ",").replace("-", "−")
    return f"{s} %"


def sources_text(d: dict | None, demo: bool = False) -> str:
    """Origine des cours utilisés, ex. « Tiingo (cours), Frankfurter (change) »."""
    if demo:
        return "données fictives (démo)"
    prov = (d or {}).get("fournisseurs") or {}
    px = sorted({v for t, v in prov.items() if not t.endswith("=X")})
    fx = sorted({v for t, v in prov.items() if t.endswith("=X")})
    if px and px == fx:
        return f"{', '.join(px)} (cours et change)"
    parts = ([f"{', '.join(px)} (cours)"] if px else []) + ([f"{', '.join(fx)} (change)"] if fx else [])
    return ", ".join(parts) or "source en ligne"


def parse_date(x) -> pd.Timestamp:
    """Date saisie ou importée. « 03/04/2026 » est le 3 avril (usage français), jamais le 4 mars.
    Lève ValueError si la date est absente ou illisible."""
    text = str(x).strip() if x is not None else ""
    d = pd.to_datetime(text, dayfirst=re.match(r"\d{1,2}[/.-]", text) is not None) if text else pd.NaT
    if pd.isna(d):
        raise ValueError("date absente")
    return d
