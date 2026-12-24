"""Actualités en français : flux RSS publics des journaux économiques (titre, date et lien vers l'article)."""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
from email.utils import parsedate_to_datetime

import pandas as pd
import requests

log = logging.getLogger(__name__)
HEADERS = {"User-Agent": "portfolio-tool/1.0"}
FEEDS = {
    "Votre argent": [("La Vie éco", "https://www.lavieeco.com/argent/feed/"), ("Le Monde Argent", "https://www.lemonde.fr/argent/rss_full.xml")],
    "Économie au Maroc": [("Hespress", "https://fr.hespress.com/economie/feed"), ("Médias24", "https://medias24.com/categorie/economie/feed/"),
                          ("Challenge", "https://www.challenge.ma/feed/")],
    "Économie dans le monde": [("Le Monde", "https://www.lemonde.fr/economie/rss_full.xml"),
                               ("Le Figaro", "https://www.lefigaro.fr/rss/figaro_economie.xml"), ("Franceinfo", "https://www.francetvinfo.fr/economie.rss")],
}


def parse(content: bytes, publisher: str) -> list[dict]:
    """Articles d'un flux RSS. Un article sans titre, sans date ou sans lien web est ignoré."""
    if b"<!ENTITY" in content:                       # flux public : aucune entité à développer
        raise ValueError("flux refusé")
    out = []
    for item in ET.fromstring(content).iter("item"):
        title, link = (item.findtext("title") or "").strip(), (item.findtext("link") or "").strip()
        try:
            day = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (TypeError, ValueError):
            continue
        if title and link.startswith("https://"):
            day = day.astimezone(timezone.utc) if day.tzinfo else day.replace(tzinfo=timezone.utc)
            out.append({"titre": title, "editeur": publisher, "lien": link, "date": pd.Timestamp(day).tz_localize(None), "tickers": []})
    return out


def latest(topic: str, n: int = 12) -> list[dict]:
    """Les articles les plus récents d'un thème, au plus `n`. Un journal qui ne répond pas est ignoré."""
    def one(feed: tuple[str, str]) -> list[dict]:
        name, url = feed
        try:
            r = requests.get(url, headers=HEADERS, timeout=(5, 10))
            r.raise_for_status()
            return parse(r.content, name)[:n]
        except (requests.RequestException, ET.ParseError, ValueError) as exc:
            log.warning("Actualités, %s : %s", name, type(exc).__name__)
            return []
    feeds = FEEDS[topic]
    with ThreadPoolExecutor(len(feeds)) as pool:
        items = [x for found in pool.map(one, feeds) for x in found]
    return sorted(items, key=lambda x: x["date"], reverse=True)[:n]
