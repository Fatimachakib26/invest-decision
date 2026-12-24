"""Façade des comptes utilisée par les pages : chaque méthode appelle un service de `backend/`.

`Accounts()` utilise la base configurée (DATABASE_URL, sinon fichier local) ;
`Accounts(dossier)` utilise un fichier SQLite dans ce dossier (tests, scripts).
"""
from __future__ import annotations

import re
from pathlib import Path

import sqlalchemy as sa

from backend import auth, store
from backend import schema as S
from backend.db import get_db
from core.investor.profile import ANSWERS_VERSION, upgrade_answers

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Accounts:
    def __init__(self, directory: Path | None = None):
        self.db = get_db(directory)

    # Compte et session
    check_new = staticmethod(auth.check_new)

    def create(self, username: str, password: str, confirm: str, display_name: str = "") -> list[str]:
        return auth.register(self.db, username, password, confirm, display_name)

    def login(self, username: str, password: str) -> auth.Login:
        return auth.login(self.db, username, password)

    def authenticate(self, username: str, password: str) -> bool:
        return self.login(username, password).ok

    def open_session(self, username: str) -> str:
        return auth.open_session(self.db, username)

    def resume_session(self, token: str | None) -> str | None:
        return auth.resume_session(self.db, token)

    def close_session(self, token: str | None) -> None:
        auth.close_session(self.db, token)

    def change_password(self, username: str, current: str, new: str, confirm: str) -> list[str]:
        return auth.change_password(self.db, username, current, new, confirm)

    def new_recovery_code(self, username: str) -> str:
        return auth.create_recovery_code(self.db, username)

    def has_recovery_code(self, username: str) -> bool:
        return auth.has_recovery_code(self.db, username)

    def reset_password(self, username: str, code: str, new: str, confirm: str) -> list[str]:
        return auth.reset_password(self.db, username, code, new, confirm)

    def delete_account(self, username: str, password: str) -> list[str]:
        return auth.delete_account(self.db, username, password)

    def display_name(self, username: str) -> str:
        with self.db.read() as con:
            return con.execute(sa.select(S.users.c.display_name).where(S.users.c.username == username)).scalar() or username

    def export(self, username: str) -> dict:
        return store.export(self.db, username)

    def activity(self, username: str, limit: int = 10) -> list[dict]:
        return store.activity(self.db, username, limit)

    # Plans : désignés par plan["id"]
    def plans(self, username: str) -> list[dict]:
        return store.plans(self.db, username)

    def save_plan(self, username: str, plan: dict) -> str:
        return store.save_plan(self.db, username, plan)

    def update_plan(self, username: str, ref: str | int, **changes) -> None:
        store.update_plan(self.db, username, ref, changes)

    def replace_plan(self, username: str, ref: str | int, plan: dict) -> None:
        store.replace_plan(self.db, username, ref, plan)

    def delete_plan(self, username: str, ref: str | int) -> None:
        store.delete_plan(self.db, username, ref)

    # Portefeuille réel
    def transactions(self, username: str) -> list[dict]:
        return store.transactions(self.db, username)

    def add_transactions(self, username: str, txs: list[dict]) -> int:
        return store.add_transactions(self.db, username, txs)

    def delete_transaction(self, username: str, tx_id: str) -> None:
        store.delete_transaction(self.db, username, tx_id)

    # Surveillance, brouillon, simulations
    def watchlist(self, username: str) -> list[str]:
        return store.watched(self.db, username)

    def set_watchlist(self, username: str, items: list[str]) -> None:
        store.set_watched(self.db, username, items)

    def save_draft(self, username: str, draft: dict) -> None:
        store.save_draft(self.db, username, {**draft, "version_reponses": ANSWERS_VERSION})

    def draft(self, username: str) -> dict | None:
        saved = store.draft(self.db, username)
        return upgrade_answers(saved) if saved else saved

    def clear_draft(self, username: str) -> None:
        store.clear_draft(self.db, username)

    def save_simulation(self, username: str, params: dict, result: dict) -> None:
        store.save_simulation(self.db, username, params, result)

    def simulations(self, username: str) -> list[dict]:
        return store.simulations(self.db, username)

    # Alertes par e-mail
    def set_alerts(self, username: str, email: str, enabled: bool) -> list[str]:
        email = (email or "").strip()
        if enabled and not EMAIL_RE.match(email):
            return ["Adresse e-mail invalide."]
        return [] if store.set_alerts(self.db, username, email, enabled) else ["Compte introuvable."]

    def alert_settings(self, username: str) -> dict:
        return store.alert_settings(self.db, username)

    def alert_subscribers(self) -> list[tuple[str, dict]]:
        """(identifiant, données du compte) des comptes qui ont activé les alertes."""
        return store.alert_subscribers(self.db)
