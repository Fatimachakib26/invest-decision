"""Comptes et sessions.

- Mots de passe : PBKDF2-HMAC-SHA256, 600 000 itérations, sel aléatoire ; les anciennes empreintes
  (200 000) sont renforcées à la connexion suivante.
- Verrouillage : 5 échecs en 15 minutes bloquent l'identifiant jusqu'à la fin de cette fenêtre.
- Sessions : jeton aléatoire de 256 bits ; seule son empreinte est stockée, il expire et se révoque.
- Mot de passe oublié : code de secours aléatoire (79 bits), stocké sous forme d'empreinte, valable une fois,
  soumis au même verrouillage que la connexion.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta

import sqlalchemy as sa

from backend import schema as S
from backend.db import Database

ITERATIONS = 600_000
MAX_FAILURES, WINDOW = 5, timedelta(minutes=15)
SESSION_DAYS = 14
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"     # sans I, L, O, 0 ni 1, faciles à confondre
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,30}$")


@dataclass(frozen=True)
class Login:
    ok: bool
    username: str = ""
    message: str = ""
    locked: bool = False                                # trop d'essais : mot de passe non vérifié


def norm(username: str) -> str:
    return (username or "").strip().lower()


def hash_password(password: str) -> str:
    iterations, salt = ITERATIONS, secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations)).hex()
    except ValueError:
        return False
    return hmac.compare_digest(got, digest)


_DUMMY = "pbkdf2_sha256$600000$" + "00" * 16 + "$" + "00" * 32


def check_password(password: str, confirm: str) -> list[str]:
    errs = []
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        errs.append("Mot de passe : au moins 8 caractères, avec au moins une lettre et un chiffre.")
    if len(password) > 200:
        errs.append("Mot de passe : 200 caractères au maximum.")
    if password != confirm:
        errs.append("Les deux mots de passe sont différents : retapez-les à l'identique.")
    return errs


def check_new(username: str, password: str, confirm: str) -> list[str]:
    """Erreurs de saisie, chacune avec la façon de la corriger."""
    errs = []
    if not USERNAME_RE.match(username):
        errs.append("Identifiant : 3 à 30 caractères, lettres minuscules, chiffres, « . », « _ » ou « - » "
                    "(exemple : fatima.c).")
    return errs + check_password(password, confirm)


def user_id(con: sa.Connection, username: str) -> int | None:
    return con.execute(sa.select(S.users.c.id).where(S.users.c.username == norm(username))).scalar()


def audit(con: sa.Connection, uid: int | None, action: str, detail: str = "") -> None:
    con.execute(S.audit_log.insert().values(user_id=uid, action=action, detail=detail[:200]))


def register(db: Database, username: str, password: str, confirm: str, display_name: str = "") -> list[str]:
    username = norm(username)
    errs = check_new(username, password, confirm)
    taken = "Cet identifiant existe déjà : connectez-vous ou choisissez-en un autre."
    with db.read() as con:
        if user_id(con, username):
            errs.append(taken)
    if errs:
        return errs
    stored = hash_password(password)                    # calcul long : hors de la transaction d'écriture
    try:
        with db.tx() as con:
            uid = con.execute(S.users.insert().values(username=username, password_hash=stored, display_name=(
                display_name.strip() or username)[:80])).inserted_primary_key[0]
            audit(con, uid, "compte_cree")
    except sa.exc.IntegrityError:                       # créé au même instant par quelqu'un d'autre
        return [taken]
    return []


def _locked(con: sa.Connection, username: str) -> str:
    """Message d'attente si l'identifiant a trop d'échecs récents, sinon une chaîne vide."""
    fails = con.execute(sa.select(S.login_attempts.c.at).where(
        S.login_attempts.c.username == username, S.login_attempts.c.at > S.utcnow() - WINDOW)
        .order_by(S.login_attempts.c.at)).scalars().all()
    if len(fails) < MAX_FAILURES:
        return ""
    wait = max(1, int((fails[-MAX_FAILURES] + WINDOW - S.utcnow()).total_seconds() // 60) + 1)
    return f"Trop d'essais. Par sécurité, réessayez dans {wait} min."


def login(db: Database, username: str, password: str) -> Login:
    username = norm(username)[:30]
    since = S.utcnow() - WINDOW
    with db.read() as con:
        wait = _locked(con, username)
        row = con.execute(sa.select(S.users.c.id, S.users.c.password_hash)
                          .where(S.users.c.username == username)).first()
    if wait:
        return Login(False, username, wait, locked=True)
    ok = verify_password(password, row.password_hash if row else _DUMMY) and row is not None   # même durée si inconnu
    with db.tx() as con:
        if not ok:
            con.execute(S.login_attempts.insert().values(username=username, at=S.utcnow()))
            if row:
                audit(con, row.id, "connexion_refusee")
            return Login(False, username, "Identifiant ou mot de passe incorrect.")
        con.execute(S.login_attempts.delete().where(sa.or_(S.login_attempts.c.username == username,
                                                           S.login_attempts.c.at < since)))
        values = {"last_login_at": S.utcnow()}
        if int(row.password_hash.split("$")[1]) < ITERATIONS:
            values["password_hash"] = hash_password(password)
        con.execute(S.users.update().where(S.users.c.id == row.id).values(**values))
        audit(con, row.id, "connexion")
    return Login(True, username)


# ----------------------------------------------------------------- sessions
def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def open_session(db: Database, username: str, days: int = SESSION_DAYS) -> str:
    """Crée une session et renvoie son jeton (affiché une seule fois, à garder par le navigateur)."""
    token = secrets.token_urlsafe(32)
    with db.tx() as con:
        uid = user_id(con, username)
        if uid is None:
            raise KeyError("Compte introuvable.")
        con.execute(S.sessions.delete().where(S.sessions.c.expires_at < S.utcnow()))
        con.execute(S.sessions.insert().values(user_id=uid, token_hash=_digest(token),
                                               expires_at=S.utcnow() + timedelta(days=days)))
    return token


def resume_session(db: Database, token: str | None) -> str | None:
    """Identifiant du compte si le jeton est valide, sinon None."""
    if not token or len(token) > 200:
        return None
    with db.read() as con:
        return con.execute(sa.select(S.users.c.username).join(S.sessions, S.sessions.c.user_id == S.users.c.id).where(
            S.sessions.c.token_hash == _digest(token), S.sessions.c.expires_at > S.utcnow())).scalar()


def close_session(db: Database, token: str | None) -> None:
    if token:
        with db.tx() as con:
            con.execute(S.sessions.delete().where(S.sessions.c.token_hash == _digest(token)))


# ----------------------------------------------------------------- gestion du compte
def change_password(db: Database, username: str, current: str, new: str, confirm: str) -> list[str]:
    """Change le mot de passe et ferme toutes les sessions ouvertes."""
    errs = check_password(new, confirm)
    if errs:
        return errs
    check = login(db, username, current)
    if not check.ok:
        return [check.message if check.locked else "Le mot de passe actuel est incorrect."]
    stored = hash_password(new)
    with db.tx() as con:
        uid = user_id(con, username)
        con.execute(S.users.update().where(S.users.c.id == uid).values(password_hash=stored))
        con.execute(S.sessions.delete().where(S.sessions.c.user_id == uid))
        audit(con, uid, "mot_de_passe_change")
    return []


def _clean_code(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def create_recovery_code(db: Database, username: str) -> str:
    """Nouveau code de secours : il remplace le précédent et n'est affiché qu'une fois."""
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(16))
    with db.tx() as con:
        uid = user_id(con, username)
        if uid is None:
            raise KeyError("Compte introuvable.")
        con.execute(S.recovery_codes.delete().where(S.recovery_codes.c.user_id == uid))
        con.execute(S.recovery_codes.insert().values(user_id=uid, code_hash=_digest(raw)))
        audit(con, uid, "code_de_secours_cree")
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def has_recovery_code(db: Database, username: str) -> bool:
    with db.read() as con:
        return con.execute(sa.select(S.recovery_codes.c.user_id).where(
            S.recovery_codes.c.user_id == user_id(con, username))).scalar() is not None


def reset_password(db: Database, username: str, code: str, new: str, confirm: str) -> list[str]:
    """Mot de passe oublié : le code de secours permet d'en choisir un autre. Il ne sert qu'une fois."""
    errs = check_password(new, confirm)
    if errs:
        return errs
    username = norm(username)[:30]
    with db.read() as con:
        wait = _locked(con, username)
        row = con.execute(sa.select(S.recovery_codes.c.user_id, S.recovery_codes.c.code_hash).join(
            S.users, S.users.c.id == S.recovery_codes.c.user_id).where(S.users.c.username == username)).first()
    if wait:
        return [wait]
    ok = hmac.compare_digest(_digest(_clean_code(code)), row.code_hash if row else "0" * 64) and row is not None
    stored = hash_password(new) if ok else ""
    with db.tx() as con:
        # Le code est supprimé en premier : deux demandes simultanées ne peuvent pas l'utiliser toutes les deux
        used = ok and con.execute(S.recovery_codes.delete().where(S.recovery_codes.c.user_id == row.user_id,
                                                                  S.recovery_codes.c.code_hash == row.code_hash)).rowcount
        if not used:
            con.execute(S.login_attempts.insert().values(username=username, at=S.utcnow()))
            return ["Identifiant ou code de secours incorrect."]
        con.execute(S.users.update().where(S.users.c.id == row.user_id).values(password_hash=stored))
        con.execute(S.sessions.delete().where(S.sessions.c.user_id == row.user_id))
        con.execute(S.login_attempts.delete().where(S.login_attempts.c.username == username))
        audit(con, row.user_id, "mot_de_passe_reinitialise")
    return []


def delete_account(db: Database, username: str, password: str) -> list[str]:
    """Efface le compte et toutes ses données (plans, opérations, alertes, journal)."""
    check = login(db, username, password)
    if not check.ok:
        return [check.message if check.locked else "Mot de passe incorrect : le compte n'a pas été supprimé."]
    with db.tx() as con:
        con.execute(S.alerts_sent.delete().where(S.alerts_sent.c.key.startswith(norm(username) + "#", autoescape=True)))
        con.execute(S.users.delete().where(S.users.c.username == norm(username)))
    return []
