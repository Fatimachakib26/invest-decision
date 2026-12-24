"""
Briques d'interface du parcours investisseur : assistant, barre de progression,
formats français, données en cache.
"""
from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from components.theme import html
from core.investor import formats

money, pct, sources_text = formats.money, formats.pct, formats.sources_text   # partagés avec les pages

# --------------------------------------------------------------------------- #
# Assistant et aides
# --------------------------------------------------------------------------- #
def plan_names(plans: list[dict]) -> dict[str, str]:
    """Nom de chaque plan enregistré. Deux plans semblables reçoivent un numéro, pour pouvoir choisir l'un ou l'autre."""
    out: dict[str, str] = {}
    for p in plans:
        d = p["enregistre_le"]
        name = f"Plan du {d[8:10]}/{d[5:7]}/{d[:4]} · {p['profil']} · {money(p['initial'], p['devise'])}"
        same = sum(v.split(" · n° ")[0] == name for v in out.values())
        out[p["id"]] = f"{name} · n° {same + 1}" if same else name
    return out


def assistant(*messages: str, alerts: list[str] | None = None, tips: list[str] | None = None) -> None:
    """Bulle de l'assistant : explications, conseils et alertes de l'étape."""
    with st.chat_message("assistant", avatar=":material/explore:"):
        for m in messages:
            st.markdown(m)
        for a in alerts or []:
            st.warning(a, icon=":material/warning:")
        for t in tips or []:
            st.info(t, icon=":material/lightbulb:")


def why(body: str, title: str | None = None) -> None:
    with st.expander(title or "Pourquoi cette proposition ?"):
        st.markdown(body)


def progress(step: int, labels: list[str]) -> None:
    n = len(labels)
    st.progress((step + 1) / n, text=f"Étape {step + 1} sur {n} · {labels[step]}")
    chips = "".join(
        f'<span class="qi-step {"done" if i < step else "cur" if i == step else ""}">{i + 1}. {lab}</span>'
        for i, lab in enumerate(labels))
    html(f'<div class="qi-steps">{chips}</div>')


def words(*terms: str) -> None:
    """Glossaire intégré : chaque mot difficile de l'écran s'ouvre en un clic, sans quitter la page."""
    from core.investor.glossary import define
    cols = st.columns(len(terms) + 1)
    cols[0].caption("Mots de cet écran :")
    for col, t in zip(cols[1:], terms):
        with col.popover(t, width="stretch"):
            st.markdown(f"**{t}** — {define(t)}")


def demo_banner() -> None:
    if st.session_state.get("demo"):
        st.warning("**Mode démo** : données fictives.", icon=":material/science:")


def data_banner(d: dict | None) -> None:
    """Qualité des données, toujours au même endroit : statut simple, date de mise à jour, période observée."""
    from core.investor.insights import data_status
    if d is None:
        st.error("Données indisponibles : les résultats ne peuvent pas être calculés pour le moment.", icon=":material/cloud_off:")
        return
    q = data_status(d["sources"], d["prix"].index[0], d["prix"].index[-1])
    extra = []
    if q["kind"] == "old" and q["label"].startswith("Données anciennes"):
        extra.append(f"dernier cours il y a {q['age']} jours")
    if d.get("exclus"):
        extra.append(f"indisponibles : {', '.join(d['exclus'])}")
    if "MONE.MA" in d["prix"]:
        extra.append("placement monétaire MAD simulé")
    html(f'<div class="qi-dq"><span class="qi-pill {q["kind"]}">{q["label"]}</span>'
         f'Mise à jour : <b>{q["last"]:%d/%m/%Y}</b> · Période observée : <b>{q["first"]:%m/%Y} – {q["last"]:%m/%Y}</b> '
         f'({q["years"]:.0f} ans)' + (" · " + " · ".join(extra) if extra else "") + "</div>")


def signed(text: str) -> str:
    """Écart pour st.metric : Streamlit ne reconnaît une baisse (flèche, couleur) qu'avec un tiret simple."""
    return text.replace("−", "-")


def takeaway(text: str) -> None:
    """Fiche « À retenir » : une phrase claire pour interpréter les chiffres."""
    import html as h
    html(f'<div class="qi-takeaway"><b class="k">À retenir —</b> {h.escape(text)}</div>')


def card(title: str, body: str, accent: str = "") -> None:
    html(f'<div class="qi-icard {accent}"><div class="qi-icard-t">{title}</div><div>{body}</div></div>')


def disclaimer() -> None:
    st.caption("Outil pédagogique, pas un conseil en investissement. Le passé ne garantit pas l'avenir.")


# --------------------------------------------------------------------------- #
# Données (core/market_gateway, en cache)
# --------------------------------------------------------------------------- #
START = date(2015, 1, 1)


