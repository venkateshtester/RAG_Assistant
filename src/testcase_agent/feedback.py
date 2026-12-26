"""The feedback loop: read a reviewed Excel file back in.

1. Review column (Accepted / Edited / Rejected / Unnecessary) and Reviewer comment ->
   data/testcase_feedback.jsonl, one line per test case and version (a later import of the
   same test case and version replaces the earlier line).
2. Open items with an Answer -> context notes (rag_assistant.notes). An answer to an open
   question (oq02) becomes a note of type "answer", which removes the question (R-A15);
   any other answer becomes a "clarification". Re-running the analysis then re-analyses
   those requirements as the next version (R-A18), to be reviewed again.
3. report(): acceptance rate by condition type and by step source, and the rejected and
   unnecessary cases, so the next prompt or rule change targets the real weak spot.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from rag_assistant.analysis import OpenItem, item_id
from rag_assistant.notes import NOTES_FILE, add_note, load_notes
from testcase_agent import register
from testcase_agent.export import TEST_DATA
from testcase_agent.generate import DECISIONS_FILE, TestCase, condition_key

FEEDBACK_FILE = Path("data/testcase_feedback.jsonl")
REVIEWS = {"accepted", "edited", "rejected", "unnecessary"}


def _norm(header) -> str:
    return " ".join(str(header or "").split()).lower()


def _rows(ws) -> list[dict]:
    """Rows as dicts keyed by normalized header: 'Test Case No' -> 'test case no'."""
    header = [_norm(c.value) for c in ws[1]]
    return [dict(zip(header, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]


def read_reviews(xlsx: Path) -> list[dict]:
    """One record per test case that has a Review value. Reads the first sheet (the template's)."""
    rows = _rows(load_workbook(xlsx).worksheets[0])
    out, current = [], None
    for r in rows:
        if r.get("test case description"):  # first row of a test case
            current = {"test_case_id": r["test case no"], "requirement_id": r["requirement id"], "type": r["type"],
                       "version": r["version"], "status": r["status"],
                       "review": str(r.get("review") or "").strip(),
                       "comment": str(r.get("reviewer comment") or "").strip(), "sources": []}
            out.append(current)
        if current is not None and r.get("step source"):
            current["sources"].append(r["step source"])
    bad = [c["test_case_id"] for c in out if c["review"] and c["review"].lower() not in REVIEWS]
    if bad:
        raise ValueError(f"Review must be one of Accepted, Edited, Rejected, Unnecessary: {bad}")
    return [c for c in out if c["review"]]


def store_reviews(reviews: list[dict], path: Path = FEEDBACK_FILE) -> int:
    existing = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    keys = {(r["test_case_id"], r["version"]) for r in reviews}
    kept = [e for e in existing if (e["test_case_id"], e["version"]) not in keys]
    stamped = [dict(r, date=date.today().isoformat()) for r in reviews]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in kept + stamped))
    return len(stamped)


IMPORTED = re.compile(r"(?:A: )?(?P<answer>.*) \[from (?P<id>\S+)\]$", re.DOTALL)


def open_question_ids(xlsx: Path, known_questions: set[str] | None) -> dict[str, str]:
    """Which Open item rows are open questions, from the JSON written next to the Excel (its items
    keep their key), else from the IDs open questions always get (analysis.item_id)."""
    js = xlsx.with_suffix(".json")
    if js.exists():
        items = json.loads(js.read_text()).get("open_items", [])
        found = {i["id"]: i["key"] for i in items if i.get("type") == "open question" and re.fullmatch(r"oq\d+", i.get("key", ""))}
        if found:
            return found
    return {item_id(OpenItem(requirement_id="", type="open question", raised_for="PO", key=oq, text="")): oq
            for oq in known_questions or ()}


def import_answers(xlsx: Path, author: str, role: str, notes_path: Path = NOTES_FILE,
                   known_ids: set[str] | None = None, known_questions: set[str] | None = None,
                   register_path: Path | None = None, resolved_only: bool = False) -> list[str]:
    """Answered Open items -> context notes (G1, G2).

    Item IDs are stable, so an ID always means the same question. An answer already imported
    for that ID is skipped; a DIFFERENT answer for it is imported as a correction, never dropped.
    The note keeps the question with the answer, so the agent knows what "10" answers.
    A Status of Resolved without an answer closes the item in the register only.
    resolved_only (testcase_agent update): an answer counts only when its Status is Resolved, so a
    draft answer left on an Open row is not used yet.
    """
    question_of = open_question_ids(xlsx, known_questions)  # item ID -> open question (never shown)
    imported: dict[str, set[str]] = {}
    for n in load_notes(notes_path):
        if m := IMPORTED.search(n.text.split(" A: ", 1)[-1] if " A: " in n.text else n.text):
            imported.setdefault(m["id"], set()).add(m["answer"].strip())
    report = []
    for r in _rows(load_workbook(xlsx)["Open items"]):
        answer = str(r.get("answer") or "").strip()
        item_id = r.get("item id")
        status = str(r.get("status") or "").strip()
        if item_id and register_path is not None:
            register.record(item_id, status, answer, register_path)
        if not answer or not item_id or answer in imported.get(item_id, set()):
            continue
        if resolved_only and status.lower() != "resolved":
            report.append(f"{item_id}: has an answer but Status is {status or 'empty'}; not used until Resolved")
            continue
        correction = item_id in imported
        question = str(r.get("question / gap") or "")
        oq = question_of.get(item_id, "")
        if not oq:  # an Excel written before questions were shown in plain words
            m = re.match(r"(oq\d+):", question) or re.search(r"blocked until (oq\d+)", question)
            oq = m[1] if m else ""
        text = f"Q: {question[:300]} A: {answer[:600]} [from {item_id}]"
        # one row per open question names every requirement it affects (R-T19)
        req_ids = [x.strip() for x in str(r.get("requirement id") or "").split(",") if x.strip()]
        if not req_ids:  # a question that affects no requirement: kept in the register only
            report.append(f"{item_id}: answer kept in the register (no requirement is linked to it)")
            imported.setdefault(item_id, set()).add(answer)
            continue
        note = add_note(req_ids, author, role, "answer" if oq else "clarification",
                        text, answers=oq, path=notes_path, known_ids=known_ids, known_questions=known_questions)
        imported.setdefault(item_id, set()).add(answer)
        report.append(f"{item_id} -> {note.id} ({note.type}"
                      f"{', correction' if correction else ''}) for {' '.join(req_ids)}")
    return report


