"""Requirement IDs: the one place that knows how they look.

Two kinds:
- a table row with an ID column: FR-24, BR-05, NFR-01, GAP-04, CR-02
- a part of a use-case document (usecases.py), where the ID comes from headings:
    UC-AB-002           what stands directly under the use case
    UC-AB-002-CREATE    its "Create View"
    UC-AB-002-CREATE-P2 the second part of a view that is too long for one analysis
    JOB-DAILY-REPORT    a batch job, named by its heading
"""

from __future__ import annotations

import re

ROW_TYPES = ("FR", "BR", "NFR", "GAP", "CR")
HEADING_TYPES = ("UC", "JOB")

_UC = r"UC(?:-[A-Z]{1,6}){0,2}-\d{1,4}"
_HEADING_ID = rf"(?:{_UC}(?:-[A-Z0-9]+)*|JOB(?:-[A-Z0-9]+)+)"
# In a document IDs are written in full, in capitals.
IN_DOCUMENT = re.compile(rf"\b(?:(?:FR|BR|NFR|GAP|CR)-\d{{2}}|{_HEADING_ID})\b")
# "FR-01 to FR-06" -> FR-01, FR-02, ... FR-06
RANGE = re.compile(r"\b(FR|BR|NFR|GAP|CR)-(\d{2}) to \1-(\d{2})\b")
# People write "fr 24", "FR24", "uc ab 002". JOB only in capitals: "job-related" is an ordinary word.
# Not inside a test case ID (TC-UC-AB-002-CREATE-01).
IN_QUESTION = re.compile(
    r"\b(?P<row>fr|br|nfr|gap|cr)[\s-]?(?P<no>\d{1,2})\b"
    r"|(?<!TC-)\b(?P<uc>uc(?:[\s-][a-z]{1,6}){0,2}[\s-]\d{1,4}(?:-[a-z0-9]+)*)\b"
    r"|(?<!TC-)\b(?P<job>(?-i:JOB(?:-[A-Z0-9]+)+))\b", re.IGNORECASE)
WHOLE = re.compile(rf"(?:(?:FR|BR|NFR|GAP|CR)-\d+|{_HEADING_ID})")
_BASE = re.compile(rf"{_UC}|JOB(?:-[A-Z0-9]+)+")


def _written(m: re.Match) -> str:
    if m["row"]:
        return f"{m['row'].upper()}-{int(m['no']):02d}"
    return re.sub(r"\s", "-", m["uc"] or m["job"]).upper()


def normalize_ids(text: str) -> str:
    """Write every ID the same way the document does: 'fr 6' -> 'FR-06'."""
    return IN_QUESTION.sub(_written, text)


def ids_in(text: str) -> list[str]:
    """IDs named in a question, normalised, in order, without repeats."""
    return list(dict.fromkeys(_written(m) for m in IN_QUESTION.finditer(text)))


def find_ids(text: str) -> list[str]:
    """Every ID mentioned in document text, in order, without repeats. Ranges are expanded."""
    found: list[str] = []
    for prefix, start, end in RANGE.findall(text):
        found += [f"{prefix}-{n:02d}" for n in range(int(start), int(end) + 1)]
    return list(dict.fromkeys(found + IN_DOCUMENT.findall(text)))


def is_id(text: str) -> bool:
    return bool(WHOLE.fullmatch(text))


def base_of(req_id: str) -> str:
    """'UC-AB-002-CREATE-P2' -> 'UC-AB-002'. A row ID or a job is its own base."""
    m = _BASE.match(req_id)
    return m[0] if m and req_id.startswith("UC-") else re.sub(r"-P\d+$", "", req_id)


def expand(named: str, known) -> list[str]:
    """What a person means by an ID: 'UC-AB-002' is the whole use case with all its views,
    'UC-AB-002-CREATE' that view with all its parts. Every other ID is just itself. [] = unknown."""
    if named.startswith(HEADING_TYPES) and named == base_of(named):
        return [k for k in known if k == named or k.startswith(named + "-") and base_of(k) == named]
    parts = [k for k in known if k == named or re.fullmatch(re.escape(named) + r"-P\d+", k)]
    if parts or not named.startswith("UC-"):
        return parts
    return [k for k in known if k.startswith(named + "-")]  # "UC-AB-002-CREATE" for ...-CREATE-USER


def module_of(section: str) -> str:
    """'3.5 Cart' -> 'Cart', 'UC-AB-002: Account Settings' -> 'Account Settings'."""
    return re.sub(rf"^(?:[\d.]+\s+)?(?:{_UC}\s*[:\-–]?\s*)?", "", section).strip() or section
