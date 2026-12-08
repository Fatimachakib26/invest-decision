"""Questionnaire de satisfaction : réponses ANONYMES (aucun identifiant), une ligne JSON par réponse."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from config import ROOT_DIR

FEEDBACK_FILE = ROOT_DIR / "data" / "feedback" / "feedback.jsonl"


def save_feedback(note: int | None, difficult: list[str], comment: str, path: Path = FEEDBACK_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"date": datetime.now().isoformat(timespec="minutes"), "note": note, "ecrans_difficiles": list(difficult),
           "commentaire": comment.strip()[:1000]}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_feedback(path: Path = FEEDBACK_FILE) -> list[dict]:
    try:
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        return []


def difficult_screens(rows: list[dict]) -> Counter:
    return Counter(e for r in rows for e in r.get("ecrans_difficiles", []))
