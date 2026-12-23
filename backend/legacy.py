"""Reprise des anciennes données : users.json, puis table `comptes` (un JSON par compte)."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import sqlalchemy as sa

from backend import schema as S


def _date(text, default=None):
    try:
        return datetime.fromisoformat(str(text)).replace(tzinfo=None)
    except ValueError:
        return default or S.utcnow()


def import_local(con: sa.Connection, directory: Path) -> int:
    """Importe les anciens comptes absents de la nouvelle base. Les sources sont renommées, pas effacées."""
    records, source = {}, Path(directory) / "users.json"
    if source.exists():
        try:
            records.update(json.loads(source.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            source = None
    else:
        source = None
    old_table = sa.inspect(con).has_table("comptes")
    if old_table:
        for username, data in con.execute(sa.text("SELECT identifiant, donnees FROM comptes")):
            records[username] = json.loads(data)
    for username, rec in records.items():
        import_account(con, username, rec)
    if old_table:
        con.execute(sa.text("DROP TABLE IF EXISTS comptes_migres"))
        con.execute(sa.text("ALTER TABLE comptes RENAME TO comptes_migres"))
    if source:
        source.replace(source.with_name("users.json.migre"))
    return len(records)


def import_account(con: sa.Connection, username: str, rec: dict) -> None:
    from backend import store
    if con.execute(sa.select(S.users.c.id).where(S.users.c.username == username)).scalar():
        return
    stored = rec.get("password_hash") or f"pbkdf2_sha256$200000${rec['salt']}${rec['hash']}"
    uid = con.execute(S.users.insert().values(username=username, display_name=rec.get("nom") or username,
                                              password_hash=stored, created_at=_date(rec.get("cree_le"))
                                              )).inserted_primary_key[0]
    for plan in rec.get("plans", []):
        store.insert_plan(con, uid, dict(plan), created=_date(plan.get("enregistre_le")))
    for tx in rec.get("transactions", []):
        store.insert_tx(con, uid, dict(tx, id=tx.get("id") or uuid4().hex))
    for t in sorted(set(rec.get("surveillance", []))):
        con.execute(S.watchlist.insert().values(user_id=uid, ticker=t))
    if rec.get("brouillon"):
        con.execute(S.drafts.insert().values(user_id=uid, data=rec["brouillon"]))
    if rec.get("alertes"):
        con.execute(S.alert_settings.insert().values(user_id=uid, email=rec["alertes"].get("email", ""),
                                                     enabled=bool(rec["alertes"].get("actif"))))