@st.cache_data(ttl=3600, show_spinner=False)
def market_prices(market_code: str, currency: str, nonce: int = 0) -> dict:
    """Prix des actifs du marché convertis dans la devise choisie.

    Renvoie {'prix': DataFrame converti, 'natifs': DataFrame, 'taux': {devise: cours vers la devise},
    'sources': {ticker: 'live'/'cache'/...}, 'exclus': [...], 'messages': [...]}.
    """
    from core.data_loader import load_prices
    from core.investor.data import fx_rate, money_market, to_currency
    from core.investor.markets import MARKETS, fx_needed, fx_tickers

    m = MARKETS[market_code]
    fx_map = fx_needed(m, currency)
    fxt = fx_tickers(fx_map)
    # nonce > 0 : l'utilisateur a demandé une actualisation, la copie récente n'est pas réutilisée
    md = load_prices(m.tickers + fxt, START, date.today(), fresh_for=None if nonce else timedelta(hours=12))
    raw = md.prices.copy()
    raw.index = pd.to_datetime(raw.index)
    rates = {}
    for ccy, legs in fx_map.items():
        if any(tk not in raw or raw[tk].dropna().empty for tk, _ in legs):
            raise RuntimeError(f"Cours de change indisponible : conversion {ccy} → {currency} impossible.")
        rates[ccy] = fx_rate(legs, raw, frozenset(t for t in fxt if md.providers.get(t) == "Frankfurter"))
    # Actif retenu : au moins 8 ans d'historique et aucune variation quotidienne absurde (> 40 %)
    assets, excluded = [], []
    for t in m.tickers:
        s = raw[t].dropna() if t in raw else pd.Series(dtype=float)
        ok = len(s) > 252 * 8 and s.pct_change().abs().max() < 0.40
        (assets if ok else excluded).append(t)
    natifs = raw[assets].ffill(limit=3).dropna(how="any")
    conv = to_currency(natifs, {a.ticker: a.devise for a in m.assets}, rates, currency)
    for a in m.assets:  # placement monétaire calculé (taux sans risque du marché)
        if a.synthetique:
            conv.insert(0, a.ticker, money_market(conv.index, m.taux_sans_risque))
            natifs.insert(0, a.ticker, conv[a.ticker])
    return {"prix": conv, "natifs": natifs.loc[conv.index], "taux": rates, "devise": currency,
            "sources": {t: md.source.get(t) for t in m.tickers + fxt}, "exclus": excluded,
            "fournisseurs": {t: md.providers[t] for t in m.tickers + fxt if t in md.providers},
            "messages": list(md.messages)}


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def pe_ratios(prices: tuple[tuple[str, float], ...]) -> dict[str, float | None]:
    """PER : dernier cours (en dollars) ÷ bénéfice par action des 12 derniers mois."""
    from core.fundamentals import get_profile, with_price

    def one(item: tuple[str, float]) -> float | None:
        ticker, price = item
        try:
            return with_price(get_profile(ticker), price).get("trailingPE")
        except Exception:
            logging.getLogger(__name__).warning("PER de %s indisponible", ticker, exc_info=True)
            return None
    with ThreadPoolExecutor(4) as pool:
        return dict(zip([t for t, _ in prices], pool.map(one, prices)))


@st.cache_data(ttl=1800, show_spinner=False)
def news(query: str, n: int = 8) -> list[dict]:
    """Actualités Yahoo Finance. Liste vide si indisponible."""
    from core import yahoo
    try:
        items = yahoo.news(query, n)
    except Exception:
        return []
    out = []
    for it in items:
        ts = it.get("providerPublishTime")
        out.append({"titre": it.get("title", ""), "editeur": it.get("publisher", ""), "lien": it.get("link", ""),
                    "date": pd.Timestamp(ts, unit="s") if ts else None, "tickers": it.get("relatedTickers", [])})
    return out


@st.cache_data(ttl=1800, show_spinner=False)
def press(topic: str, n: int = 12) -> list[dict]:
    """Presse économique en français."""
    from core.investor.news import latest
    return latest(topic, n)


def show_news(items: list[dict], empty_link: str = "https://finance.yahoo.com/news/") -> None:
    if not items:
        st.info(f"Les actualités ne répondent pas pour le moment. Vous pouvez les lire ici : {empty_link}")
        return
    import html as h
    for it in items:                                   # textes reçus d'un service externe : échappés
        d = it["date"].strftime("%d/%m/%Y") if it["date"] is not None else ""
        tk = " · ".join(it["tickers"][:5])
        link = it["lien"] if str(it["lien"]).startswith(("https://", "http://")) else empty_link
        html(f'<div class="qi-news"><a href="{h.escape(link)}" target="_blank" rel="noopener">{h.escape(it["titre"])}</a>'
             f'<div class="qi-news-meta">{h.escape(it["editeur"])} · {d}{" · " + h.escape(tk) if tk else ""}</div></div>')


# --------------------------------------------------------------------------- #
# Mise en page commune (en-tête, tuiles, chargement des marchés)
# --------------------------------------------------------------------------- #
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]


def today_fr(d: date | None = None) -> str:
    d = d or date.today()
    return f"{JOURS[d.weekday()].capitalize()} {d.day} {MOIS[d.month - 1]} {d.year}"


