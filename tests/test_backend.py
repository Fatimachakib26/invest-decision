"""Backend : comptes, sessions, isolation, écritures simultanées, migration, journal.

Les tests tournent sur SQLite, et aussi sur PostgreSQL si TEST_DATABASE_URL est défini
(base de TEST : son schéma `public` est vidé).
"""
import os
import threading
from datetime import timedelta

import pytest
import sqlalchemy as sa

from backend import auth, legacy, store
from backend import schema as S
from backend.db import BackendUnavailable, Database

PG = os.environ.get("TEST_DATABASE_URL")
PW = "motdepasse1"


@pytest.fixture(autouse=True)
def fast_hash(monkeypatch):
    monkeypatch.setattr(auth, "ITERATIONS", 1000)


@pytest.fixture(params=["sqlite", pytest.param("postgres", marks=pytest.mark.skipif(not PG, reason="TEST_DATABASE_URL absent"))])
def db(request, tmp_path):
    if request.param == "sqlite":
        return Database(path=tmp_path / "accounts.db")
    d = Database(PG)
    with d.engine.begin() as con:
        con.execute(sa.text("DROP SCHEMA public CASCADE"))
        con.execute(sa.text("CREATE SCHEMA public"))
    return d


def _user(db, name="salma"):
    assert auth.register(db, name, PW, PW, name.title()) == []
    return name


def test_simultaneous_writes_do_not_lose_other_accounts(db):
    """Ancien défaut : chaque écriture réécrivait tous les comptes et pouvait effacer ceux des autres."""
    names = [_user(db, f"user{i}") for i in range(6)]
    errors = []

    def work(n):
        try:
            for k in range(5):
                store.save_plan(db, n, {"mensuel": k})
                store.set_watched(db, n, ["SPY", n])
        except Exception as exc:
            errors.append(exc)
    ts = [threading.Thread(target=work, args=(n,)) for n in names]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errors == []
    assert all(len(store.plans(db, n)) == 5 and store.watched(db, n) == ["SPY", n] for n in names)


def test_lockout_after_failures_and_reset_after_window(db, monkeypatch):
    u = _user(db)
    for _ in range(auth.MAX_FAILURES):
        assert not auth.login(db, u, "faux").ok
    r = auth.login(db, u, PW)                                     # même le bon mot de passe est refusé
    assert not r.ok and "Trop d'essais" in r.message
    real = S.utcnow
    monkeypatch.setattr(S, "utcnow", lambda: real() + auth.WINDOW + timedelta(minutes=1))
    assert auth.login(db, u, PW).ok


def test_unknown_user_gets_the_same_message(db):
    u = _user(db)
    assert auth.login(db, u, "faux").message == auth.login(db, "inconnu", "faux").message


def test_old_hash_is_strengthened_at_login(db, monkeypatch):
    u = _user(db)
    monkeypatch.setattr(auth, "ITERATIONS", 2000)
    assert auth.login(db, u, PW).ok
    with db.read() as con:
        assert "$2000$" in con.execute(sa.select(S.users.c.password_hash)).scalar()
    assert auth.login(db, u, PW).ok


def test_session_lifecycle(db):
    u = _user(db)
    token = auth.open_session(db, u)
    with db.read() as con:
        assert token not in con.execute(sa.select(S.sessions.c.token_hash)).scalars().all()
    assert auth.resume_session(db, token) == u
    assert auth.resume_session(db, "autre") is None and auth.resume_session(db, None) is None
    auth.close_session(db, token)
    assert auth.resume_session(db, token) is None
    assert auth.resume_session(db, auth.open_session(db, u, days=-1)) is None      # expirée


def test_locked_account_is_not_told_its_password_is_wrong(db):
    u = _user(db)
    for _ in range(auth.MAX_FAILURES):
        auth.login(db, u, "faux")
    assert "Trop d'essais" in auth.change_password(db, u, PW, "nouveau123", "nouveau123")[0]
    assert "Trop d'essais" in auth.delete_account(db, u, PW)[0]


def test_change_password_closes_sessions(db):
    u = _user(db)
    token = auth.open_session(db, u)
    assert auth.change_password(db, u, "faux", "nouveau123", "nouveau123")
    assert auth.change_password(db, u, PW, "nouveau123", "nouveau123") == []
    assert auth.resume_session(db, token) is None
    assert not auth.login(db, u, PW).ok and auth.login(db, u, "nouveau123").ok


def test_recovery_code_gives_the_account_back_once(db):
    u, new = _user(db), "nouveau123"
    assert not auth.has_recovery_code(db, u)
    old, code = auth.create_recovery_code(db, u), auth.create_recovery_code(db, u)
    with db.read() as con:
        assert code not in con.execute(sa.select(S.recovery_codes.c.code_hash)).scalars().all()
    token = auth.open_session(db, u)
    assert auth.reset_password(db, u, old, new, new)                          # remplacé par le deuxième
    assert auth.reset_password(db, u, code, "court", "court") and auth.has_recovery_code(db, u)
    assert auth.reset_password(db, f" {u.upper()} ", code.lower().replace("-", " "), new, new) == []
    assert auth.resume_session(db, token) is None and auth.login(db, u, new).ok and not auth.login(db, u, PW).ok
    assert auth.reset_password(db, u, code, PW, PW)                           # valable une seule fois


