"""Lecture et écriture des données d'un compte.

Chaque fonction agit sur ses propres lignes et filtre par `user_id` : un compte ne peut ni lire ni modifier
les données d'un autre, et deux écritures simultanées ne s'effacent pas l'une l'autre.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

import sqlalchemy as sa

from backend import schema as S
from backend.auth import audit, user_id
from backend.db import Database

MAX_SIMULATIONS = 20


def _local(dt: datetime) -> str:
    return dt.isoformat(timespec="minutes")


def _uid(con: sa.Connection, username: str) -> int:
    uid = user_id(con, username)
    if uid is None:
        raise KeyError("Compte introuvable.")
    return uid


def upsert(con: sa.Connection, table: sa.Table, keys: dict, values: dict) -> None:
    """Insertion ou mise à jour atomique (SQLite et PostgreSQL)."""
    from sqlalchemy.dialects import postgresql, sqlite
    insert = (postgresql if con.dialect.name == "postgresql" else sqlite).insert(table).values(**keys, **values)
    con.execute(insert.on_conflict_do_update(index_elements=list(keys), set_=values))


# ----------------------------------------------------------------- plans
def _plan_columns(plan: dict) -> dict:
    return {"strategy": str(plan.get("strategie") or "")[:40], "profile": str(plan.get("profil") or "")[:40],
            "currency": str(plan.get("devise") or "")[:3], "demo": bool(plan.get("demo")),
            "version": int(plan.get("version") or 1), "data": plan}


def _split(plan: dict) -> tuple[dict, list[dict]]:
    return {k: v for k, v in plan.items() if k not in ("versions", "id")}, list(plan.get("versions") or [])


def insert_plan(con: sa.Connection, uid: int, plan: dict, created: datetime | None = None) -> str:
    plan, versions = _split(plan)
    key = uuid4().hex
    pk = con.execute(S.plans.insert().values(user_id=uid, uid=key, created_at=created or S.utcnow(),
                                             **_plan_columns(plan))).inserted_primary_key[0]
    for v in versions:
        con.execute(S.plan_versions.insert().values(plan_id=pk, data=v))
    return key


def plans(db: Database, username: str) -> list[dict]:
    """Plans du compte, du plus ancien au plus récent, avec leurs versions précédentes."""
    with db.read() as con:
        uid = user_id(con, username)
        rows = con.execute(sa.select(S.plans.c.id, S.plans.c.uid, S.plans.c.data).where(S.plans.c.user_id == uid)
                           .order_by(S.plans.c.id)).all()
        history: dict[int, list] = {}
        if rows:
            for pid, data in con.execute(sa.select(S.plan_versions.c.plan_id, S.plan_versions.c.data).where(
                    S.plan_versions.c.plan_id.in_([r.id for r in rows])).order_by(S.plan_versions.c.id)):
                history.setdefault(pid, []).append(data)
    return [dict(r.data, id=r.uid, **({"versions": history[r.id]} if r.id in history else {})) for r in rows]


def save_plan(db: Database, username: str, plan: dict) -> str:
    with db.tx() as con:
        uid = _uid(con, username)
        key = insert_plan(con, uid, dict(plan, enregistre_le=_local(datetime.now())))
        audit(con, uid, "plan_enregistre", str(plan.get("strategie") or ""))
    return key


def _plan_pk(con: sa.Connection, uid: int, ref: str | int) -> int:
    """Plan désigné par son identifiant (recommandé) ou par sa position (anciens appels)."""
    q = sa.select(S.plans.c.id).where(S.plans.c.user_id == uid)
    if isinstance(ref, str):
        pk = con.execute(q.where(S.plans.c.uid == ref)).scalar()
    else:
        ids = con.execute(q.order_by(S.plans.c.id)).scalars().all()
        pk = ids[ref] if -len(ids) <= ref < len(ids) else None
    if pk is None:
        raise KeyError("Plan introuvable.")
    return pk


def replace_plan(db: Database, username: str, ref: str | int, plan: dict) -> None:
    """Enregistre la nouvelle version ; la version en place est archivée par la base."""
    data, _ = _split(plan)
    with db.tx() as con:
        uid = _uid(con, username)
        pk = _plan_pk(con, uid, ref)
        old = con.execute(sa.select(S.plans.c.data, S.plans.c.version).where(S.plans.c.id == pk)).one()
        con.execute(S.plan_versions.insert().values(plan_id=pk, data=old.data))
        data = dict(data, version=old.version + 1, modifie_le=_local(datetime.now()))
        con.execute(S.plans.update().where(S.plans.c.id == pk).values(updated_at=S.utcnow(), **_plan_columns(data)))
        audit(con, uid, "plan_modifie", f"version {old.version + 1}")


def update_plan(db: Database, username: str, ref: str | int, changes: dict) -> None:
    with db.tx() as con:
        uid = _uid(con, username)
        pk = _plan_pk(con, uid, ref)
        old = con.execute(sa.select(S.plans.c.data).where(S.plans.c.id == pk)).scalar()
        data = dict(old, **changes, modifie_le=_local(datetime.now()))
        con.execute(S.plans.update().where(S.plans.c.id == pk).values(updated_at=S.utcnow(), **_plan_columns(data)))


def delete_plan(db: Database, username: str, ref: str | int) -> None:
    with db.tx() as con:
        uid = _uid(con, username)
        con.execute(S.plans.delete().where(S.plans.c.id == _plan_pk(con, uid, ref)))
        audit(con, uid, "plan_supprime")


# ----------------------------------------------------------------- opérations réelles
def insert_tx(con: sa.Connection, uid: int, tx: dict) -> None:
    con.execute(S.transactions.insert().values(user_id=uid, uid=str(tx["id"]), date=str(tx.get("date") or "")[:10],
                                               type=str(tx.get("type") or "")[:20],
                                               ticker=str(tx.get("ticker") or "")[:30], data=tx))


def transactions(db: Database, username: str) -> list[dict]:
    with db.read() as con:
        return list(con.execute(sa.select(S.transactions.c.data).where(S.transactions.c.user_id == user_id(con, username))
                                .order_by(S.transactions.c.id)).scalars())


def add_transactions(db: Database, username: str, txs: list[dict]) -> int:
    """Ajoute des opérations ; celles déjà enregistrées (même identifiant) sont ignorées."""
    with db.tx() as con:
        uid = _uid(con, username)
        known = set(con.execute(sa.select(S.transactions.c.uid).where(S.transactions.c.user_id == uid)).scalars())
        added = 0
        for tx in txs:
            tx = dict(tx, id=str(tx.get("id") or uuid4().hex))
            if tx["id"] not in known:
                insert_tx(con, uid, tx)
                known.add(tx["id"])
                added += 1
        audit(con, uid, "operations_ajoutees", str(added))
    return added


def delete_transaction(db: Database, username: str, tx_id: str) -> None:
    with db.tx() as con:
        uid = _uid(con, username)
        n = con.execute(S.transactions.delete().where(S.transactions.c.user_id == uid,
                                                      S.transactions.c.uid == str(tx_id))).rowcount
        if n:
            audit(con, uid, "operation_supprimee")


# ----------------------------------------------------------------- surveillance, brouillon, simulations
def watched(db: Database, username: str) -> list[str]:
    with db.read() as con:
        return list(con.execute(sa.select(S.watchlist.c.ticker).where(S.watchlist.c.user_id == user_id(con, username))
                                .order_by(S.watchlist.c.ticker)).scalars())


def set_watched(db: Database, username: str, items: list[str]) -> None:
    with db.tx() as con:
        uid = user_id(con, username)
        if uid is None:
            return
        wanted = {str(t)[:40] for t in items}
        have = set(con.execute(sa.select(S.watchlist.c.ticker).where(S.watchlist.c.user_id == uid)).scalars())
        if have - wanted:
            con.execute(S.watchlist.delete().where(S.watchlist.c.user_id == uid,
                                                   S.watchlist.c.ticker.in_(have - wanted)))
        for t in sorted(wanted - have):
            con.execute(S.watchlist.insert().values(user_id=uid, ticker=t))


def save_draft(db: Database, username: str, draft: dict) -> None:
    with db.tx() as con:
        uid = user_id(con, username)
        if uid is not None:
            upsert(con, S.drafts, {"user_id": uid},
                   {"data": dict(draft, sauve_le=_local(datetime.now())), "updated_at": S.utcnow()})


def draft(db: Database, username: str) -> dict | None:
    with db.read() as con:
        return con.execute(sa.select(S.drafts.c.data).where(S.drafts.c.user_id == user_id(con, username))).scalar()


def clear_draft(db: Database, username: str) -> None:
    with db.tx() as con:
        con.execute(S.drafts.delete().where(S.drafts.c.user_id == user_id(con, username)))


def save_simulation(db: Database, username: str, params: dict, result: dict) -> None:
    """Garde les 20 dernières simulations du compte."""
    with db.tx() as con:
        uid = _uid(con, username)
        con.execute(S.simulations.insert().values(user_id=uid, params=params, result=result))
        keep = con.execute(sa.select(S.simulations.c.id).where(S.simulations.c.user_id == uid)
                           .order_by(S.simulations.c.id.desc()).limit(MAX_SIMULATIONS)).scalars().all()
        con.execute(S.simulations.delete().where(S.simulations.c.user_id == uid, S.simulations.c.id < min(keep)))


def simulations(db: Database, username: str) -> list[dict]:
    with db.read() as con:
        rows = con.execute(sa.select(S.simulations).where(S.simulations.c.user_id == user_id(con, username))
                           .order_by(S.simulations.c.id.desc())).all()
    return [{"params": r.params, "resultat": r.result, "date": r.created_at} for r in rows]


# ----------------------------------------------------------------- alertes
def set_alerts(db: Database, username: str, email: str, enabled: bool) -> bool:
    with db.tx() as con:
        uid = user_id(con, username)
        if uid is None:
            return False
        upsert(con, S.alert_settings, {"user_id": uid},
               {"email": email, "enabled": bool(enabled), "updated_at": S.utcnow()})
        audit(con, uid, "alertes_activees" if enabled else "alertes_desactivees")
    return True


def alert_settings(db: Database, username: str) -> dict:
    with db.read() as con:
        r = con.execute(sa.select(S.alert_settings.c.email, S.alert_settings.c.enabled).where(
            S.alert_settings.c.user_id == user_id(con, username))).first()
    return {"email": r.email, "actif": r.enabled} if r else {"email": "", "actif": False}


def alert_subscribers(db: Database) -> list[tuple[str, dict]]:
    with db.read() as con:
        rows = con.execute(sa.select(S.users.c.username, S.users.c.display_name, S.alert_settings.c.email)
                           .join(S.alert_settings, S.alert_settings.c.user_id == S.users.c.id)
                           .where(S.alert_settings.c.enabled).order_by(S.users.c.id)).all()
    return [(r.username, {"nom": r.display_name, "alertes": {"email": r.email, "actif": True},
                          "plans": plans(db, r.username)}) for r in rows]


def sent_alerts(db: Database, key: str) -> set[str]:
    with db.read() as con:
        return set(con.execute(sa.select(S.alerts_sent.c.alert_id).where(S.alerts_sent.c.key == key)).scalars())


def record_alerts(db: Database, key: str, ids: set[str]) -> None:
    """Mémorise les alertes actives ; celles qui ont disparu sont oubliées et pourront être renvoyées."""
    ids = {i[:200] for i in ids}
    with db.tx() as con:
        have = set(con.execute(sa.select(S.alerts_sent.c.alert_id).where(S.alerts_sent.c.key == key)).scalars())
        if have - ids:
            con.execute(S.alerts_sent.delete().where(S.alerts_sent.c.key == key,
                                                     S.alerts_sent.c.alert_id.in_(have - ids)))
        for i in sorted(ids - have):
            con.execute(S.alerts_sent.insert().values(key=key, alert_id=i))


# ----------------------------------------------------------------- avis (anonyme), journal, export
def save_feedback(db: Database, note: int | None, screens: list[str], comment: str) -> None:
    with db.tx() as con:
        con.execute(S.feedback.insert().values(note=note, screens=list(screens), comment=comment.strip()[:1000]))


def activity(db: Database, username: str, limit: int = 10) -> list[dict]:
    with db.read() as con:
        rows = con.execute(sa.select(S.audit_log.c.action, S.audit_log.c.detail, S.audit_log.c.at).where(
            S.audit_log.c.user_id == user_id(con, username)).order_by(S.audit_log.c.id.desc()).limit(limit)).all()
    return [dict(r._mapping) for r in rows]


def export(db: Database, username: str) -> dict:
    """Toutes les données du compte (droit d'accès), sans l'empreinte du mot de passe."""
    with db.read() as con:
        u = con.execute(sa.select(S.users.c.username, S.users.c.display_name, S.users.c.created_at)
                        .where(S.users.c.username == username)).one()
    return {"compte": dict(u._mapping), "plans": plans(db, username), "operations": transactions(db, username),
            "surveillance": watched(db, username), "alertes": alert_settings(db, username),
            "brouillon": draft(db, username), "simulations": simulations(db, username),
            "activite": activity(db, username, 1000)}


# ----------------------------------------------------------------- cours (copie durable)
def save_price(db: Database, symbol: str, provider: str, currency: str | None, fetched_at: datetime,
               payload: bytes) -> None:
    with db.tx() as con:
        upsert(con, S.price_series, {"symbol": symbol},
               {"provider": provider, "currency": currency, "fetched_at": fetched_at, "payload": payload})


def load_price(db: Database, symbol: str) -> dict | None:
    with db.read() as con:
        r = con.execute(sa.select(S.price_series).where(S.price_series.c.symbol == symbol)).first()
    return dict(r._mapping) if r else None


# ----------------------------------------------------------------- tâches périodiques
def claim_job(db: Database, name: str, every: timedelta) -> bool:
    """Vrai pour un seul appelant par période (réservation atomique dans la base)."""
    now = S.utcnow()
    with db.tx() as con:
        if con.execute(S.jobs.update().where(S.jobs.c.name == name, S.jobs.c.last_run <= now - every)
                       .values(last_run=now)).rowcount:
            return True
        if con.execute(sa.select(S.jobs.c.name).where(S.jobs.c.name == name)).scalar():
            return False
        from sqlalchemy.dialects import postgresql, sqlite
        ins = (postgresql if con.dialect.name == "postgresql" else sqlite).insert(S.jobs)
        return con.execute(ins.values(name=name, last_run=now).on_conflict_do_nothing()
                           .returning(S.jobs.c.name)).first() is not None
