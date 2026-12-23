"""Vérification quotidienne des alertes, lancée en arrière-plan quand le site est ouvert.

Streamlit Community Cloud n'a pas de planificateur : la première visite de la journée déclenche la
vérification. Pour une surveillance continue, lancer scripts/alert_watcher.py sur un serveur allumé.
"""
from __future__ import annotations

import logging
import threading
from datetime import timedelta

from backend import store
from backend.db import BackendUnavailable, get_db

log = logging.getLogger(__name__)
_checked = threading.Event()


def start_daily_alerts() -> bool:
    """Lance la vérification si elle n'a pas eu lieu depuis 24 h. Une seule tentative par processus et par heure."""
    from core.investor.notify import smtp_config
    if _checked.is_set() or smtp_config() is None:
        return False
    _checked.set()
    timer = threading.Timer(3600, _checked.clear)
    timer.daemon = True
    timer.start()
    try:
        if not store.claim_job(get_db(), "alertes", timedelta(hours=24)):
            return False
    except BackendUnavailable:
        return False

    def run() -> None:
        try:
            from scripts.alert_watcher import check_once
            check_once(refresh_min=60)
        except Exception:
            log.exception("Vérification quotidienne des alertes en échec")
    threading.Thread(target=run, name="alertes", daemon=True).start()
    return True
