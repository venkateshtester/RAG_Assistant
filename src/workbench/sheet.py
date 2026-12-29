"""Agent 2's Excel as data: test cases and open items, and edits of the columns that belong to people.

Columns are found by name, like in export.py. Every edit reads the file fresh and changes only its own cells."""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import date
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment

from script_agent.cases import read_cases
from testcase_agent import register
from testcase_agent.export import AUTOMATION_COLUMN, FUNCTIONAL_COLUMN, RESULT_STATUS, REVIEWED_COLUMN, automation_list, norm
from testcase_agent.feedback import IMPORTED, REVIEWS
from testcase_agent.update import coverage_path, lock_file, out_of_date
from workbench import store
from workbench.store import OUTPUT, Problem, one_line, output_file

AUTOMATION = norm(AUTOMATION_COLUMN)
RESULTS = ("Pass", "Fail", "Pending Result Verification")
FROM_REVIEW = re.compile(r" \(review file, ([A-Z]+-[A-Z0-9-]+)\)$")  # added by update.apply_review_answers
_cache: dict[Path, tuple[int, dict]] = {}


def names() -> list[str]:
    """Newest first."""
    return sorted((f.name for f in OUTPUT.glob("testcases-*.xlsx")), reverse=True)


def pick(name: str = "") -> Path:
    if name:
        return output_file(name, r"testcases-[\w.-]+\.xlsx")
    if not (found := names()):
        raise Problem("There is no test case Excel yet. Generate one first.", 404)
    return OUTPUT / found[0]


def _header(ws) -> dict[str, int]:
    return {norm(c.value): n for n, c in enumerate(ws[1], start=1)}


def _text(v) -> str:
    return "" if v is None else str(v).strip()


def read(path: Path) -> dict:
    """{'cases': [...], 'items': [...]}. Kept in memory until the file changes."""
    changed = path.stat().st_mtime_ns
    if path not in _cache or _cache[path][0] != changed:
        _cache[path] = (changed, _read(path))
    return _cache[path][1]


def _read(path: Path) -> dict:
    wb = load_workbook(path)
    rows = [[_text(v) for v in r] for r in wb.worksheets[0].iter_rows(values_only=True)]
    keys = [norm(k) for k in rows[0]]
    cases: list[dict] = []
    for r in (dict(zip(keys, row)) for row in rows[1:]):
        if r["test case no"]:
            cases.append({
                "id": r["test case no"], "requirement": r["requirement id"], "title": r["test case description"],
                "condition": r["test condition description"], "area": r["module"], "type": r["type"],
                "priority": r.get("priority (high/medium/low)", ""), "covers": r["covers"], "why": r["why this test"],
                "basis": r["basis"], "status": r["status"] or "Draft", "version": r["version"], "notes": r["notes"],
                "preconditions": next((v for k, v in r.items() if k.startswith("prerequisite")), ""),
                "review": r["review"], "comment": r["reviewer comment"],
                "automate": r.get(AUTOMATION, "").lower() == "yes", "executed": r.get("execution date", ""),
                "result": next((v for k, v in r.items() if k.startswith(RESULT_STATUS)), ""), "result_text": r.get("result", ""),
                "execution_review": r.get(norm(REVIEWED_COLUMN), ""), "steps": []})
        if cases and (r["test steps"] or r["expected result"]):
            cases[-1]["steps"].append({"action": r["test steps"], "expected": r["expected result"], "source": r["step source"],
                                       "note": "" if r["test case no"] else r["notes"]})
    items = []
    if "Open items" in wb.sheetnames:
        rows = [[_text(v) for v in r] for r in wb["Open items"].iter_rows(values_only=True)]
        keys = [norm(k) for k in rows[0]]
        for r in (dict(zip(keys, row)) for row in rows[1:]):
            if r["item id"]:
                items.append({"id": r["item id"], "requirements": [x.strip() for x in r["requirement id"].split(",") if x.strip()],
                              "cases": r["test case id"], "type": r["type"], "text": r["question / gap"], "for": r["raised for"],
                              "status": r["status"] or "Open", "answer": r["answer"], "since": r.get("first seen", "")})
    return {"cases": cases, "items": items}


def show(name: str = "") -> dict:
    """One Excel for the page: its rows, its coverage file, and what an update would bring in."""
    from rag_assistant.review import ReviewFile

    path = pick(name)
    data, cov = read(path), coverage_path(path)
    ready = {c.id: "; ".join(d.text for d in doubts(c)) for c in read_cases(path, marked_only=False)[0]} \
        if data["cases"] and _has_automation(path) else {}
    waiting = unused_answers(data["items"])
    return {"name": path.name, "all": names(), "coverage": cov.name if cov.exists() else "",
            "open_in_excel": lock_file(path).exists(), "can_update": path.with_suffix(".json").exists(),
            "cases": [{**c, "not_ready": ready.get(c["id"], "")} for c in data["cases"]], "items": data["items"],
            "to_apply": {"answers": [i["id"] for i in waiting], "reviews": sorted(out_of_date(path, ReviewFile()))}}


def _has_automation(path: Path) -> bool:
    return AUTOMATION in _header(load_workbook(path, read_only=False).worksheets[0])


def doubts(case) -> list:
    from script_agent.cases import check_case
    from script_agent.config import MAX_STEPS
    return check_case(case, MAX_STEPS)


