"""The overview: where every requirement stands, and what waits for whom. Code only, no model."""

from __future__ import annotations

from collections import Counter

from rag_assistant.requirements import REQUIREMENT_TYPES
from rag_assistant.review import ReviewFile
from testcase_agent.coverage import requirement_metadata, sort_key
from workbench import mismatch, scripts, sheet, store
from workbench.reviews import state_of
from workbench.store import Problem

# state -> (what a person does next, where)
NEXT = {
    "not analysed": ("Analyse", "review"),
    "changed": ("Analyse again", "review"),
    "waiting": ("Review", "review"),
    "approved": ("Generate test cases", "cases"),
    "in excel": ("Answer open items", "items"),
    "done": ("Review test cases", "cases"),
    "withdrawn": ("", ""),
}


def show() -> dict:
    lookup, review = store.facts(), ReviewFile()
    try:
        path = sheet.pick()
        data, marked = sheet.read(path), scripts.overview(path.name)["cases"]
        differences = len(mismatch.find(path.name)["mismatches"])
    except Problem:  # no Excel yet: the first two stages still have something to show
        path, data, marked, differences = None, {"cases": [], "items": []}, [], 0
    cases = Counter(c["requirement"] for c in data["cases"])
    passing = Counter(c["requirement"] for c in marked if c["result"] == "Passing")
    open_items = Counter(r for i in data["items"] if i["status"] == "Open" and i["type"] != "awaiting review" for r in i["requirements"])
    rows = []
    meta = requirement_metadata(lookup)
    for rid in sorted((r for r, m in meta.items() if m.get("id_type") in REQUIREMENT_TYPES), key=sort_key):
        f = lookup.facts(rid)
        state = state_of(lookup, review.sections.get(rid), review, rid)
        if state == "approved" and cases[rid]:
            state = "in excel" if open_items[rid] else "done"
        rows.append({"id": rid, "text": f.requirement, "section": f.section, "priority": f.priority, "basis": f.basis_status,
                     "changed_by": f.changed_by, "state": state, "next": NEXT[state][0], "where": NEXT[state][1],
                     "cases": cases[rid], "open_items": open_items[rid], "passing": passing[rid]})
    live = [r for r in rows if r["state"] != "withdrawn"]
    waiting_for = Counter(i["for"] for i in data["items"] if i["status"] == "Open" and i["type"] != "awaiting review")
    return {
        "requirements": rows, "workbook": path.name if path else "", "waiting_for": waiting_for, "mismatches": differences,
        "stages": [
            {"name": "Requirements", "count": len(live)},
            {"name": "Analysed", "count": sum(r["state"] != "not analysed" for r in live)},
            {"name": "Approved", "count": sum(r["state"] in ("approved", "in excel", "done") for r in live)},
            {"name": "With test cases", "count": sum(r["cases"] > 0 for r in live)},
            {"name": "With a passing script", "count": sum(r["passing"] > 0 for r in live)},
        ],
        "to_review": sum(r["state"] == "waiting" for r in rows),
        "cases_to_review": sum(not c["review"] for c in data["cases"]),
    }
