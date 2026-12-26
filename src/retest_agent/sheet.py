"""The selection as an Excel: a person looks at it and says Yes or No before levels 3 and 4 run."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from retest_agent.bugs import Bug
from retest_agent.impact import Impact, Selected

RUN = "Run?"
AUTOMATIC = 2  # levels up to this one need no Yes from a person
LEVELS = {1: "1 Direct", 2: "2 Linked", 3: "3 Same module"}
CASES = [("Test case", 14), ("Title", 45), ("Requirement", 13), ("Level", 16), ("Bugs", 18), ("Why it was chosen", 60),
         ("Can run now", 42), ("Check first", 50), (RUN, 9)]
BUGS = [("Bug", 14), ("Description", 60), ("What changed", 40), ("Requirement", 14), ("Its own test case", 20),
        ("Level 1", 9), ("Level 2", 9), ("Level 3", 9), ("Notes", 70)]
MISSING = [("Requirement", 14), ("Text", 60), ("Bugs", 18), ("Why it matters", 60)]


def fill(ws, columns: list[tuple[str, int]], rows: list[list]) -> None:
    ws.append([name for name, _ in columns])
    for n, (_, width) in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(n)].width = width
        ws.cell(1, n).font, ws.cell(1, n).fill = Font(bold=True), PatternFill("solid", fgColor="D9E7EE")
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(r, c, ILLEGAL_CHARACTERS_RE.sub("", value)[:5000] if isinstance(value, str) else value)
            if cell.data_type == "f":  # the client's text "=1+1" stays text
                cell.data_type = "s"
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions


def uncovered(impacts: list[Impact]) -> dict[str, tuple[list[str], str]]:
    out: dict[str, tuple[list[str], str]] = {}
    for i in impacts:
        for r, why in i.uncovered.items():
            out.setdefault(r, ([], why))[0].append(i.bug.id)
    return out


def write(path: Path, impacts: list[Impact], not_fixed: list[Bug], selected: list[Selected], can_run: Callable[[str], str],
          check_first: Callable[[str], str], text_of: Callable[[str], str]) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Test cases"
    fill(ws, CASES, [[s.case.id, s.case.title, s.case.requirement, LEVELS[s.level] + (" (retest)" if s.own else ""), ", ".join(s.bugs),
                      "\n".join(s.why), can_run(s.case.id), check_first(s.case.id), "Yes" if s.level <= AUTOMATIC else None] for s in selected])
    if selected:
        choices = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True)
        ws.add_data_validation(choices)
        letter = get_column_letter(len(CASES))
        choices.add(f"{letter}2:{letter}{len(selected) + 1}")
    rows = []
    for i in impacts:
        own = [c.case.id for c in i.choices if c.own]
        rows.append([i.bug.id, i.bug.text, i.bug.changed, ", ".join(i.requirements) or "NOT MATCHED", ", ".join(own) or "none",
                     *(sum(c.level == n for c in i.choices) for n in LEVELS), "\n".join(i.notes)])
    rows += [[b.id, b.text, b.changed, "", "", None, None, None, f'Skipped: the list gives the status "{b.status}"'] for b in not_fixed]
    fill(wb.create_sheet("Bugs"), BUGS, rows)
    fill(wb.create_sheet("Not covered"), MISSING, [[r, text_of(r), ", ".join(bugs), why] for r, (bugs, why) in uncovered(impacts).items()])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
