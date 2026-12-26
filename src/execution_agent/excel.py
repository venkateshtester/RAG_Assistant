"""Writes the results of a run into Agent 2's Excel: Execution Date, Result and Status, nothing else (R-E09).

Execution Date and Status are on the first row of a test case, Result is on the row of each step. The first
Result names the run, so a later run can tell the agent's own result from one a person entered (R-E11)."""

from __future__ import annotations

import os
import re
import shutil
from copy import copy
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter, range_boundaries
from openpyxl.worksheet.cell_range import MultiCellRange

from execution_agent.results import HISTORY, steps_hash
from execution_agent.verdict import NOT_RUN
from script_agent.cases import read_cases
from script_agent.learn import read_lines
from testcase_agent.export import FUNCTIONAL_COLUMN, RESULT_STATUS, REVIEWED_COLUMN, automation_list, norm

BY_AGENT = re.compile(r"^Agent run (\S+)\.")
RESULT_WIDTH = 45  # the template's Result column is made for one word


def insert_column(ws, at: int, title: str) -> None:
    """A new column at position `at`, in the style of the one before it. openpyxl moves the cells only, so the
    widths, the lists and the filter are moved here."""
    widths = {}
    for d in ws.column_dimensions.values():
        for n in range(d.min, min(d.max, ws.max_column) + 1):
            widths[n] = d.width
    ws.insert_cols(at)
    ws.column_dimensions.clear()
    for n, width in widths.items():
        ws.column_dimensions[get_column_letter(n + (n >= at))].width = width
    ws.column_dimensions[get_column_letter(at)].width = 16

    def moved(area: str) -> str:
        c1, r1, c2, r2 = range_boundaries(area)
        return f"{get_column_letter(c1 + (c1 >= at))}{r1}:{get_column_letter(c2 + (c2 >= at))}{r2}"
    for dv in ws.data_validations.dataValidation:
        dv.sqref = MultiCellRange([moved(r.coord) for r in dv.sqref.ranges])
    if ws.auto_filter.ref:
        ws.auto_filter.ref = moved(ws.auto_filter.ref)
    cell, style = ws.cell(1, at, title), ws.cell(1, at - 1)
    cell.font, cell.alignment, cell.border, cell.fill = copy(style.font), copy(style.alignment), copy(style.border), copy(style.fill)


def text(value: str) -> str:
    """Page text for a cell: no control characters, no endless text."""
    return ILLEGAL_CHARACTERS_RE.sub("", value)[:1000]


def step_result(s: dict) -> str:
    return text(f"{s['status']}: {s['reason'] or s['saw']}")


def entered_by_a_person(status: str, result: str, reviewed: str, history: dict[tuple[str, str], str], case: str) -> bool:
    """R-E11: marked Changed, typed by hand, or no longer what the agent wrote."""
    if not (status or result or reviewed):
        return False
    m = BY_AGENT.match(result)
    return reviewed.lower() == "changed" or not m or bool(status) and status != history.get((m[1], case), status)


def write_results(xlsx: Path, records: list[dict], history_file: Path = HISTORY) -> tuple[int, list[str]]:
    """Returns how many results were written, and a note for each one that was not. Makes a backup first."""
    if xlsx.with_name(f"~${xlsx.name}").exists():
        raise ValueError(f"{xlsx.name} is open in Excel: save and close it first")
    now = {c.id: steps_hash(c) for c in read_cases(xlsx, marked_only=False)[0]}
    history = {(r["run"], r["case"]): r["status"] for r in read_lines(history_file)}
    wb = load_workbook(xlsx)
    ws = wb.worksheets[0]
    keys = [norm(c.value) for c in ws[1]]
    if norm(REVIEWED_COLUMN) not in keys:  # a file from before this column
        after = norm(FUNCTIONAL_COLUMN)
        insert_column(ws, (keys.index(after) if after in keys else len(keys) - 1) + 2, REVIEWED_COLUMN)
        keys = [norm(c.value) for c in ws[1]]
    col = {k: n for n, k in enumerate(keys, start=1)}
    status_col = next((n for k, n in col.items() if k.startswith(RESULT_STATUS)), None)
    if lost := [name for name, found in (("Execution Date", col.get("execution date")), ("Result", col.get("result")),
                                         ("Status (Pass/Fail/...)", status_col)) if not found]:
        raise ValueError(f"{xlsx.name} has no column {', '.join(lost)}")
    first = {ws.cell(r, col["test case no"]).value: r for r in range(2, ws.max_row + 1) if ws.cell(r, col["test case no"]).value}

    written, notes = 0, []
    for rec in records:
        case, row = rec["case"], first.get(rec["case"])
        if rec["status"] == NOT_RUN:  # R-E06
            notes.append(f"{case}: not run, so nothing was written")
            continue
        if row is None or now.get(case) != rec["steps_hash"]:
            # R-E12
            notes.append(f"{case}: the test case changed after this run, so its result was not written. Run it again")
            continue
        value = [str(ws.cell(row, c).value or "").strip() for c in (status_col, col["result"], col[norm(REVIEWED_COLUMN)])]
        if entered_by_a_person(*value, history, case):
            differs = "" if value[0] == rec["status"] else f". THE AGENT NOW SAYS {rec['status'].upper()}: please look again"
            notes.append(f"{case}: kept the result a person entered ({value[0] or 'empty'}){differs}. "
                         "To let the agent write, empty its Status, Result and Execution_Review")
            continue
        date = ws.cell(row, col["execution date"], datetime.fromisoformat(rec["at"]).date())
        date.number_format = "yyyy-mm-dd"
        ws.cell(row, status_col, rec["status"])
        ws.cell(row, col[norm(REVIEWED_COLUMN)]).value = None  # a new result needs a new review
        for n, s in enumerate(rec["steps"]):
            head = f"Agent run {rec['run']}. " if n == 0 else ""
            c = ws.cell(row + n, col["result"], head + step_result(s))
            c.alignment = Alignment(wrap_text=True, vertical="top")
        for c in (date, ws.cell(row, status_col)):
            c.alignment = Alignment(wrap_text=True, vertical="top")
        written += 1
    if not written:
        return 0, notes
    letter = get_column_letter(col["result"])
    ws.column_dimensions[letter].width = max(ws.column_dimensions[letter].width, RESULT_WIDTH)
    automation_list(ws)
    backup = xlsx.parent / "history" / f"{xlsx.stem}-before-execution-{datetime.now():%Y-%m-%d-%H%M%S}.xlsx"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(xlsx, backup)
    new = xlsx.with_name(f".{xlsx.name}.new")  # then swap: a crash never leaves half an Excel
    wb.save(new)
    os.replace(new, xlsx)
    return written, notes
