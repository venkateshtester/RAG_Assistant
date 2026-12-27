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

BY_AGENT = re.compile(r"^Agent run (\S+?)(?: on (\S+))?\.(?=\s|$)")  # the run, and the environment since there is more than one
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


def plain(value: object) -> str:
    return " ".join(str(value or "").split())


def step_rows(ws, row: int, col: dict[str, int]) -> list[int]:
    """The rows of one test case that hold a step, as read_cases counts them: a blank or note row between two steps is none."""
    rows = []
    for r in range(row, ws.max_row + 1):
        if r > row and plain(ws.cell(r, col["test case no"]).value):
            break
        if any(plain(ws.cell(r, col[k]).value) for k in ("test steps", "expected result")):
            rows.append(r)
    return rows


def why_keep(status: str, results: list[str], reviewed: str, history: dict[tuple[str, str], dict], case: str) -> str:
    """R-E11: '' when the agent may write. `results`: the Result of every step. What the history cannot confirm
    as the agent's own counts as a person's."""
    person = "kept the result a person entered"
    first, *later = results or [""]
    wrote = {plain(step_result(s)) for (_, c), old in history.items() if c == case for s in old["steps"]}
    typed = any(plain(r) and plain(r) not in wrote for r in later)
    if not (status or first or reviewed):  # never run, or emptied by a person to let the agent write
        return person if typed else ""
    m = BY_AGENT.match(first)
    if reviewed.lower() == "changed" or not m:
        return person
    if (old := history.get((m[1], case))) is None:
        return f"kept the result in the Excel, because run {m[1]} is not in the run history and a person may have changed it"
    return person if typed or status and status != old["status"] or plain(first[m.end():]) not in wrote | {""} else ""


def write_results(xlsx: Path, records: list[dict], history_file: Path = HISTORY) -> tuple[int, list[str]]:
    """Returns how many results were written, and a note for each one that was not. Makes a backup first."""
    if xlsx.with_name(f"~${xlsx.name}").exists():
        raise ValueError(f"{xlsx.name} is open in Excel: save and close it first")
    now = {c.id: steps_hash(c) for c in read_cases(xlsx, marked_only=False)[0]}
    history = {(r["run"], r["case"]): r for r in read_lines(history_file)}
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
        rows = step_rows(ws, row, col)
        status, reviewed = (str(ws.cell(row, c).value or "").strip() for c in (status_col, col[norm(REVIEWED_COLUMN)]))
        if kept := why_keep(status, [str(ws.cell(r, col["result"]).value or "").strip() for r in rows], reviewed, history, case):
            differs = "" if status == rec["status"] else f". THE AGENT NOW SAYS {rec['status'].upper()}: please look again"
            notes.append(f"{case}: {kept} ({status or 'empty'}){differs}. "
                         "To let the agent write, empty its Status, its Execution_Review and the Result of every step")
            continue
        if (old := BY_AGENT.match(plain(ws.cell(rows[0], col["result"]).value))) and rec.get("env") and old[2] != rec["env"]:  # R-E16
            notes.append(f"{case}: {rec['env']} gives {rec['status']}. It replaces the {status} from {old[2] or 'a run without a named environment'}"
                         + (f", which was reviewed ({reviewed})" if reviewed else ""))
        date = ws.cell(row, col["execution date"], datetime.fromisoformat(rec["at"]).date())
        date.number_format = "yyyy-mm-dd"
        ws.cell(row, status_col, rec["status"])
        ws.cell(row, col[norm(REVIEWED_COLUMN)]).value = None  # a new result needs a new review
        for r in rows:  # a step this run did not reach keeps no older result
            ws.cell(r, col["result"]).value = None
        for n, (r, s) in enumerate(zip(rows, rec["steps"])):
            head = f"Agent run {rec['run']}{f' on {rec['env']}' if rec.get('env') else ''}. " if n == 0 else ""
            c = ws.cell(r, col["result"], head + step_result(s))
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
