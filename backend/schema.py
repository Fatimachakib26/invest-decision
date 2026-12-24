"""Schéma relationnel et migrations versionnées (table `schema_version`).

Pour faire évoluer la base : ajouter une fonction à la fin de MIGRATIONS, ne jamais modifier une
migration déjà publiée.
"""
from __future__ import annotations

from datetime import UTC, datetime

import sqlalchemy as sa

meta = sa.MetaData()


def utcnow() -> datetime:
    """Heure UTC sans fuseau : même format dans SQLite et PostgreSQL."""
    return datetime.now(UTC).replace(tzinfo=None)


def _pk() -> sa.Column:
    return sa.Column("id", sa.Integer, primary_key=True, autoincrement=True)


def _user(**kw) -> sa.Column:
    return sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **kw)


users = sa.Table(
    "users", meta, _pk(),
    sa.Column("username", sa.String(30), nullable=False, unique=True),
    sa.Column("display_name", sa.String(80), nullable=False),
    sa.Column("password_hash", sa.String(256), nullable=False),      # pbkdf2_sha256$itérations$sel$empreinte
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
    sa.Column("last_login_at", sa.DateTime),
)
sessions = sa.Table(
    "sessions", meta, _pk(), _user(index=True),
    sa.Column("token_hash", sa.String(64), nullable=False, unique=True),     # jamais le jeton lui-même
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
    sa.Column("expires_at", sa.DateTime, nullable=False),
)
recovery_codes = sa.Table(                                                    # un code par compte, à usage unique
    "recovery_codes", meta,
    sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("code_hash", sa.String(64), nullable=False),                   # jamais le code lui-même
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
)
login_attempts = sa.Table(
    "login_attempts", meta, _pk(),
    sa.Column("username", sa.String(30), nullable=False, index=True),
    sa.Column("at", sa.DateTime, nullable=False, default=utcnow),
)
plans = sa.Table(
    "plans", meta, _pk(), _user(index=True),
    sa.Column("uid", sa.String(32), nullable=False, unique=True),
    sa.Column("version", sa.Integer, nullable=False, default=1),
    sa.Column("strategy", sa.String(40)), sa.Column("profile", sa.String(40)), sa.Column("currency", sa.String(3)),
    sa.Column("demo", sa.Boolean, nullable=False, default=False),
    sa.Column("data", sa.JSON, nullable=False),
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
    sa.Column("updated_at", sa.DateTime, nullable=False, default=utcnow),
)
plan_versions = sa.Table(
    "plan_versions", meta, _pk(),
    sa.Column("plan_id", sa.Integer, sa.ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True),
    sa.Column("data", sa.JSON, nullable=False),
    sa.Column("archived_at", sa.DateTime, nullable=False, default=utcnow),
)
transactions = sa.Table(
    "transactions", meta, _pk(), _user(index=True),
    sa.Column("uid", sa.String(64), nullable=False),
    sa.Column("date", sa.String(10)), sa.Column("type", sa.String(20)), sa.Column("ticker", sa.String(30)),
    sa.Column("data", sa.JSON, nullable=False),
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
    sa.UniqueConstraint("user_id", "uid"),
)
watchlist = sa.Table(
    "watchlist", meta, _pk(), _user(index=True),
    sa.Column("ticker", sa.String(40), nullable=False),
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
    sa.UniqueConstraint("user_id", "ticker"),
)
drafts = sa.Table(
    "drafts", meta,
    sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("data", sa.JSON, nullable=False),
    sa.Column("updated_at", sa.DateTime, nullable=False, default=utcnow),
)
alert_settings = sa.Table(
    "alert_settings", meta,
    sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("email", sa.String(254), nullable=False, default=""),
    sa.Column("enabled", sa.Boolean, nullable=False, default=False),
    sa.Column("updated_at", sa.DateTime, nullable=False, default=utcnow),
)
alerts_sent = sa.Table(
    "alerts_sent", meta, _pk(),
    sa.Column("key", sa.String(120), nullable=False, index=True),            # compte#plan
    sa.Column("alert_id", sa.String(200), nullable=False),
    sa.Column("sent_at", sa.DateTime, nullable=False, default=utcnow),
    sa.UniqueConstraint("key", "alert_id"),
)
simulations = sa.Table(
    "simulations", meta, _pk(), _user(index=True),
    sa.Column("params", sa.JSON, nullable=False), sa.Column("result", sa.JSON, nullable=False),
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
)
feedback = sa.Table(                                                          # anonyme : aucun lien avec un compte
    "feedback", meta, _pk(),
    sa.Column("note", sa.Integer), sa.Column("screens", sa.JSON, nullable=False), sa.Column("comment", sa.Text),
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
)
audit_log = sa.Table(
    "audit_log", meta, _pk(),
    sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), index=True),
    sa.Column("action", sa.String(40), nullable=False),
    sa.Column("detail", sa.String(200), nullable=False, default=""),
    sa.Column("at", sa.DateTime, nullable=False, default=utcnow),
)
price_series = sa.Table(
    "price_series", meta,
    sa.Column("symbol", sa.String(30), primary_key=True),
    sa.Column("provider", sa.String(30), nullable=False), sa.Column("currency", sa.String(10)),
    sa.Column("fetched_at", sa.DateTime, nullable=False),
    sa.Column("payload", sa.LargeBinary, nullable=False),                    # Parquet : une série par placement
)
jobs = sa.Table(
    "jobs", meta,
    sa.Column("name", sa.String(40), primary_key=True),
    sa.Column("last_run", sa.DateTime, nullable=False),
)
schema_version = sa.Table("schema_version", meta, sa.Column("version", sa.Integer, primary_key=True),
                          sa.Column("applied_at", sa.DateTime, nullable=False, default=utcnow))


def _v1(con: sa.Connection) -> None:
    meta.create_all(con)


def _v2(con: sa.Connection) -> None:
    recovery_codes.create(con, checkfirst=True)


MIGRATIONS = [_v1, _v2]


def upgrade(con: sa.Connection) -> int:
    """Applique les migrations manquantes. Renvoie la version atteinte."""
    if con.dialect.name == "postgresql":        # deux serveurs qui démarrent ensemble : un seul migre
        con.execute(sa.text("SELECT pg_advisory_xact_lock(72651)"))
    schema_version.create(con, checkfirst=True)
    current = con.execute(sa.select(sa.func.max(schema_version.c.version))).scalar() or 0
    for number, step in enumerate(MIGRATIONS, 1):
        if number > current:
            step(con)
            con.execute(schema_version.insert().values(version=number, applied_at=utcnow()))
    return len(MIGRATIONS)
