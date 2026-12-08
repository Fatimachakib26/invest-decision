"""
Surveillance des plans : vérifie les alertes chaque minute et envoie un e-mail dès qu'une nouvelle apparaît.

Lancement (depuis le dossier QuantInvest_Pro, SMTP configuré dans l'environnement) :
    python scripts/alert_watcher.py            # tourne en continu, vérification toutes les 60 s
    python scripts/alert_watcher.py --once     # une seule vérification (pour cron)
    python scripts/alert_watcher.py --test moi@exemple.com   # envoie un e-mail de test

Les cours Yahoo Finance sont relus toutes les --refresh minutes (5 par défaut) : les marchés ne bougent
pas assez en une minute pour justifier plus, et Yahoo limite les requêtes trop fréquentes.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
logging.getLogger("streamlit").setLevel(logging.ERROR)

from core.investor.accounts import Accounts  # noqa: E402
from core.investor.markets import MARKETS  # noqa: E402
from core.investor.notify import AlertLog, compose, plan_alerts, send_email, smtp_config  # noqa: E402


def load_prices(market_code: str, currency: str, refresh_min: int):
    from components.investor_ui import market_prices
    return market_prices(market_code, currency, int(time.time() // (60 * refresh_min)))["prix"]


def check_once(refresh_min: int = 5, log: AlertLog | None = None, accounts: Accounts | None = None) -> int:
    """Vérifie tous les plans des comptes abonnés ; renvoie le nombre d'e-mails envoyés."""
    log, accounts, sent = log or AlertLog(), accounts or Accounts(), 0
    cache: dict = {}
    for user, data in accounts.alert_subscribers():
        to, name = data["alertes"]["email"], data.get("nom", user)
        for i, plan in enumerate(data.get("plans", [])):
            if plan.get("demo"):
                continue
            k = (plan["marche_code"], plan["devise"])
            try:
                if k not in cache:
                    cache[k] = load_prices(*k, refresh_min)
            except Exception as exc:  # cours indisponibles : on réessaiera à la prochaine minute
                print(f"{datetime.now():%H:%M} cours indisponibles {k} : {exc}")
                continue
            m = MARKETS[plan["marche_code"]]
            names = {t: m.asset(t).nom for t in plan["poids"] if t in m.tickers}
            active = plan_alerts(plan, cache[k], names)
            key = f"{user}#{plan['enregistre_le']}"
            new = log.new_alerts(key, active)
            if new:
                try:
                    send_email(to, *compose(plan, new, name))
                    sent += 1
                    print(f"{datetime.now():%H:%M} e-mail envoyé à {user} : {[a['titre'] for a in new]}")
                except Exception as exc:
                    print(f"{datetime.now():%H:%M} échec de l'envoi pour {user} : {exc}")
                    active = [a for a in active if a not in new]   # sera retenté à la minute suivante
            log.record(key, active)
    return sent


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--once", action="store_true", help="une seule vérification puis arrêt")
    ap.add_argument("--interval", type=int, default=60, help="secondes entre deux vérifications (60)")
    ap.add_argument("--refresh", type=int, default=5, help="minutes entre deux lectures des cours (5)")
    ap.add_argument("--test", metavar="EMAIL", help="envoyer un e-mail de test et quitter")
    a = ap.parse_args()
    if smtp_config() is None:
        sys.exit("SMTP non configuré : définissez QI_SMTP_HOST, QI_SMTP_USER et QI_SMTP_PASSWORD (voir README).")
    if a.test:
        send_email(a.test, "[QuantInvest Pro] E-mail de test", "Les alertes par e-mail fonctionnent.\n")
        print("E-mail de test envoyé.")
        return
    print(f"Surveillance démarrée : vérification toutes les {a.interval} s (Ctrl+C pour arrêter).")
    while True:
        start = time.time()
        check_once(a.refresh)
        if a.once:
            break
        time.sleep(max(1.0, a.interval - (time.time() - start)))


if __name__ == "__main__":
    main()
