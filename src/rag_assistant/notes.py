"""Context notes: extra knowledge from the team, tied to requirement IDs.

Examples: the PO answers an open question ("max quantity is 10"), a change request, an
exact error text. Stored one per line in data/context_notes.jsonl, never edited in place
(a correction is a new note), so the history of what the agent was told is kept.

Notes are untrusted text, like the documents: they are neutralized in prompts (R-A26).

    uv run python -m rag_assistant.notes add --ids FR-24 --role PO --author "Asha" \
        --type answer --answers oq02 --text "Maximum quantity per item is 10."
    uv run python -m rag_assistant.notes list
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

NOTES_FILE = Path("data/context_notes.jsonl")
Role = Literal["PO", "Developer", "Tester"]
NoteType = Literal["answer", "change request", "clarification", "reviewer comment"]


class ContextNote(BaseModel):
    id: str  # "CN-001"
    requirement_ids: list[str] = Field(min_length=1)
    author: str = Field(min_length=1)
    role: Role
    date: str
    type: NoteType
    answers: str = ""  # open question id ("oq02") when type is "answer"
    text: str = Field(min_length=1, max_length=1000)

    def label(self) -> str:
        """How test cases cite the note: [NOTE CN-001, PO, 2026-12-28]."""
        return f"[NOTE {self.id}, {self.role}, {self.date}]"


def load_notes(path: Path = NOTES_FILE) -> list[ContextNote]:
    if not path.exists():
        return []
    return [ContextNote(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]


def add_note(requirement_ids: list[str], author: str, role: Role, note_type: NoteType, text: str,
             answers: str = "", path: Path = NOTES_FILE, known_ids: set[str] | None = None,
             known_questions: set[str] | None = None) -> ContextNote:
    """Append a note. Unknown requirement IDs or open questions are refused (typos)."""
    if known_ids is not None and (bad := [i for i in requirement_ids if i not in known_ids]):
        raise ValueError(f"Unknown requirement IDs: {bad}")
    if note_type == "answer" and not answers:
        raise ValueError("A note of type 'answer' must name the open question it answers (--answers oq02)")
    if answers and known_questions is not None and answers not in known_questions:
        raise ValueError(f"Unknown open question {answers!r}")
    note = ContextNote(id=f"CN-{len(load_notes(path)) + 1:03d}", requirement_ids=requirement_ids,
                       author=author, role=role, date=date.today().isoformat(), type=note_type,
                       answers=answers, text=text)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(note.model_dump_json() + "\n")
    return note


def main() -> None:
    parser = argparse.ArgumentParser(description="Add or list context notes.")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add")
    add.add_argument("--ids", required=True, help="comma-separated requirement IDs, e.g. FR-24,GAP-04")
    add.add_argument("--author", required=True)
    add.add_argument("--role", required=True, choices=["PO", "Developer", "Tester"])
    add.add_argument("--type", required=True, choices=["answer", "change request", "clarification",
                                                       "reviewer comment"])
    add.add_argument("--answers", default="", help="open question id, for --type answer")
    add.add_argument("--text", required=True)
    sub.add_parser("list")
    args = parser.parse_args()

    if args.command == "list":
        for n in load_notes():
            extra = f" answers {n.answers}" if n.answers else ""
            print(f"{n.id} {n.date} {n.role} {n.type}{extra} {n.requirement_ids}: {n.text}")
        return

    import chromadb

    from rag_assistant.index import CHROMA_PATH, open_collection

    data = open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH))).get(include=["metadatas"])
    known_ids = {m["req_id"] for m in data["metadatas"] if m.get("req_id")}
    known_questions = {cid.split("::")[-1] for cid, m in zip(data["ids"], data["metadatas"])
                       if m.get("kind") == "open_question"}
    ids = [i.strip().upper() for i in args.ids.split(",") if i.strip()]
    note = add_note(ids, args.author, args.role, args.type, args.text, args.answers,
                    known_ids=known_ids, known_questions=known_questions)
    print(f"Saved {note.id}. Re-run the analysis for {', '.join(ids)} to use it.")


if __name__ == "__main__":
    main()
