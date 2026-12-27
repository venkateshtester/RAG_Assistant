"""The selection as an Excel: a person looks at it and says Yes or No before levels 3 and 4 run."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from retest_agent.bugs import Bug
from retest_agent.impact import Impact, Selected

RUN, RESULT, HAPPENED = "Run?", "Result", "What happened"
BUG_RESULT, BUG_WHY, SIDE_EFFECTS = "Retest result", "Why", "Possible side effects"
ENVIRONMENT = "Environment"  # its row on the sheet Source: the address the results come from
SOURCE = "Source"  # the sheet that says which test case Excel the selection belongs to
AUTOMATIC = 2  # levels up to this one need no Yes from a person
LEVELS = {1: "1 Direct", 2: "2 Linked", 3: "3 Same module"}
CASES = [("Test case", 14), ("Title", 45), ("Requirement", 13), ("Level", 16), ("Bugs", 18), ("Why it was chosen", 60),
         ("Can run now", 42), ("Check first", 50), (RUN, 9), (RESULT, 18), (HAPPENED, 70)]
BUGS = [("Bug", 14), ("Description", 60), (BUG_RESULT, 16), (BUG_WHY, 60), (SIDE_EFFECTS, 50), ("What changed", 40), ("Requirement", 14), ("Its own test case", 20),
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
          check_first: Callable[[str], str], text_of: Callable[[str], str], xlsx: Path = Path()) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Test cases"
    fill(ws, CASES, [[s.case.id, s.case.title, s.case.requirement, LEVELS[s.level] + (" (retest)" if s.own else ""), ", ".join(s.bugs),
                      "\n".join(s.why), can_run(s.case.id), check_first(s.case.id), "Yes" if s.level <= AUTOMATIC else None] for s in selected])
    if selected:
        choices = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True)
        ws.add_data_validation(choices)
        letter = get_column_letter([name for name, _ in CASES].index(RUN) + 1)
        choices.add(f"{letter}2:{letter}{len(selected) + 1}")
    rows = []
    for i in impacts:
        own = [c.case.id for c in i.choices if c.own]
        rows.append([i.bug.id, i.bug.text, None, None, None, i.bug.changed, ", ".join(i.requirements) or "NOT MATCHED", ", ".join(own) or "none",
                     *(sum(c.level == n for c in i.choices) for n in LEVELS), "\n".join(i.notes)])
    rows += [[b.id, b.text, None, None, None, b.changed, "", "", None, None, None, f'Skipped: the list gives the status "{b.status}"'] for b in not_fixed]
    fill(wb.create_sheet("Bugs"), BUGS, rows)
    fill(wb.create_sheet("Not covered"), MISSING, [[r, text_of(r), ", ".join(bugs), why] for r, (bugs, why) in uncovered(impacts).items()])
    fill(wb.create_sheet(SOURCE), [("What", 20), ("File", 80)], [["Test cases", str(xlsx)]])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# ---- reading it back and filling in the results ----------------------------------------------------------------

def is_selection(path: Path) -> bool:
    return path.suffix.lower() == ".xlsx" and path.exists() and SOURCE in load_workbook(path, read_only=True).sheetnames


class Selection:
    """The Excel a person has looked at. Only the result columns are ever written."""

    def __init__(self, path: Path):
        self.path, self.wb = path, load_workbook(path)
        try:
            self.cases, self.bugs = self._rows("Test cases"), self._rows("Bugs")
            source = self._rows(SOURCE)
            self.xlsx = Path(next(iter(source.values()))["File"].value)
            self.site = str(source[ENVIRONMENT]["File"].value) if ENVIRONMENT in source else ""
            missing = [n for n in (RUN, RESULT, HAPPENED) for r in self.cases.values() if n not in r]
        except (KeyError, StopIteration, TypeError) as e:
            raise ValueError(f"{path} is not a complete selection of `retest_agent select`") from e
        if missing:
            raise ValueError(f'{path}: the column "{missing[0]}" is missing')

    def _rows(self, sheet: str) -> dict[str, dict]:
        """First column -> {column name: cell}."""
        rows = list(self.wb[sheet].iter_rows())
        names = [c.value for c in rows[0]]
        return {str(r[0].value).strip(): dict(zip(names, r)) for r in rows[1:] if r[0].value}

    @staticmethod
    def text(row: dict, column: str) -> str:
        return str(row[column].value or "").strip()

    def yes(self, case: str) -> bool:
        return self.text(self.cases[case], RUN).lower() == "yes"

    def put(self, row: dict, values: dict[str, str]) -> None:
        for column, value in values.items():
            cell = row[column]
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)[:5000] or None
            if cell.data_type == "f":  # text from a page stays text
                cell.data_type = "s"
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    def tested_on(self, site: str) -> None:
        row = self._rows(SOURCE).get(ENVIRONMENT)
        if row:
            row["File"].value = site
        else:
            self.wb[SOURCE].append([ENVIRONMENT, site])
        self.site = site

    def save(self) -> None:
        new = self.path.with_name(f".{self.path.name}.new")  # then swap: a crash never leaves half an Excel
        self.wb.save(new)
        os.replace(new, self.path)
