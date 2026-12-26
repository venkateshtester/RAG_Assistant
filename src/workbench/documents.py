"""The source documents: what is loaded, and adding one. Loading itself is the run "index" (jobs.py)."""

from __future__ import annotations

import re
import shutil
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from workbench import store
from workbench.store import DOCS, OUTPUT, Problem

MAX_BYTES = 10_000_000


def show() -> list[dict]:
    metas = store.facts().r.metas.values()
    rows = {}
    for m in metas:
        d = rows.setdefault(m["source"], {"name": m["source"], "title": m.get("title", ""), "date": m.get("date", ""), "parts": 0,
                                          "ids": Counter(), "loaded": True, "on_disk": (DOCS / m["source"]).exists()})
        d["parts"] += 1
        if m.get("id_type"):
            d["ids"][m["id_type"]] += 1
    for f in sorted(DOCS.glob("*.docx")):
        if f.name not in rows and not f.name.startswith("~$"):
            rows[f.name] = {"name": f.name, "title": "", "date": "", "parts": 0, "ids": {}, "loaded": False, "on_disk": True}
    return list(rows.values())


def add(name: str, content: bytes, replace: bool, who: dict) -> dict:
    """Store an uploaded Word file in docs/ after reading it once, so a file that cannot work is refused here."""
    from rag_assistant.ingest import parse_docx

    if not re.fullmatch(r"[A-Za-z0-9][\w .()-]*\.docx", name):
        raise Problem("Only Word files (.docx) can be added. Use letters, digits, spaces, - and _ in the name.")
    if len(content) > MAX_BYTES:
        raise Problem("The file is larger than 10 MB.")
    target = DOCS / name
    if target.exists() and not replace:
        raise Problem(f"{name} is already in the docs folder.", 409)
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / name
        copy.write_bytes(content)
        try:
            chunks = parse_docx(copy)
        except Exception as e:  # python-docx raises many kinds for a damaged or renamed file
            raise Problem(f"This is not a readable Word file ({type(e).__name__}).")
        ids = [c.req_id for c in chunks if c.req_id]
        if not ids:
            raise Problem("No requirement IDs such as FR-01 were found. Requirements must be Word table rows with an ID column.")
        lookup = store.facts()
        taken = sorted({i for i in ids if i in lookup.r.by_req and lookup.r.metas[lookup.r.by_req[i]]["source"] != name})
        if taken:
            raise Problem(f"Another loaded document already uses these IDs: {', '.join(taken[:10])}.")
        if target.exists():
            history = OUTPUT / "history"
            history.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, history / f"{target.stem}-replaced-{datetime.now():%Y-%m-%d-%H%M%S}.docx")
        DOCS.mkdir(exist_ok=True)
        shutil.copyfile(copy, target)
    store.audit(who, "added document", document=name)
    return {"name": name, "parts": len(chunks), "ids": Counter(i.split("-")[0] for i in ids)}