def changed_data(xlsx: Path, data) -> tuple[list[str], int]:
    """(what is out of date, how many cells were checked): the Test Data column against the database (R-Q08)."""
    out, checked = [], 0
    for r in _rows(load_workbook(xlsx).worksheets[0]):
        cell = next((str(v or "") for k, v in r.items() if k.startswith(TEST_DATA)), "")
        if not cell:
            continue
        gone = data.changed(cell)
        checked += gone is not None
        out += [f"{r['test case no']}: {x}" for x in gone or []]
    return out, checked


def store_decisions(xlsx: Path, path: Path = DECISIONS_FILE) -> int:
    """G4: the Review column becomes a decision per approved condition, used by the next run.

    Accepted -> the test case is reused as it is. Edited -> the reviewer's edited title,
    preconditions and steps are read from the Excel and reused. Rejected -> regenerated with the
    reviewer comment in the prompt. Unnecessary -> not written again.
    Needs the JSON written next to the Excel by generate (same name, .json).
    """
    js = xlsx.with_suffix(".json")
    if not js.exists():
        raise FileNotFoundError(f"{js} not found: generate writes it next to the Excel file")
    cases = {tc["id"]: tc for tc in json.loads(js.read_text())["test_cases"]}
    edited = read_edited(xlsx)
    lines = []
    for rv in read_reviews(xlsx):
        tc = cases.get(rv["test_case_id"])
        if tc is None:
            continue
        decision = rv["review"].lower()
        if decision == "edited" and rv["test_case_id"] in edited:
            tc = {**tc, **edited[rv["test_case_id"]]}
        lines.append({"key": condition_key(tc["requirement_id"], tc["covers"], tc["condition_text"]),
                      "decision": decision, "comment": rv["comment"], "date": date.today().isoformat(),
                      "test_case_id": rv["test_case_id"],
                      "test_case": TestCase(**tc).model_dump() if decision in ("accepted", "edited") else None})
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:  # append: the latest decision per key wins (load_decisions)
        f.write("".join(json.dumps(x) + "\n" for x in lines))
    return len(lines)


def read_edited(xlsx: Path) -> dict[str, dict]:
    """Test case id -> the title, preconditions and steps as they now stand in the Excel."""
    out: dict[str, dict] = {}
    current = None
    for r in _rows(load_workbook(xlsx).worksheets[0]):
        if r.get("test case description"):
            pre = str(r.get("prerequisite activity/condition for this test") or "")
            current = out[r["test case no"]] = {
                "title": str(r["test case description"]),
                "preconditions": [re.sub(r"^\d+\.\s*", "", p).strip() for p in pre.splitlines() if p.strip()],
                "steps": [],
                **{"test_data": str(v or "") for k, v in r.items() if k.startswith(TEST_DATA)}}
        if current is not None and (r.get("test steps") or r.get("expected result")):
            current["steps"].append({"no": len(current["steps"]) + 1, "source": r.get("step source") or "REVIEW",
                                     "action": str(r.get("test steps") or ""),
                                     "expected": str(r.get("expected result") or "")})
    return out


def report(path: Path = FEEDBACK_FILE) -> str:
    if not path.exists():
        return "No reviews imported yet."
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    lines = [f"Reviewed test cases: {len(rows)}"]

    def rate(group: list[dict]) -> str:
        ok = sum(r["review"].lower() in ("accepted", "edited") for r in group)
        return f"{ok}/{len(group)} accepted or edited"

    by_type = defaultdict(list)
    for r in rows:
        by_type[r["type"]].append(r)
    lines += [f"  {t:9} {rate(g)}" for t, g in sorted(by_type.items())]
    assumed = [r for r in rows if "ASSUMED" in r["sources"]]
    lines.append(f"  with assumed steps: {rate(assumed) if assumed else 'none'}")
    lines += [f"  {r['review'].upper()}: {r['test_case_id']} {r['comment']}" for r in rows
              if r["review"].lower() in ("rejected", "unnecessary")]
    return "\n".join(lines)