def test_recovery_code_cannot_be_guessed(db):
    u = _user(db)
    code = auth.create_recovery_code(db, u)
    wrong = [auth.reset_password(db, n, "AAAA-BBBB", PW, PW) for n in (u, "inconnu")]
    assert wrong[0] == wrong[1]                                                # ne dit pas si le compte existe
    for _ in range(auth.MAX_FAILURES):
        auth.reset_password(db, u, "", PW, PW)
    assert "Trop d'essais" in auth.reset_password(db, u, code, "nouveau123", "nouveau123")[0]
    assert auth.login(db, u, PW).locked


def test_existing_database_receives_the_new_table(tmp_path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'v1.db'}")
    with engine.begin() as con:
        S._v1(con)
        S.recovery_codes.drop(con)                                             # base créée avant les codes de secours
        con.execute(S.schema_version.insert().values(version=1))
        assert S.upgrade(con) == len(S.MIGRATIONS) and sa.inspect(con).has_table("recovery_codes")
        assert S.upgrade(con) == len(S.MIGRATIONS)


def test_plan_versions_are_kept_and_owned(db):
    a, b = _user(db, "alice"), _user(db, "bob")
    key = store.save_plan(db, a, {"mensuel": 100.0, "strategie": "Rendement"})
    store.replace_plan(db, a, key, {"mensuel": 200.0})
    store.replace_plan(db, a, key, {"mensuel": 300.0})
    p = store.plans(db, a)[0]
    assert (p["id"], p["mensuel"], p["version"]) == (key, 300.0, 3)
    assert [v["mensuel"] for v in p["versions"]] == [100.0, 200.0]
    for attempt in (lambda: store.replace_plan(db, b, key, {}), lambda: store.delete_plan(db, b, key)):
        with pytest.raises(KeyError):
            attempt()
    assert store.plans(db, b) == []


def test_transactions_are_idempotent_and_ordered(db):
    u = _user(db)
    txs = [{"id": "1", "date": "2026-01-02", "type": "versement", "montant": 10.0}, {"id": "2", "type": "achat"}]
    assert store.add_transactions(db, u, txs) == 2
    assert store.add_transactions(db, u, txs) == 0                # double clic : pas de doublon
    assert [t["id"] for t in store.transactions(db, u)] == ["1", "2"]


def test_simulations_keep_last_twenty(db):
    u = _user(db)
    for i in range(25):
        store.save_simulation(db, u, {"i": i}, {})
    s = store.simulations(db, u)
    assert len(s) == 20 and s[0]["params"]["i"] == 24


def test_delete_account_erases_everything(db):
    u, other = _user(db), _user(db, "autre")
    key = store.save_plan(db, u, {"mensuel": 1})
    store.replace_plan(db, u, key, {"mensuel": 2})
    store.add_transactions(db, u, [{"id": "1"}])
    store.set_alerts(db, u, "a@b.co", True)
    store.record_alerts(db, f"{u}#x", {"perte"})
    store.save_draft(db, u, {"step": 1})
    auth.create_recovery_code(db, u)
    store.save_plan(db, other, {"mensuel": 9})
    assert auth.delete_account(db, u, "faux") and store.plans(db, u)
    assert auth.delete_account(db, u, PW) == []
    with db.read() as con:
        for t in (S.plan_versions, S.transactions, S.alert_settings, S.alerts_sent, S.drafts, S.recovery_codes):
            assert con.execute(sa.select(sa.func.count()).select_from(t)).scalar() == 0
    assert len(store.plans(db, other)) == 1


def test_export_has_all_data_but_no_password(db):
    u = _user(db)
    store.save_plan(db, u, {"mensuel": 1})
    out = store.export(db, u)
    assert out["plans"] and out["compte"]["username"] == u and "pbkdf2" not in str(out)


def test_job_is_claimed_once_per_period(db):
    got = []
    ts = [threading.Thread(target=lambda: got.append(store.claim_job(db, "x", timedelta(hours=1)))) for _ in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(got) == [False] * 4 + [True]
    assert store.claim_job(db, "x", timedelta(seconds=0))


def test_legacy_table_is_imported_once(tmp_path):
    import json
    import sqlite3
    con = sqlite3.connect(tmp_path / "accounts.db")
    con.execute("CREATE TABLE comptes (identifiant TEXT PRIMARY KEY, donnees TEXT, modifie_le TEXT)")
    rec = {"salt": "00", "hash": "ff", "nom": "Ali", "plans": [{"mensuel": 5, "enregistre_le": "2026-02-03T10:00",
           "versions": [{"mensuel": 4}]}], "transactions": [{"id": "t"}], "surveillance": ["SPY"],
           "alertes": {"email": "a@b.co", "actif": True}, "brouillon": {"step": 2}}
    con.execute("INSERT INTO comptes VALUES ('ali', ?, '')", (json.dumps(rec),))
    con.commit()
    con.close()
    for _ in range(2):
        d = Database(path=tmp_path / "accounts.db")
        p = store.plans(d, "ali")
        assert len(p) == 1 and p[0]["mensuel"] == 5 and p[0]["versions"] == [{"mensuel": 4}]
    assert store.draft(d, "ali") == {"step": 2} and store.watched(d, "ali") == ["SPY"]
    assert store.alert_settings(d, "ali")["actif"] and store.transactions(d, "ali") == [{"id": "t"}]
    assert legacy.import_local.__doc__


def test_unreachable_database_raises_and_never_falls_back():
    d = Database("postgresql+psycopg://x:x@127.0.0.1:1/x")
    with pytest.raises(BackendUnavailable):
        store.plans(d, "x")
    assert d.health()["ok"] is False


def test_database_url_formats(monkeypatch):
    from backend import settings
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@h/db?sslmode=require")
    assert settings.database_url() == "postgresql+psycopg://u:p@h/db?sslmode=require"