def unused_answers(items: list[dict]) -> list[dict]:
    """Resolved items whose answer no context note holds yet: the agents do not know it."""
    from rag_assistant.notes import NOTES_FILE, load_notes
    used: dict[str, set[str]] = {}
    for n in load_notes(NOTES_FILE):
        if m := IMPORTED.search(n.text.split(" A: ", 1)[-1]):
            used.setdefault(m["id"], set()).add(m["answer"].strip())
    return [i for i in items if i["status"] == "Resolved" and i["answer"] and i["requirements"] and i["type"] != "automation"
            and not FROM_REVIEW.search(i["answer"]) and i["answer"] not in used.get(i["id"], set())]


# ---- edits ------------------------------------------------------------------------------------------------------

def _open(path: Path):
    if lock_file(path).exists():
        raise Problem(f"{path.name} is open in Excel. Save and close it there first.", 409)
    backup = OUTPUT / "history" / f"{path.stem}-before-page-edits-{date.today()}.xlsx"
    if not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup)
    return load_workbook(path)


def _save(wb, path: Path) -> None:
    """Write next to the file, then swap: a crash never leaves half an Excel."""
    new = path.with_name(f".{path.name}.new")
    wb.save(new)
    os.replace(new, path)


def _put(cell, text: str) -> None:
    """Typed text stays text: "=1+1" must not become a formula in a colleague's Excel."""
    cell.value = text or None
    if cell.data_type == "f":
        cell.data_type = "s"


def edit_case(name: str, case_id: str, change: dict, who: dict) -> dict:
    """change: any of review, comment, automate, steps ([{action, expected}], same number of steps), execute (true/false),
    execution_review ("Accepted") or execution_result (another result: the review is then "Changed")."""
    path = pick(name)
    with store.FILES:
        wb = _open(path)
        ws = wb.worksheets[0]
        if "automate" in change:
            automation_list(ws)  # adds the column to a file from before Agent 4
        col = _header(ws)
        first = next((r for r in range(2, ws.max_row + 1) if ws.cell(r, col["test case no"]).value == case_id), None)
        if first is None:
            raise Problem(f"{case_id} is not in {path.name} any more. Reload the page.", 409)
        if "steps" in change:
            last = first
            while last < ws.max_row and not ws.cell(last + 1, col["test case no"]).value:
                last += 1
            steps = change["steps"]
            if len(steps) != last - first + 1 or not all(one_line(s.get("action")) and one_line(s.get("expected")) for s in steps):
                raise Problem("Every step needs an action and an expected result. Add or remove steps in Excel.")
            for r, s in zip(range(first, last + 1), steps):
                _put(ws.cell(r, col["test steps"]), one_line(s["action"], 2000))
                _put(ws.cell(r, col["expected result"]), one_line(s["expected"], 2000))
            change = {**change, "review": "Edited"}
        if "review" in change:
            value = one_line(change["review"])
            if value and value.lower() not in REVIEWS:
                raise Problem("The review must be Accepted, Edited, Rejected or Unnecessary.")
            ws.cell(first, col["review"]).value = value or None
        if "comment" in change:
            _put(ws.cell(first, col["reviewer comment"]), one_line(change["comment"]))
        if "automate" in change:
            ws.cell(first, col[AUTOMATION]).value = "Yes" if change["automate"] else None
        if "execute" in change:
            if norm(FUNCTIONAL_COLUMN) not in col:
                raise Problem(f"{path.name} has no {FUNCTIONAL_COLUMN} column. Generate the test cases with the current template.")
            r = first
            while r <= ws.max_row and (r == first or not ws.cell(r, col["test case no"]).value):
                if ws.cell(r, col["test steps"]).value or ws.cell(r, col["expected result"]).value:  # every step, or none (R-E01)
                    ws.cell(r, col[norm(FUNCTIONAL_COLUMN)]).value = "Yes" if change["execute"] is True else None
                r += 1
        if "execution_review" in change or "execution_result" in change:
            status = next((n for k, n in col.items() if k.startswith(RESULT_STATUS)), None)
            reviewed = col.get(norm(REVIEWED_COLUMN))
            if not status or not reviewed or not ws.cell(first, status).value:
                raise Problem(f"{case_id} has no execution result to review yet.")
            if "execution_result" in change:
                if change["execution_result"] not in RESULTS:
                    raise Problem(f"The result must be {', '.join(RESULTS)}.")
                ws.cell(first, status).value = change["execution_result"]
            elif change["execution_review"] != "Accepted":
                raise Problem("The review must be Accepted, or change the result.")
            ws.cell(first, reviewed).value = "Changed" if "execution_result" in change else "Accepted"
        _save(wb, path)
    store.audit(who, "edited test case", workbook=path.name, case=case_id, fields=sorted(change))
    return next(c for c in read(path)["cases"] if c["id"] == case_id)


def answer_item(name: str, item_id: str, answer: str, who: dict) -> dict:
    """Write the answer of an open item. An answer resolves it; an empty one opens it again."""
    path, answer = pick(name), one_line(answer, 600)
    with store.FILES:
        wb = _open(path)
        ws = wb["Open items"]
        col = _header(ws)
        row = next((r for r in range(2, ws.max_row + 1) if ws.cell(r, col["item id"]).value == item_id), None)
        if row is None:
            raise Problem(f"{item_id} is not in {path.name} any more. Reload the page.", 409)
        cell = ws.cell(row, col["answer"])
        _put(cell, answer)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row, col["status"]).value = "Resolved" if answer else "Open"
        _save(wb, path)
        register.record(item_id, "Resolved" if answer else "Open", answer)
    store.audit(who, "answered open item", workbook=path.name, item=item_id, answer=answer)
    return next(i for i in read(path)["items"] if i["id"] == item_id)


