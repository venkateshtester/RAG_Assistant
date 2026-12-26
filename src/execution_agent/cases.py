"""Which test cases of Agent 2's Excel may be executed. Reads only."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from script_agent.cases import AutoCase, _table, check_case, read_cases
from script_agent.config import MAX_STEPS
from testcase_agent.export import FUNCTIONAL_COLUMN, norm


@dataclass
class Marked:
    """A test case with at least one Yes in Functional_Execution."""

    case: AutoCase
    problem: str = ""  # why it cannot run
    assumed: set[int] = field(default_factory=set)  # steps Agent 2 assumed: not in the requirement


def read_marked(xlsx: Path) -> list[Marked]:
    if xlsx.resolve().parent.name == "history":  # R-E02
        raise ValueError(f"{xlsx} is a backup, so its test cases may be out of date. Mark and run the Excel in output/")
    rows = _table(load_workbook(xlsx).worksheets[0])
    column = norm(FUNCTIONAL_COLUMN)
    if not rows or column not in rows[0]:
        raise ValueError(f"{xlsx} has no {FUNCTIONAL_COLUMN} column. Add it to the Test cases sheet and write Yes "
                         "on every step of each test case to execute")
    marks: dict[str, list[bool]] = {}  # one per step, in the order of the rows
    assumed: dict[str, set[int]] = {}
    current = ""
    for r in rows:
        current = r["test case no"] or current
        yes = r[column].lower() == "yes"
        steps = marks.setdefault(current, [])
        if r["test steps"] or r["expected result"]:
            steps.append(yes)
            if r.get("step source", "").upper() == "ASSUMED":
                assumed.setdefault(current, set()).add(len(steps))
        elif yes:
            steps.append(True)  # a case without steps, marked all the same: check_case says what is missing
    out = []
    for case in read_cases(xlsx, marked_only=False)[0]:
        yes = marks.get(case.id, [])
        if not any(yes):
            continue
        problem = "; ".join(d.text for d in check_case(case, MAX_STEPS))
        if not all(yes):  # R-E01
            left = ", ".join(str(n) for n, y in enumerate(yes, start=1) if not y)
            problem = f"{FUNCTIONAL_COLUMN} is not Yes on step {left}. Mark every step, or none"
        out.append(Marked(case, problem, assumed.get(case.id, set())))
    return out
