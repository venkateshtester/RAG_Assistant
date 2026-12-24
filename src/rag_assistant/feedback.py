"""User feedback on answers: thumbs up or down, with an optional comment.

docs/scope.md Q4: the assistant may "read + log feedback". This file is the logging part.
Records are appended to data/feedback.jsonl (one JSON object per line, never rewritten),
and carry the answer's request_id, so a rating can be matched to its trace line.
The CLI uses it now; the FastAPI /feedback endpoint will use the same function.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Literal

from rag_assistant.answer import AnswerResult

FEEDBACK_FILE = Path("data/feedback.jsonl")
Rating = Literal["up", "down"]


def record_feedback(answer: AnswerResult | dict, rating: Rating, comment: str = "",
                    path: Path = FEEDBACK_FILE) -> dict:
    """Append one rating for one answer and return the stored record.

    answer: the AnswerResult (CLI), or its trace record found by request_id (API).
    """
    if rating not in ("up", "down"):
        raise ValueError(f"rating must be 'up' or 'down', not {rating!r}")
    if isinstance(answer, AnswerResult):
        answer = {"request_id": answer.request_id, "question": answer.question, "status": answer.status,
                  "cited_ids": [c.id for c in answer.citations], "verified": answer.verified}
    record = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        **{k: answer.get(k) for k in ("request_id", "question", "status", "cited_ids", "verified")},
        "rating": rating,
        "comment": comment.strip()[:500],  # keep it short; it is free text from a user
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(record) + "\n")
    return record


def read_jsonl(path: Path) -> list[dict]:
    """All records of a JSONL file (or of every *.jsonl file in a folder). Bad lines are skipped."""
    files = sorted(path.glob("*.jsonl")) if path.is_dir() else [path] if path.exists() else []
    records = []
    for file in files:
        for line in file.read_text().splitlines():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # a half-written line must not break the report
    return records


def find_trace(request_id: str, trace_dir: Path) -> dict | None:
    """The trace record of one answer, newest files first; None if unknown."""
    for file in sorted(trace_dir.glob("*.jsonl"), reverse=True):
        for record in read_jsonl(file):
            if record.get("request_id") == request_id:
                return record
    return None
