"""Open items register: one list of open items across all runs (G6, R-T17).

Each run of Agent 2 used to start a fresh Open items list, so nobody could see what had been
open since last week, and a Tester who marked an item Resolved was asked again next run.
Stable item IDs (analysis.item_id) make a register possible:

  data/open_items_register.jsonl, one line per item ID:
  {id, requirement_id, type, text, raised_for, status, answer, first_seen, last_seen, closed_on}

- sync_run: after generate, every item of the run is added or refreshed; the run's items take
  the register's status, answer and first-seen date, so a resolved item stays resolved.
- record: on import, an Answer or a Status of Resolved closes the item.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from rag_assistant.analysis import OpenItem

REGISTER_FILE = Path("data/open_items_register.jsonl")


def load(path: Path = REGISTER_FILE) -> dict[str, dict]:
    if not path.exists():
        return {}
    rows = (json.loads(line) for line in path.read_text().splitlines() if line.strip())
    return {r["id"]: r for r in rows}


def save(register: dict[str, dict], path: Path = REGISTER_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in register.values()))


def sync_run(items: list[OpenItem], path: Path = REGISTER_FILE, today: str | None = None) -> dict[str, int]:
    today = today or date.today().isoformat()
    register = load(path)
    counts = {"new": 0, "still open": 0, "resolved earlier": 0}
    for i in items:
        r = register.get(i.id)
        if r is None:
            register[i.id] = {"id": i.id, "requirement_id": i.requirement_id, "type": i.type, "text": i.text,
                              "raised_for": i.raised_for, "status": "Open", "answer": "",
                              "first_seen": today, "last_seen": today, "closed_on": ""}
            counts["new"] += 1
        else:
            r.update(last_seen=today, text=i.text)
            counts["resolved earlier" if r["status"] == "Resolved" else "still open"] += 1
        r = register[i.id]
        i.first_seen, i.status, i.answer = r["first_seen"], r["status"], r["answer"]
    save(register, path)
    return counts


def record(item_id: str, status: str, answer: str, path: Path = REGISTER_FILE, today: str | None = None) -> None:
    """Import: an answer or Status Resolved closes the item; Status Open reopens it."""
    register = load(path)
    r = register.get(item_id)
    if r is None:
        return
    closed = bool(answer) or status.lower() == "resolved"
    r.update(status="Resolved" if closed else "Open", answer=answer or r["answer"],
             closed_on=(today or date.today().isoformat()) if closed else "")
    save(register, path)


def still_open(path: Path = REGISTER_FILE) -> list[dict]:
    return [r for r in load(path).values() if r["status"] == "Open"]
