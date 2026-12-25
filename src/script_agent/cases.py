"""Read the marked test cases from Agent 2's Excel, check them, and write Open items back."""

from __future__ import annotations

import hashlib
import re
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from testcase_agent.export import AUTOMATION_COLUMN, format_open_items, norm

ITEM_TYPE = "automation"
# Expected results that name nothing to look for (R-S02).
VAGUE = re.compile(r"\b(as expected|works?( correctly| properly| fine)?|(correctly|properly|successfully)\.?$)", re.I)


@dataclass(frozen=True)
class CaseStep:
    no: int
    action: str
    expected: str


@dataclass
class AutoCase:
    id: str
    title: str
    requirement_id: str
    area: str
    type: str
    condition: str
    status: str
    basis: str
    preconditions: str
    test_data: str
    steps: list[CaseStep] = field(default_factory=list)
    answers: list[str] = field(default_factory=list)  # the Tester's answers to this agent's items

    @property
    def text(self) -> str:
        return " ".join([self.title, self.condition, self.preconditions, self.test_data, *self.answers,
                         *(f"{s.action} {s.expected}" for s in self.steps)])

    def needs_sign_in(self, signed_out_areas: list[str]) -> bool:
        """What the precondition says; when it says nothing, every area but sign-in starts signed in (R-S20)."""
        if re.search(r"\b(not|never) (signed|logged)[ -]in\b|\b(signed|logged)[ -]out\b", self.preconditions, re.I):
            return False
        return bool(re.search(r"\b(signed|logged)[ -]in\b", self.preconditions, re.I)) or self.area not in signed_out_areas


@dataclass(frozen=True)
class Doubt:
    """Something a person must settle: one row in the Open items sheet."""

    case_id: str
    requirement_id: str
    key: str  # what it is about ("step 3 check"): keeps the ID stable when the wording changes
    text: str

    @property
    def id(self) -> str:
        return f"{self.case_id}-AI-{hashlib.sha256(self.key.encode()).hexdigest()[:5]}"


def _table(ws) -> list[dict]:
    rows = ws.iter_rows(values_only=True)
    keys = [norm(k) for k in next(rows)]
    return [{k: str(v).strip() if v is not None else "" for k, v in zip(keys, r)} for r in rows]


def read_cases(xlsx: Path, marked_only: bool = True) -> tuple[list[AutoCase], list[str]]:
    """The cases marked for automation (R-S01), and warnings about marks that do not count."""
    wb = load_workbook(xlsx, read_only=False)
    rows = _table(wb.worksheets[0])
    if not rows or norm(AUTOMATION_COLUMN) not in rows[0]:
        raise ValueError(f"{xlsx} has no {AUTOMATION_COLUMN} column. Add it to the Test cases sheet and "
                         "write Yes on the first row of each test case to automate.")
    answers: dict[str, list[str]] = {}
    for r in _table(wb["Open items"]) if "Open items" in wb.sheetnames else []:
        if r.get("type") == ITEM_TYPE and r.get("answer"):
            answers.setdefault(r["test case id"], []).append(f"{r['question / gap']} ANSWER: {r['answer']}")

    cases, warnings, current, chosen = [], [], None, False
    for r in rows:
        yes = r[norm(AUTOMATION_COLUMN)].lower() == "yes"
        if r["test case no"]:
            chosen = yes
            current = AutoCase(
                id=r["test case no"], title=r["test case description"], requirement_id=r["requirement id"],
                area=r["module"], type=r["type"], condition=r["test condition description"],
                status=r["status"], basis=r["basis"],
                preconditions=next((v for k, v in r.items() if k.startswith("prerequisite")), ""),
                test_data=next((v for k, v in r.items() if k.startswith("test data")), ""),
                answers=answers.get(r["test case no"], []))
            if chosen or not marked_only:
                cases.append(current)
        elif yes and current and not chosen:
            warnings.append(f"{current.id}: Yes is on step {r['test condition no.']}, not on the first row; not automated")
        if current and (r["test steps"] or r["expected result"]):
            current.steps.append(CaseStep(len(current.steps) + 1, r["test steps"], r["expected result"]))
    return cases, warnings


def check_case(case: AutoCase, max_steps: int) -> list[Doubt]:
    """What must be cleared up before the browser is opened (R-S02)."""
    def doubt(key: str, text: str) -> Doubt:
        return Doubt(case.id, case.requirement_id, key, text)

    if not case.steps:
        return [doubt("steps", "This test case has no steps (it is blocked or waits for a clarification). "
                               "What are the steps and expected results?")]
    if len(case.steps) > max_steps:
        return [doubt("steps", f"This test case has {len(case.steps)} steps; the limit is {max_steps}. How should it be split?")]
    out = []
    for s in case.steps:
        if not s.action or not s.expected:
            missing = "action" if not s.action else "expected result"
            out.append(doubt(f"step {s.no} complete", f"Step {s.no} has no {missing}. What should it say?"))
        elif VAGUE.search(s.expected):
            out.append(doubt(f"step {s.no} vague", f'Step {s.no} expects "{s.expected}". What exactly should be '
                                                   "on the page (a message, a page, a value)?"))
    # an answered item releases its step: the answer goes to the model with the test case
    return [] if case.answers and all(d.key.endswith("vague") for d in out) else out


def write_doubts(xlsx: Path, case_ids: set[str], doubts: list[Doubt], today: str = "") -> Path:
    """Put this run's doubts in the Open items sheet; returns the backup made first.

    An unanswered item of these cases that this run no longer raises is removed. Answered or
    Resolved items stay as they are, and an answered item that comes up again is set back to Open.
    """
    if xlsx.with_name(f"~${xlsx.name}").exists():
        raise ValueError(f"{xlsx.name} is open in Excel: close it and run again")
    backup = xlsx.parent / "history" / f"{xlsx.stem}-before-scripts-{datetime.now():%Y-%m-%d-%H%M%S}.xlsx"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(xlsx, backup)
    wb = load_workbook(xlsx)
    oi = wb["Open items"]
    col = {norm(c.value): n for n, c in enumerate(oi[1], start=1)}
    fresh = {d.id: d for d in doubts}
    for r in range(oi.max_row, 1, -1):
        value = {k: oi.cell(r, n).value for k, n in col.items()}
        if value["type"] != ITEM_TYPE or value["test case id"] not in case_ids:
            continue
        if d := fresh.pop(value["item id"], None):
            oi.cell(r, col["question / gap"], d.text)
            oi.cell(r, col["status"], "Open")
        elif not value["answer"] and value["status"] != "Resolved":
            oi.delete_rows(r)
    for d in fresh.values():
        row = {"item id": d.id, "requirement id": d.requirement_id, "test case id": d.case_id, "type": ITEM_TYPE,
               "question / gap": d.text, "raised for": "Tester", "status": "Open",
               "first seen": today or date.today().isoformat()}
        oi.append([row.get(k) for k in col])
    format_open_items(oi)
    wb.save(xlsx)
    return backup
