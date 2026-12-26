"""What every other module of the workbench shares: file places, the facts, safe names, the audit log.

All paths are relative to the project folder, like in the agents, so a test can run in a temporary one.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from pathlib import Path

OUTPUT = Path("output")
DOCS = Path("docs")
UI = Path("data/ui")
AUDIT = UI / "audit.jsonl"

FILES = threading.RLock()  # one writer at a time for the review file and the Excel files


class Problem(Exception):
    """Something the person can fix. app.py sends the text to the page."""

    def __init__(self, text: str, status: int = 422):
        super().__init__(text)
        self.status = status


def one_line(text: object, limit: int = 1000) -> str:
    """Typed text for a file that is read line by line: no line breaks, no extra spaces."""
    return " ".join(str(text or "").split())[:limit]


def words(text: str) -> str:
    """For comparing two texts: same words, any case, spaces or closing full stop."""
    return " ".join(str(text or "").lower().split()).rstrip(".")


def output_file(name: str, pattern: str = r"[\w.-]+\.(xlsx|md|json)") -> Path:
    """A file directly in output/. Any other path is refused."""
    if not re.fullmatch(pattern, name) or not (OUTPUT / name).is_file():
        raise Problem(f"There is no file {name!r} in the output folder.", 404)
    return OUTPUT / name


def audit(who: dict, action: str, **details) -> None:
    """One line per action a person took in the page."""
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    line = {"at": datetime.now().isoformat(timespec="seconds"), **who, "action": action, **details}
    with open(AUDIT, "a") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


_facts: dict = {"key": None, "value": None}
_facts_lock = threading.Lock()


def forget_index() -> None:
    """After a document was loaded: read the index again. Chroma keeps an old copy per process."""
    from chromadb.api.client import SharedSystemClient
    SharedSystemClient.clear_system_cache()
    _facts["key"] = None


def facts():
    """The requirement facts, without a model call. Read again only when a file behind them changed."""
    from rag_assistant.index import CHROMA_PATH
    from rag_assistant.notes import NOTES_FILE
    from rag_assistant.oq_links import LINKS_FILE

    with _facts_lock:
        key = [p.stat().st_mtime_ns if p.exists() else 0 for p in (CHROMA_PATH / "chroma.sqlite3", NOTES_FILE, LINKS_FILE)]
        if _facts["value"] is None or _facts["key"] != key:
            from testcase_agent.__main__ import _facts as build
            _facts["value"] = build()
            _facts["key"] = [p.stat().st_mtime_ns if p.exists() else 0
                             for p in (CHROMA_PATH / "chroma.sqlite3", NOTES_FILE, LINKS_FILE)]
        return _facts["value"]
