"""Compares a downloaded file with the table on the page and decides the result (R-F08..R-F13)."""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from file_check.read import FileData, FileProblem, read_file
from file_check.values import DIFFERENT, SAME, compare_values, number, tidy

PASS, FAIL, PENDING = "Pass", "Fail", "Pending"
HEADER_WITHIN = 20  # rows searched for the headings: exports often start with a title


@dataclass
class PageTable:
    """What the application shows."""

    columns: list[str]
    rows: list[list[str]]
    total: int | None = None  # "125 orders", when the page says so
    partial: bool = False  # there are more pages


@dataclass(frozen=True)
class Difference:
    row: str
    column: str
    page: str
    file: str
    why: str = ""

    def __str__(self) -> str:
        why = f" ({self.why})" if self.why else ""
        return f"{self.row}, {self.column}: page shows '{self.page}', file has '{self.file}'{why}"


@dataclass
class Outcome:
    result: str = ""
    differences: list[Difference] = field(default_factory=list)
    unclear: list[str] = field(default_factory=list)  # why it is Pending
    notes: list[str] = field(default_factory=list)
    compared: int = 0  # rows


def compare_file(page: PageTable, path: Path, columns: list[str], key: str = "", sheet: str = "", **options) -> Outcome:
    """Read and compare in one go: a file that cannot be read is Pending, never Fail (R-F03)."""
    try:
        return compare(page, read_file(path, sheet), columns, key, **options)
    except FileProblem as e:
        return settle(Outcome(unclear=[str(e)]))


def compare(page: PageTable, data: FileData, columns: list[str], key: str = "", *, in_order: bool = False,
            guessed: dict[str, str] | None = None, date_order: str = "") -> Outcome:
    """`columns`: the ones the step names. `guessed`: page column -> file column, suggested by the model."""
    out = Outcome(notes=list(data.notes))
    wanted = list(dict.fromkeys([key, *columns] if key else columns))
    if not wanted:  # R-F04
        out.unclear.append("the step names no column to compare")
        return settle(out)
    if not page.rows:
        out.unclear.append("the page shows no rows")
        return settle(out)

    at, by_model, body = find_columns(page, data, wanted, guessed or {}, out)
    if len(at) < len(wanted):
        return settle(out)
    count(page, body, out)
    pairs = by_key(page, body, key, at[key], in_order, out) if key else by_position(page, body, out)

    for name, ours, theirs in pairs:
        out.compared += 1
        for column, (p, f) in at.items():
            shown, value = cell(ours, p), cell(theirs, f)
            verdict, why = compare_values(shown, value, date_order)
            if verdict == SAME:
                continue
            found = Difference(name, column, tidy(shown), tidy(value), why)
            if verdict != DIFFERENT:
                out.unclear.append(str(found))
            elif column in by_model:  # R-F10: the wrong columns or rows may have been compared
                out.unclear.append(f"{found}; the model matched this column")
            elif not key:
                out.unclear.append(f"{found}; the step names no key column, so another row may be meant")
            else:
                out.differences.append(found)
    return settle(out)


def places(names: list, wanted: str) -> list[int]:
    return [n for n, name in enumerate(names) if tidy(name).casefold() == tidy(wanted).casefold()]


def cell(row: list, n: int):
    return row[n] if n < len(row) else None  # a short CSV row


def heading_row(data: FileData, names: list[str]) -> int:
    """The row with the most known names; the first one when none is known."""
    top = data.rows[:HEADER_WITHIN]
    return max(range(len(top)), key=lambda n: sum(bool(places(top[n], w)) for w in names))


def find_columns(page: PageTable, data: FileData, wanted: list[str], guessed: dict[str, str], out: Outcome):
    """Where each column is, as {name: (on the page, in the file)}; which ones the model matched; the rows below the headings."""
    def in_file(row: list, name: str) -> list[int]:
        return places(row, name) or (places(row, guessed[name]) if name in guessed else [])

    head = heading_row(data, [*wanted, *guessed.values()])
    headings, at, by_model = data.rows[head], {}, set()
    spare = [tidy(h) for h in headings if tidy(h) and not places(page.columns, h) and not places(wanted, h)]
    for name in wanted:
        ours, theirs = places(page.columns, name), in_file(headings, name)
        if not ours:
            out.unclear.append(f"the page shows no column {name}")
        elif len(ours) > 1 or len(theirs) > 1:
            out.unclear.append(f"column {name} appears more than once")
        elif not theirs and spare:  # R-F10: it may be there under another name
            out.unclear.append(f"the file has no column {name}; it may be one of: {', '.join(spare)}")
        elif not theirs:
            out.differences.append(Difference("headings", name, name, "", "the file has no such column"))
        else:
            at[name] = ours[0], theirs[0]
            if not places(headings, name):
                by_model.add(name)
                out.notes.append(f"The model matched {name} on the page with {tidy(headings[theirs[0]])} in the file")
    return at, by_model, data.rows[head + 1:]


