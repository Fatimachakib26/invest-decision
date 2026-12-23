"""Connexion à la base et transactions.

- `DATABASE_URL` défini : PostgreSQL (données conservées aux redémarrages du site).
- sinon : fichier SQLite data/users/accounts.db (développement, démonstration).

Si `DATABASE_URL` est défini mais injoignable, une erreur claire est levée : l'application ne bascule
JAMAIS en silence sur un fichier local, ce qui ferait croire que les données sont enregistrées.
"""
from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.pool import NullPool

from backend import schema, settings
from config import ROOT_DIR

LOCAL_FILE = ROOT_DIR / "data" / "users" / "accounts.db"


class BackendUnavailable(RuntimeError):
    """La base de données ne répond pas."""


def _plain(x):
    """Types NumPy, dates et ensembles → types JSON."""
    if hasattr(x, "item"):
        return x.item()
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    if isinstance(x, (set, tuple)):
        return list(x)
    return str(x)


def dumps(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=_plain)


class Database:
    def __init__(self, url: str | None = None, path: Path | None = None):
        self.path = None if url else Path(path or LOCAL_FILE)
        self._ready = False
        self._lock = threading.Lock()
        if url:
            args = {"connect_timeout": 8, "prepare_threshold": None} if url.startswith("postgresql") else {}
            self.engine = sa.create_engine(url, json_serializer=dumps, pool_pre_ping=True, pool_size=3, max_overflow=5,
                                           pool_recycle=280, connect_args=args)
        else:
            self.engine = sa.create_engine(f"sqlite:///{self.path}", json_serializer=dumps, poolclass=NullPool,
                                           connect_args={"timeout": 15})
        if self.engine.dialect.name == "sqlite":
            sa.event.listen(self.engine, "connect", self._sqlite_connect)
            sa.event.listen(self.engine, "begin", self._sqlite_begin)

    @staticmethod
    def _sqlite_connect(con, _record) -> None:
        con.isolation_level = None                      # transactions gérées par SQLAlchemy
        con.execute("PRAGMA foreign_keys=ON")

    @staticmethod
    def _sqlite_begin(con) -> None:
        # Écriture : verrou pris dès le début, donc deux écritures simultanées s'attendent au lieu d'échouer.
        con.exec_driver_sql("BEGIN IMMEDIATE" if con.get_execution_options().get("write") else "BEGIN")

    @property
    def kind(self) -> str:
        return "PostgreSQL" if self.engine.dialect.name == "postgresql" else "SQLite (fichier local)"

    @property
    def permanent(self) -> bool:
        """Vrai si les données survivent au redémarrage de l'hébergement."""
        return self.engine.dialect.name != "sqlite"

    def _prepare(self) -> None:
        """Schéma à jour (une fois par processus ; refait si le fichier SQLite a disparu)."""
        if self._ready and (self.path is None or self.path.exists()):
            return
        with self._lock:
            if self._ready and (self.path is None or self.path.exists()):
                return
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.engine.connect().execution_options(write=True) as con, con.begin():
                schema.upgrade(con)
                if self.path:
                    from backend.legacy import import_local
                    import_local(con, self.path.parent)
            self._ready = True

    @contextmanager
    def tx(self, write: bool = True):
        """Une transaction : tout est enregistré, ou rien."""
        try:
            self._prepare()
            with self.engine.connect().execution_options(write=write) as con, con.begin():
                yield con
        except (sa.exc.OperationalError, sa.exc.InterfaceError) as exc:
            raise BackendUnavailable("La base de données ne répond pas. Réessayez dans un instant.") from exc

    def read(self):
        return self.tx(write=False)

    def health(self) -> dict:
        try:
            with self.read() as con:
                v = con.execute(sa.select(sa.func.max(schema.schema_version.c.version))).scalar()
            return {"ok": True, "type": self.kind, "permanent": self.permanent, "schema": v}
        except BackendUnavailable as exc:
            return {"ok": False, "type": self.kind, "permanent": self.permanent, "erreur": str(exc)}


_cache: dict[str, Database] = {}
_cache_lock = threading.Lock()


def get_db(directory: Path | None = None) -> Database:
    """Base par défaut (DATABASE_URL, sinon fichier local) ; `directory` force un fichier SQLite précis."""
    url = None if directory else settings.database_url()
    path = Path(directory) / "accounts.db" if directory else LOCAL_FILE
    key = url or str(path)
    with _cache_lock:
        if key not in _cache:
            _cache[key] = Database(url) if url else Database(path=path)
        return _cache[key]