def page_header(title: str, subtitle: str = "") -> None:
    """En-tête identique sur toutes les pages : titre et une phrase."""
    import html as h
    html(f'<div class="qi-head">'
         f'<h1 class="qi-head-t">{h.escape(formats.fr(title))}</h1>'
         f'{f"<div class=qi-head-s>{h.escape(formats.fr(subtitle))}</div>" if subtitle else ""}</div>')


def section(title: str, caption: str = "") -> None:
    import html as h
    html(f'<div class="qi-sec"><span class="qi-sec-t">{h.escape(title)}</span>'
         f'{f"<span class=qi-sec-c>{h.escape(caption)}</span>" if caption else ""}</div>')


def delta_html(x: float, d: int = 1) -> str:
    if pd.isna(x):
        return '<span class="qi-flat">—</span>'
    cls = "qi-up" if x > 0 else "qi-down" if x < 0 else "qi-flat"
    arrow = "▲" if x > 0 else "▼" if x < 0 else "■"
    return f'<span class="{cls}">{arrow} {pct(abs(x), d)}</span>'


def tile(label: str, value: str, delta: float | None = None, sub: str = "") -> None:
    """Tuile chiffrée compacte (chiffres tabulaires, variation colorée)."""
    import html as h
    html(f'<div class="qi-tile"><div class="qi-tile-l">{h.escape(label)}</div>'
         f'<div class="qi-tile-v">{h.escape(value)}</div>'
         f'<div class="qi-tile-d">{delta_html(delta) if delta is not None else ""}'
         f'{f" <span class=qi-tile-s>{h.escape(sub)}</span>" if sub else ""}</div></div>')


@st.cache_data(show_spinner=False)
def demo_market(market_code: str, currency: str) -> dict:
    from core.investor.demo import demo_prices
    return demo_prices(market_code, currency)


def prefetch_market(market_code: str, currency: str) -> None:
    """Prépare les cours en arrière-plan. Une seule demande par session et par marché ; un échec est sans effet :
    `load_market` refait la demande et l'explique."""
    key = f"_prefetch_{market_code}_{currency}_{date.today()}"
    if st.session_state.get(key):
        return
    st.session_state[key] = True

    def run() -> None:
        try:
            market_prices(market_code, currency, 0)
        except Exception:
            logging.getLogger(__name__).info("Préparation des cours impossible", exc_info=True)
    threading.Thread(target=run, name="cours", daemon=True).start()


def load_market(market_code: str, currency: str, spinner: bool = True) -> dict | None:
    """Cours du marché (fictifs en mode démo). Affiche un état explicite en cas d'échec."""
    if st.session_state.get("demo"):
        return demo_market(market_code, currency)
    try:
        with st.spinner("Chargement des cours…") if spinner else nullcontext():
            return market_prices(market_code, currency, st.session_state.get("inv_nonce", 0))
    except Exception as exc:
        logging.getLogger(__name__).warning("Cours indisponibles", exc_info=True)
        st.error("Les cours n'ont pas pu être chargés. Vérifiez votre connexion Internet puis réessayez, ou utilisez les "
                 "données fictives (page « Mon compte »).", icon=":material/cloud_off:")
        st.caption(f"Détail technique : {exc}")
        if st.button("↻ Réessayer", key=f"retry_{market_code}_{currency}"):
            st.session_state["inv_nonce"] = st.session_state.get("inv_nonce", 0) + 1
            market_prices.clear()
            st.rerun()
        return None


def action_item(level: str, title: str, text: str) -> None:
    """Ligne de la liste « À faire » : niveau urgent / conseil / info."""
    import html as h
    icon = {"urgent": "●", "conseil": "◆", "info": "○"}[level]
    lab = {"urgent": "Urgent", "conseil": "Conseillé", "info": "À savoir"}[level]
    html(f'<div class="qi-act {level}"><span class="qi-act-i">{icon}</span><div><div class="qi-act-t">'
         f'<span class="qi-act-b">{lab}</span>{h.escape(title)}</div><div class="qi-act-x">{h.escape(text)}</div>'
         '</div></div>')


# Définitions courtes des termes techniques, affichées sur place (info-bulles et légendes)
TERMS = {
    "Volatilité": "Ampleur moyenne des variations sur un an. Ex. : 10 % → une année « normale » peut finir à ±10 %.",
    "Pire baisse": "La plus forte chute observée entre un sommet et un creux sur la période. Ex. : −25 % → 10 000 devenus 7 500.",
    "Sharpe": "Rendement gagné en plus du placement sans risque, pour chaque unité de risque. Plus il est haut, mieux "
              "le risque a été payé (au-dessus de 1 : bon).",
    "Mois positifs": "Part des mois terminés en hausse : mesure la régularité.",
}


def terms_caption(*names: str) -> None:
    """Légende courte qui définit les termes techniques d'un tableau."""
    st.caption(" · ".join(f"**{n}** : {TERMS[n]}" for n in names))


def term_columns(*names: str) -> dict:
    """column_config avec info-bulle (?) pour les colonnes techniques."""
    return {n: st.column_config.Column(help=TERMS[n]) for n in names}
