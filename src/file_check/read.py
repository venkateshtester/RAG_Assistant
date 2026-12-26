"""Turns a downloaded .xlsx, .xlsm or .csv file into plain rows (rules/files.md, R-F01..R-F04)."""

from __future__ import annotations

import csv
import io
import re
import warnings
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

FORMATS = (".xlsx", ".xlsm", ".csv")
MAX_BYTES = 20_000_000  # unpacked: an Excel file is a zip, and a small one can unpack to gigabytes
MAX_ROWS = 50_000
MAX_CELLS = 5_000_000  # one stray cell in the last row and column makes a sheet of 17 billion


class FileProblem(Exception):
    """The file cannot be compared. This says nothing about the application, so it is never a Fail."""


class NoResult:
    """A formula whose result was never saved: only Excel itself could work it out."""

    def __str__(self) -> str:
        return "(formula without a saved result)"


@dataclass
class FileData:
    name: str
    sheet: str  # "" for a CSV file
    rows: list[list]  # str, int, float, bool, date, datetime, time, None or NoResult; empty rows are left out
    notes: list[str] = field(default_factory=list)  # what a reviewer should know


def read_file(path: Path, sheet: str = "") -> FileData:
    kind = path.suffix.lower()
    if kind not in FORMATS:  # R-F01
        raise FileProblem(f"{path.name}: only {', '.join(FORMATS)} files can be compared")
    if path.stat().st_size > MAX_BYTES:
        raise FileProblem(f"{path.name} is larger than {MAX_BYTES // 1_000_000} MB")
    raw = path.read_bytes()
    if not raw.strip():
        raise FileProblem(f"{path.name} is empty")
    if re.match(rb"(\xef\xbb\xbf)?\s*<(!doctype|html)", raw[:200], re.I):
        raise FileProblem(f"{path.name} holds a web page, not a table (often a sign-in or error page)")
    data = _csv(path.name, raw) if kind == ".csv" else _excel(path, sheet)
    data.rows = [r for r in data.rows if any(v not in (None, "") for v in r)]
    if not data.rows:
        raise FileProblem(f"{path.name} has no filled rows")
    if len(data.rows) > MAX_ROWS:
        raise FileProblem(f"{path.name} has more than {MAX_ROWS} rows")
    return data


def sheets_of(path: Path) -> list[str]:
    """The names only; [] for a CSV file or an unreadable one (read_file says why)."""
    if path.suffix.lower() not in (".xlsx", ".xlsm") or path.stat().st_size > MAX_BYTES:
        return []
    try:
        wb = load_workbook(path, read_only=True)
        names = wb.sheetnames
        wb.close()
        return names
    except Exception:  # openpyxl raises many kinds for a damaged file
        return []


def _csv(name: str, raw: bytes) -> FileData:
    notes = []
    try:
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
        notes.append("The file is not UTF-8. It was read as Windows text, so check special letters")
    if "\0" in text:
        raise FileProblem(f"{name} is not a text file")
    best, error = None, ""
    for mark in ",;\t":
        try:
            rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=mark, strict=True))
        except csv.Error as e:
            error = str(e)
            continue
        widths = [len(r) for r in rows if r]
        usual = max(set(widths), key=widths.count)
        score = (usual > 1, widths.count(usual), usual)  # the right mark gives most rows the same width
        if best is None or score > best[0]:
            best = score, rows
    if best is None:
        raise FileProblem(f"{name} cannot be read as CSV: {error}")
    return FileData(name, "", best[1], notes)


def _excel(path: Path, sheet: str) -> FileData:
    try:
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_BYTES:
                raise FileProblem(f"{path.name} unpacks to more than {MAX_BYTES // 1_000_000} MB")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # openpyxl warns about drop-downs and styles it does not need
            saved = load_workbook(path, data_only=True)  # what Excel last calculated; macros are never run (R-F02)
            typed = load_workbook(path)  # the formulas, to notice one without a result
    except FileProblem:
        raise
    except Exception as e:  # openpyxl raises many kinds for a damaged file
        raise FileProblem(f"{path.name} is not a readable Excel file: damaged or protected with a password") from e

    ws, notes = _sheet(path, saved, sheet)
    if ws.max_row * ws.max_column > MAX_CELLS:
        raise FileProblem(f"{path.name}: sheet {ws.title} is too large")
    if ws.sheet_state != "visible":
        notes.append(f"Sheet {ws.title} is hidden")
    if hidden := [str(n) for n, d in ws.row_dimensions.items() if d.hidden]:
        notes.append(f"{len(hidden)} hidden row(s) were read too: {', '.join(hidden[:10])}")
    if hidden := [k for k, d in ws.column_dimensions.items() if d.hidden]:
        notes.append(f"Hidden column(s) were read too, from: {', '.join(hidden)}")
    rows = [[_value(cell, formula) for cell, formula in zip(row, formulas)]
            for row, formulas in zip(ws.iter_rows(), typed[ws.title].iter_rows())]
    return FileData(path.name, ws.title, rows, notes)


def _sheet(path: Path, wb, name: str):
    names = ", ".join(ws.title for ws in wb.worksheets)
    if name:
        for ws in wb.worksheets:
            if ws.title.strip().casefold() == name.strip().casefold():
                return ws, []
        raise FileProblem(f"{path.name} has no sheet {name}. It has: {names}")
    shown = [ws for ws in wb.worksheets if ws.sheet_state == "visible"]
    if len(shown) != 1:  # R-F04
        raise FileProblem(f"{path.name} has several sheets, so the test step must name one: {names}")
    others = [ws.title for ws in wb.worksheets if ws is not shown[0]]
    return shown[0], [f"Hidden sheet(s) not compared: {', '.join(others)}"] if others else []


def _value(cell, formula):
    """The value as Excel shows it, where the difference matters: 7 in the format 000 is 007."""
    v = cell.value
    if v is None:
        return NoResult() if formula.data_type == "f" else None
    form = cell.number_format or ""
    if isinstance(v, int) and not isinstance(v, bool) and v >= 0 and re.fullmatch(r"0{2,}", form):
        return str(v).zfill(len(form))
    if isinstance(v, datetime) and "h" not in form.lower():
        return v.date()
    return v
