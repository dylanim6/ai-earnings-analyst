"""One JSON file per earnings event in data/predictions/. Git history is the public timestamp."""
from __future__ import annotations

import json
from pathlib import Path

from .config import PRED_DIR


def event_id(ticker: str, report_date: str) -> str:
    return f"{ticker.upper()}_{report_date}"


def path_for(eid: str) -> Path:
    return PRED_DIR / f"{eid}.json"


def exists(eid: str) -> bool:
    return path_for(eid).exists()


def save(record: dict) -> Path:
    PRED_DIR.mkdir(parents=True, exist_ok=True)
    p = path_for(record["id"])
    p.write_text(json.dumps(record, indent=2, default=str) + "\n")
    return p


def load_all() -> list[dict]:
    if not PRED_DIR.exists():
        return []
    return [json.loads(p.read_text()) for p in sorted(PRED_DIR.glob("*.json"))]
