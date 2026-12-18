"""
Comptes investisseurs locaux (démonstration) et plans enregistrés.

Mots de passe : PBKDF2-HMAC-SHA256, 200 000 itérations, sel aléatoire de 16 octets
(bibliothèque standard Python, aucun mot de passe stocké en clair).
Stockage : base SQLite data/users/accounts.db (exclue de Git), une ligne par compte,
écritures en transaction. Un ancien fichier users.json est migré automatiquement au
premier accès puis renommé users.json.migre (conservé comme sauvegarde).
Une vraie plateforme utiliserait en plus un fournisseur d'identité.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path

from config import ROOT_DIR

USERS_DIR = ROOT_DIR / "data" / "users"
ITERATIONS = 200_000
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS).hex()


class Accounts:
    def __init__(self, directory: Path = USERS_DIR):
        self.dir = Path(directory)
        self.db = self.dir / "accounts.db"
        self.legacy = self.dir / "users.json"

    def _connect(self) -> sqlite3.Connection:
        self.dir.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.db, timeout=10)
        con.execute("CREATE TABLE IF NOT EXISTS comptes (identifiant TEXT PRIMARY KEY, donnees TEXT NOT NULL, "
                    "modifie_le TEXT NOT NULL)")
        return con

    def migrate(self) -> int:
        """Importe users.json dans SQLite (une seule fois). Renvoie le nombre de comptes migrés."""
        if not self.legacy.exists():
            return 0
        try:
            data = json.loads(self.legacy.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        with self._connect() as con:
            for user, rec in data.items():
                con.execute("INSERT OR IGNORE INTO comptes VALUES (?, ?, ?)",
                            (user, json.dumps(rec, ensure_ascii=False, default=str), datetime.now().isoformat()))
        self.legacy.replace(self.legacy.with_name("users.json.migre"))
        return len(data)

    def _load(self) -> dict:
        self.migrate()
        try:
            con = self._connect()
            try:
                return {u: json.loads(d) for u, d in con.execute("SELECT identifiant, donnees FROM comptes")}
            finally:
                con.close()
        except (sqlite3.Error, ValueError):
            return {}

    def _save(self, data: dict) -> None:
        now = datetime.now().isoformat()
        con = self._connect()
        try:
            with con:                                   # une seule transaction : tout ou rien
                known = {u for (u,) in con.execute("SELECT identifiant FROM comptes")}
                for user in known - set(data):
                    con.execute("DELETE FROM comptes WHERE identifiant = ?", (user,))
                for user, rec in data.items():
                    con.execute("INSERT INTO comptes VALUES (?, ?, ?) ON CONFLICT(identifiant) DO UPDATE SET "
                                "donnees = excluded.donnees, modifie_le = excluded.modifie_le",
                                (user, json.dumps(rec, ensure_ascii=False, default=str), now))
        finally:
            con.close()

    @staticmethod
    def check_new(username: str, password: str, confirm: str) -> list[str]:
        """Erreurs de saisie, chacune avec la façon de la corriger."""
        errs = []
        if not USERNAME_RE.match(username):
            errs.append("Identifiant : 3 à 30 caractères, lettres minuscules, chiffres, « . », « _ » ou « - » "
                        "(exemple : fatima.c).")
        if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            errs.append("Mot de passe : au moins 8 caractères, avec au moins une lettre et un chiffre.")
        if password != confirm:
            errs.append("Les deux mots de passe sont différents : retapez-les à l'identique.")
        return errs

    def create(self, username: str, password: str, confirm: str, display_name: str = "") -> list[str]:
        username = username.strip().lower()
        errs = self.check_new(username, password, confirm)
        data = self._load()
        if username in data:
            errs.append("Cet identifiant existe déjà : connectez-vous ou choisissez-en un autre.")
        if errs:
            return errs
        salt = secrets.token_bytes(16)
        data[username] = {"salt": salt.hex(), "hash": _hash(password, salt), "nom": display_name.strip() or username,
                          "cree_le": datetime.now().isoformat(timespec="minutes"), "plans": [], "reglages": {}}
        self._save(data)
        return []

    def authenticate(self, username: str, password: str) -> bool:
        user = self._load().get(username.strip().lower())
        if not user:
            hmac.compare_digest("a", "b")  # temps de réponse comparable
            return False
        return hmac.compare_digest(user["hash"], _hash(password, bytes.fromhex(user["salt"])))

    def display_name(self, username: str) -> str:
        return self._load().get(username, {}).get("nom", username)

    def plans(self, username: str) -> list[dict]:
        return self._load().get(username, {}).get("plans", [])

    def save_plan(self, username: str, plan: dict) -> None:
        data = self._load()
        if username not in data:
            raise KeyError("Compte introuvable.")
        plan = dict(plan, enregistre_le=datetime.now().isoformat(timespec="minutes"))
        data[username]["plans"].append(plan)
        self._save(data)

    def update_plan(self, username: str, index: int, **changes) -> None:
        data = self._load()
        data[username]["plans"][index].update(changes, modifie_le=datetime.now().isoformat(timespec="minutes"))
        self._save(data)

    def replace_plan(self, username: str, index: int, plan: dict) -> None:
        """Remplace un plan par sa version recalculée (l'ancienne version reste dans plan['versions'])."""
        data = self._load()
        data[username]["plans"][index] = dict(plan, modifie_le=datetime.now().isoformat(timespec="minutes"))
        self._save(data)

    def delete_plan(self, username: str, index: int) -> None:
        data = self._load()
        del data[username]["plans"][index]
        self._save(data)

    # Portefeuille réel : journal de transactions (propre à chaque compte)
    def transactions(self, username: str) -> list[dict]:
        return list(self._load().get(username, {}).get("transactions", []))

    def set_transactions(self, username: str, txs: list[dict]) -> None:
        data = self._load()
        if username not in data:
            raise KeyError("Compte introuvable.")
        data[username]["transactions"] = list(txs)
        self._save(data)

    def add_transactions(self, username: str, txs: list[dict]) -> None:
        self.set_transactions(username, self.transactions(username) + list(txs))

    def delete_transaction(self, username: str, tx_id: str) -> None:
        self.set_transactions(username, [t for t in self.transactions(username) if t.get("id") != tx_id])

    # Liste de surveillance
    def watchlist(self, username: str) -> list[str]:
        return list(self._load().get(username, {}).get("surveillance", []))

    def set_watchlist(self, username: str, items: list[str]) -> None:
        data = self._load()
        if username in data:
            data[username]["surveillance"] = sorted(set(items))
            self._save(data)

    # Sauvegarde automatique du parcours en cours (reprise plus tard)
    def save_draft(self, username: str, draft: dict) -> None:
        data = self._load()
        if username not in data:
            return
        data[username]["brouillon"] = dict(draft, sauve_le=datetime.now().isoformat(timespec="minutes"))
        self._save(data)

    def draft(self, username: str) -> dict | None:
        return self._load().get(username, {}).get("brouillon")

    def clear_draft(self, username: str) -> None:
        data = self._load()
        if username in data and data[username].pop("brouillon", None) is not None:
            self._save(data)

    # Alertes par e-mail
    def set_alerts(self, username: str, email: str, enabled: bool) -> list[str]:
        email = (email or "").strip()
        if enabled and not EMAIL_RE.match(email):
            return ["Adresse e-mail invalide."]
        data = self._load()
        if username not in data:
            return ["Compte introuvable."]
        data[username]["alertes"] = {"email": email, "actif": bool(enabled)}
        self._save(data)
        return []

    def alert_settings(self, username: str) -> dict:
        return self._load().get(username, {}).get("alertes", {"email": "", "actif": False})

    def alert_subscribers(self) -> list[tuple[str, dict]]:
        """(identifiant, données du compte) des comptes qui ont activé les alertes."""
        return [(u, d) for u, d in self._load().items() if d.get("alertes", {}).get("actif")]
