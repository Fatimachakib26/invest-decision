"""Formats français : espace pour les milliers, virgule décimale."""
from __future__ import annotations


def money(x: float, ccy: str, d: int = 0) -> str:
    x = 0.0 if round(x, d) == 0 else x          # jamais « −0 »
    s = f"{x:,.{d}f}".replace(",", "\u00a0").replace(".", ",")
    return f"{s.replace('-', '−')}\u00a0{ccy}"


def pct(x: float, d: int = 1, signed: bool = False) -> str:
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
