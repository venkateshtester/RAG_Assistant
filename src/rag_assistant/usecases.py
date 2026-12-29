"""Use-case documents: requirements that are headings, not table rows (docs/scope_use_cases.md, rules/use_cases.md).

    3   UC-AB-002: Account Settings          -> UC-AB-002, only when rules stand directly under it
    3.1   Create View                       -> UC-AB-002-CREATE
            Field | Type | Rule             each row is one criterion
          Error messages                    a part of Create View, not a requirement
    3.2   Update View                       -> UC-AB-002-UPDATE

A batch job document has no such IDs: there each job heading is a requirement (JOB-...).
Code only: which heading became what is printed by `python -m rag_assistant.ingest <file>`, for a person to check.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace

from rag_assistant.ids import base_of

# "3.1 UC-AB-002: Account Settings", "Use Case UC_CD-06 Checkout". Word often puts another kind of dash.
_DASH = r"[-_‐‑–]"
UC_HEADING = re.compile(rf"^[\d.\s]*(?:use\s*case\s*[:\-–]?\s*)?(UC(?:{_DASH}[A-Z]{{1,6}}){{0,2}}{_DASH}\d{{1,4}})\b[\s:.\-–]*(.*)$", re.I)
VIEW = re.compile(r"\bviews?\b", re.I)
# A heading without the word "view" that still names something a user does. Only the first one on the way down counts.
ACTION = re.compile(r"\b(add|approve|approval|assign|cancel|create|creation|delete|deletion|deactivate|activate|details?|"
                    r"download|edit|export|import|list|listing|modify|new|reject|remove|reset|search|submit|update|upload)\b", re.I)
BATCH = re.compile(r"batch|job", re.I)
# Chapters of a batch job document that are no job: "Introduction", "Overview of the jobs", not "Reference Data Load".
NO_JOB = re.compile(r"[\d.\s]*(introduction|overview|purpose|scope|background|general|document (control|history|information)|"
                    r"(revision|version|change)( (history|log|control))?|approvals?|sign[- ]?off|distribution( list)?|glossary|"
                    r"definitions?|abbreviations?|acronyms?|references?|appendix|appendices|(table of )?contents|assumptions?)"
                    r"([\s:&/,]+(of|to|and|for|[a-z0-9]$)\b.*)?", re.I)
# A sentence that states a rule. Other sentences are context: they go to the agent, but need no test of their own.
RULE = re.compile(r"\b(shall|must|should|will|cannot|can ?not|may not|not allowed|only|mandatory|required|maximum|minimum|"
                  r"at least|at most|up to|within|if|when|unless|default)\b", re.I)
MAX_CRITERIA = 6  # R-U04: per part; Agent 1 writes two or three conditions for each
MAX_CHARS = 5000  # R-U04: about 1,250 tokens of the 8,192 the model gets


@dataclass(frozen=True)
class Place:
    """Where a paragraph, table or picture stands."""
    path: tuple[str, ...] = ()  # the headings above it
    base: str = ""  # "UC-AB-002" | "JOB-DAILY-REPORT" | ""
    title: str = ""  # the heading of the use case or job
    req: str = ""  # base, or base and view: "UC-AB-002-CREATE"
    view: str = ""  # "Create View"
    under: tuple[str, ...] = ()  # headings below the use case, job or view: "Error messages"

    @property
    def section(self) -> str:
        """R-U03: the use case is the section, so its views stay together in the Excel and the feature files."""
        return self.title or (self.path[-1] if self.path else "")

    @property
    def section_path(self) -> str:
        return " > ".join(self.path)

    @property
    def name(self) -> str:
        return ", ".join(x for x in (self.title, self.view) if x)


def slug(text: str) -> str:
    """'Create View' -> 'CREATE', 'View Details' -> 'VIEW-DETAILS'."""
    words = [w for w in re.findall(r"[A-Z0-9]+", re.sub(r"^[\d.\s]+", "", text).upper()) if w not in ("THE", "A", "AN", "OF", "AND", "FOR", "TO")]
    if len(words) > 1 and words[-1] == "VIEW":
        words.pop()
    return "-".join(words[:4]) or "VIEW"


def outline(headings: Iterable[tuple[int, str]], names: str = "") -> list[Place]:
    """One Place per block of the document. headings: (level, text) per block, level 0 = no heading.
    names: file name and title, to recognise a batch job document."""
    headings = list(headings)
    # A single Heading 1 is the title of the document; several are chapters.
    top = 1 if sum(level == 1 for level, _ in headings) > 1 else 2
    uses_ids = any(level and UC_HEADING.match(text) for level, text in headings)
    jobs = not uses_ids and bool(BATCH.search(names))
    stack: list[tuple[int, str]] = []
    used: set[str] = set()
    base_level = view_level = 0
    strong = False  # the current view has the word "view" in its heading
    place, out = Place(), []

    def unique(req: str) -> str:
        n, found = 2, req
        while found in used:
            found, n = f"{req}-{n}", n + 1
        used.add(found)
        return found

    for level, text in headings:
        if level and level >= top:
            stack = [x for x in stack if x[0] < level] + [(level, text)]
            path = tuple(t for _, t in stack)
            if base_level and level <= base_level:
                place, base_level, view_level = Place(), 0, 0
            if view_level and level <= view_level:
                place, view_level = replace(place, req=place.base, view=""), 0
            m = UC_HEADING.match(text) if uses_ids else None
            uc = re.sub(_DASH, "-", m[1]).upper() if m else ""
            if m and uc != place.base:
                place = Place(base=uc, req=uc, title=f"{uc}: {m[2]}" if m[2] else uc)
                base_level, view_level = level, 0
            elif jobs and level == top and not NO_JOB.fullmatch(text):
                job = unique(f"JOB-{slug(text)}")
                place, base_level = Place(base=job, req=job, title=text), level
            elif place.base.startswith("UC-"):
                is_view = bool(VIEW.search(text))
                if is_view and not (view_level and strong) or not view_level and ACTION.search(text):
                    name = m[2] if m and m[2] else text
                    place = replace(place, req=unique(f"{uc or place.base}-{slug(name)}"), view=re.sub(r"^[\d.\s]+", "", name))
                    view_level, strong = level, is_view
            depth = view_level or base_level
            place = replace(place, path=path, under=tuple(t for n, t in stack if depth and n > depth))
        out.append(place)
    return out


def split_parts(chunks: list) -> None:
    """R-U04: give every chunk of a use case its final req_id. A view with many rules becomes several
    requirements (-P2, -P3), cut between tables and headings where possible. What stands directly under a
    use case is a requirement only when it states a rule; else it is context for the views (R-U05)."""
    groups: dict[str, list] = {}
    for c in chunks:
        if c.use_case:
            groups.setdefault(c.req_id, []).append(c)
    views = {r for r in groups if r != base_of(r)}
    for req, members in groups.items():
        if req in {base_of(v) for v in views} and not any(c.criterion for c in members):
            for c in members:
                c.req_id = c.id_type = ""
            continue
        blocks: list[list] = []  # rows of one table, or one paragraph
        for c in members:
            if blocks and blocks[-1][0].position // ROWS == c.position // ROWS:
                blocks[-1].append(c)
            else:
                blocks.append([c])
        part, count, size = 1, 0, 0
        for block in blocks:
            rules, chars = sum(bool(c.criterion) for c in block), sum(len(c.criterion) for c in block)
            if count and (count + rules > MAX_CRITERIA or size + chars > MAX_CHARS):
                part, count, size = part + 1, 0, 0
            for c in block:
                if count and c.criterion and (count >= MAX_CRITERIA or size + len(c.criterion) > MAX_CHARS):
                    part, count, size = part + 1, 0, 0
                count, size = count + bool(c.criterion), size + len(c.criterion)
                c.req_id = req if part == 1 else f"{req}-P{part}"
    numbers: dict[str, int] = {}
    for c in chunks:  # what an answer cites: [UC-AB-002-CREATE.3]
        if c.use_case and c.req_id:
            numbers[c.req_id] = numbers.get(c.req_id, 0) + 1
            c.chunk_id = f"{c.chunk_id.split('::')[0]}::{c.req_id}.{numbers[c.req_id]}"


ROWS = 10_000  # position of a chunk = number of its block * ROWS + row of the table
