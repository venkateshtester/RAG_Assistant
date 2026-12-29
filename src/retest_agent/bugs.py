"""Read the client's list of fixed bugs or release notes. Its text is data, never an instruction (B3)."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from openpyxl import load_workbook

MAX_BYTES, MAX_BUGS = 10_000_000, 500
# What clients call their columns. The first name found wins.
COLUMNS = {
    "id": ("bug id", "defect id", "issue key", "ticket id", "bug no", "defect no", "key", "ticket", "bug", "defect", "id"),
    "text": ("description", "bug description", "defect description", "summary", "title", "issue", "release note", "note"),
    "case": ("test case id", "test case no", "test case", "test cases"),
    "requirement": ("requirement id", "requirement", "requirements"),
    "module": ("module", "area", "component", "feature"),
    "changed": ("what changed", "change", "changes", "fix", "fix description", "changed files", "files", "resolution"),
    "status": ("status", "state"),
}
NOT_FIXED = re.compile(r"\b(open|new|reopened|in progress|to ?do|won'?t fix|rejected|deferred|not (yet )?fixed|unresolved)\b", re.I)
# A bug's number in running text. Test cases and requirements have numbers too, so those are left out.
BUG_ID = re.compile(r"(?<![\w-])(?!(?:TC|FR|NFR|BR|CR|GAP|UC|JOB|OI|UTF|ISO)-)[A-Z][A-Z0-9]{1,14}-\d+\b|#\d+\b")


@dataclass
class Bug:
    id: str
    text: str = ""
    case: str = ""
    requirement: str = ""
    module: str = ""
    changed: str = ""
    status: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def fixed(self) -> bool:
        return not NOT_FIXED.search(self.status)

    @property
    def words(self) -> str:
        return " ".join([self.text, self.changed])


def clean(value) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def header(row: list[str]) -> dict[str, int]:
    """field -> column number. Empty when this row is not the header of a bug list."""
    names = [re.sub(r"[_.:*]+", " ", c).strip().lower() for c in row]
    found = {f: next(names.index(a) for a in aliases if a in names) for f, aliases in COLUMNS.items() if any(a in names for a in aliases)}
    return found if "id" in found and len(found) > 1 else {}


def from_table(rows: list[list[str]]) -> list[Bug]:
    """The rows under the header. Text above it, such as a title, is skipped."""
    at = next((n for n, r in enumerate(rows[:20]) if header(r)), None)
    if at is None:
        return []
    col, out = header(rows[at]), []
    for n, r in enumerate(rows[at + 1:], start=1):
        if not any(r):
            continue
        values = {f: r[c] if c < len(r) else "" for f, c in col.items()}
        bug = Bug(**{**values, "id": values["id"] or f"(row {n} without an ID)"})
        out.append(bug)
    return out


def from_lines(lines: list[str]) -> list[Bug]:
    """Release notes: a line that names a bug is that bug; the lines indented under it belong to it."""
    out: list[Bug] = []
    for line in lines:
        text = clean(line)
        if m := BUG_ID.search(text):
            out.append(Bug(m[0], text))
        elif out and text and re.match(r"\s+\S", line):
            out[-1].text += f" {text}"
    return out


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path.name}: the text encoding is not known. Save it as UTF-8")


def read_bugs(path: Path) -> list[Bug]:
    if not path.is_file():
        raise ValueError(f"There is no file {path}")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name} is larger than 10 MB")
    kind = path.suffix.lower()
    if kind in (".xlsx", ".xlsm"):
        wb = load_workbook(path, read_only=True, data_only=True)
        bugs = [b for ws in wb.worksheets for b in from_table([[clean(v) for v in r] for r in ws.iter_rows(values_only=True)])]
    elif kind == ".csv":
        text = read_text(path)
        try:
            dialect = csv.Sniffer().sniff(text[:4000], ",;\t")
        except csv.Error:
            dialect = csv.excel
        bugs = from_table([[clean(v) for v in r] for r in csv.reader(io.StringIO(text), dialect)])
    elif kind == ".docx":
        doc = Document(str(path))
        bugs = [b for t in doc.tables for b in from_table([[clean(c.text) for c in r.cells] for r in t.rows])]
        bugs += from_lines([p.text for p in doc.paragraphs])
    elif kind in (".txt", ".md"):
        bugs = from_lines(read_text(path).splitlines())
    else:
        raise ValueError(f"{path.name}: use .xlsx, .xlsm, .csv, .docx, .txt or .md")
    if not bugs:
        raise ValueError(f"No bugs found in {path.name}. A table needs a header row with a bug ID and at least one more known column "
                         "(description, test case, requirement, module, what changed); a text needs one bug number per line, such as BUG-12")
    if len(bugs) > MAX_BUGS:
        raise ValueError(f"{path.name} has {len(bugs)} bugs; the limit is {MAX_BUGS}")
    return merged(bugs)


def merged(bugs: list[Bug]) -> list[Bug]:
    """The same bug twice, for example in a table and in the text above it, is one bug."""
    out: dict[str, Bug] = {}
    for b in bugs:
        if (first := out.setdefault(b.id.upper(), b)) is b:
            continue
        for name in ("text", "case", "requirement", "module", "changed", "status"):
            old, new = getattr(first, name), getattr(b, name)
            if new and new not in old:
                setattr(first, name, f"{old}; {new}" if old else new)
        first.notes.append("it is in the list more than once; the entries were joined")
    return list(out.values())