def count(page: PageTable, body: list[list], out: Outcome) -> None:
    """R-F11: does the file hold as many rows as the application says there are?"""
    if page.total is not None:
        if len(body) != page.total:
            out.differences.append(Difference("row count", "all", str(page.total), str(len(body))))
        elif len(page.rows) < page.total:
            out.notes.append(f"The page shows {len(page.rows)} of {page.total} rows. Those were compared; for the rest only the number of rows")
    elif page.partial:
        out.unclear.append(f"the page shows only part of the data and no total, so the {len(body)} rows in the file are not proven complete")
    elif len(body) > len(page.rows):
        out.unclear.append(f"the file has {len(body)} rows and the page shows {len(page.rows)}")


def key_of(value) -> str:
    """1001 on the page and the number 1001 in the file are one key; 007 and 7 are not."""
    text = tidy(value)
    n = number(text)
    return f"{n[0].normalize():f}" if n and not n[1] and "%" not in text else text


def by_key(page: PageTable, body: list[list], key: str, at: tuple[int, int], in_order: bool, out: Outcome) -> list:
    """Pairs of rows with the same key (R-F08); none when the key cannot identify a row."""
    if any(isinstance(cell(r, at[1]), date) for r in body):
        out.unclear.append(f"{key} holds dates, which cannot identify a row safely")
        return []
    ours, theirs = [key_of(cell(r, at[0])) for r in page.rows], [key_of(cell(r, at[1])) for r in body]
    usable = True
    for where, keys in (("page", ours), ("file", theirs)):
        if "" in keys:
            out.unclear.append(f"a row in the {where} has no {key} (a total line?)")
        if twice := next((k for k, times in Counter(keys).items() if k and times > 1), ""):
            out.unclear.append(f"{key} {twice} appears more than once in the {where}, so it cannot identify a row")
            usable = False
    if not usable:
        return []

    rows, on_page, pairs, missing = dict(zip(theirs, body)), set(ours), [], []
    for k, row in zip(ours, page.rows):
        short = k.lstrip("0")
        if not k:
            continue
        if k in rows:
            pairs.append((f"{key} {k}", row, rows[k]))
        elif short and short in rows and short not in on_page:  # 007 became 7: the same row with a wrong key
            pairs.append((f"{key} {k}", row, rows[short]))
        else:
            missing.append(k)
    if not pairs:
        out.unclear.append(f"no {key} on the page is in the file: another file, or written another way")
        return []
    out.differences += [Difference(f"{key} {k}", "whole row", "shown", "missing") for k in missing]
    if in_order:  # R-F09
        for n, (a, b) in enumerate(zip([k for k in ours if k in rows], [k for k in theirs if k in on_page]), start=1):
            if a != b:
                out.differences.append(Difference(f"position {n}", key, a, b, "another order"))
                break
    return pairs


def by_position(page: PageTable, body: list[list], out: Outcome) -> list:
    if len(body) < len(page.rows) and page.total is None:
        out.differences.append(Difference("row count", "all", str(len(page.rows)), str(len(body))))
    return [(f"row {n}", a, b) for n, (a, b) in enumerate(zip(page.rows, body), start=1)]


def settle(out: Outcome) -> Outcome:
    """A sure difference is a Fail. Any doubt is Pending. A Pass needs compared rows (R-F12)."""
    if out.differences:
        out.result = FAIL
    elif out.unclear or not out.compared:
        out.result = PENDING
    else:
        out.result = PASS
    return out


def write_differences(out: Outcome, to: Path) -> Path:
    """The evidence for a Fail. The reviewer opens it in Excel, so no value may start a formula there (R-F13)."""
    def safe(v: str) -> str:
        return "'" + v if v[:1] in tuple("=+-@") and not number(v) else v

    with to.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Row", "Column", "On the page", "In the file", "Remark"])
        w.writerows([safe(v) for v in (d.row, d.column, d.page, d.file, d.why)] for d in out.differences)
    return to
