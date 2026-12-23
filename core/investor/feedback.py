"""Questionnaire de satisfaction : réponses ANONYMES (aucun lien avec un compte), table `feedback`."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import sqlalchemy as sa

from backend import schema as S
from backend import store
from backend.db import get_db


def save_feedback(note: int | None, difficult: list[str], comment: str, directory: Path | None = None) -> None:
    store.save_feedback(get_db(directory), note, difficult, comment)


def load_feedback(directory: Path | None = None) -> list[dict]:
    with get_db(directory).read() as con:
        rows = con.execute(sa.select(S.feedback).order_by(S.feedback.c.id)).all()
    return [{"date": r.created_at, "note": r.note, "ecrans_difficiles": r.screens, "commentaire": r.comment} for r in rows]


def difficult_screens(rows: list[dict]) -> Counter:
    return Counter(e for r in rows for e in r.get("ecrans_difficiles", []))
