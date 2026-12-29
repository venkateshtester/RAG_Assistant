"""Step 1: read a requirements Word file and turn it into chunks.

Rules (from CLAUDE.md and docs/scope.md):
- one chunk per table row, with the column names and section repeated in it
- one chunk per prose paragraph, one chunk per open question
- keep ID, Basis, priority and linked IDs as metadata, so answers can cite them
- pictures become chunks too: screenshots.py finds and reads them; a caption belongs to its picture
- in a use-case document the requirements are headings (UC-AB-002, its views, batch jobs): usecases.py
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import docx
from docx.document import Document
from docx.oxml.ns import qn
from docx.table import Table

from rag_assistant.ids import base_of, find_ids, is_id
from rag_assistant.usecases import ROWS, RULE, Place, outline, split_parts

# A change request table: one row per change (docs/scope_testcase_agent.md, "Change request files")
CHANGE_TYPES = ("Add", "Modify", "Remove")
# The line under the title: "Dec 24, 2026 · @Venkatesh"
BYLINE_PATTERN = re.compile(r"^(?P<date>[A-Z][a-z]{2} \d{1,2}, \d{4})\s*·\s*(?P<author>@\S+)")
OPEN_QUESTION_MARK = "☐"
# "Figure 1: Cart page", "Screenshot: Cart page"; not "Image upload is limited to 5 MB"
FIGURE_PATTERN = re.compile(r"^(fig(ure)?|screenshot|image|picture)\b\.?\s*(\d|[:–-])", re.IGNORECASE)
PICTURE_TAGS = ("{http://schemas.openxmlformats.org/drawingml/2006/main}blip",  # Word 2007 and later
                "{urn:schemas-microsoft-com:vml}imagedata")  # older files


@dataclass(frozen=True)
class DocInfo:
    """Facts about the whole document, shared by all its chunks."""

    source: str  # file name, e.g. "Shop_demo_app_software_requirements.docx"
    title: str
    date: str
    author: str


@dataclass
class Chunk:
    """One searchable piece of the document, plus the metadata needed to cite it."""

    chunk_id: str
    text: str
    kind: str  # "table_row" | "paragraph" | "open_question" | "screenshot"
    section: str  # most specific heading, e.g. "3.5 Cart"
    section_path: str  # e.g. "3. Functional requirements > 3.5 Cart"
    doc: DocInfo
    req_id: str = ""  # "FR-24", or "" for rows without an ID
    id_type: str = ""  # "FR" | "BR" | "NFR" | "GAP" | ""
    basis: str = ""  # raw Basis cell, e.g. "Proposed (see GAP-04)"
    basis_status: str = ""  # "Observed" | "Proposed" | ""
    priority: str = ""  # "Must" | "Should" | "Could" | ""
    severity: str = ""  # gaps only: "High" | "Medium" | "Low" | ""
    related_ids: list[str] = field(default_factory=list)
    # change request rows only (the table has Change and Affects columns)
    change: str = ""  # "Add" | "Modify" | "Remove", or the cell as written if it is none of these
    affects: list[str] = field(default_factory=list)  # IDs the change replaces or removes
    change_date: str = ""  # the row's Date, else the document date
    # screenshots only (screenshots.py)
    screenshot: str = ""  # "SCR-01"; a long one has several chunks
    shows: list[str] = field(default_factory=list)  # requirement IDs it belongs to
    shows_sections: list[str] = field(default_factory=list)  # sections it is context for
    checked: bool = False  # a person compared the text with the picture
    # use-case documents only (usecases.py)
    use_case: str = ""  # "UC-AB-002" | "JOB-DAILY-REPORT"; req_id is that, or one of its views
    name: str = ""  # "UC-AB-002: Account Settings, Create View"
    position: int = 0  # place in the document: a requirement is put together from its chunks in this order
    criterion: str = ""  # the rule this chunk states, on one line
    context: str = ""  # what it says without stating a rule


def pictures_in(element) -> list:
    """The picture elements inside a paragraph or table cell, without pictures deleted by a tracked change."""
    return [e for e in element.iter(*PICTURE_TAGS)
            if not any(a.tag in (qn("w:del"), qn("w:moveFrom")) for a in e.iterancestors())]


def captions(blocks: list) -> dict[int, int]:
    """Position of a paragraph with a picture -> position of its caption, below it or else above it."""
    def is_caption(i: int) -> bool:
        if not 0 <= i < len(blocks) or isinstance(blocks[i], Table) or pictures_in(blocks[i]._p):
            return False
        text, style = blocks[i].text.strip(), blocks[i].style.name if blocks[i].style is not None else ""
        return bool(FIGURE_PATTERN.match(text) or style == "Caption" and text and not text.lower().startswith("table"))

    found: dict[int, int] = {}
    for i, block in enumerate(blocks):
        if not isinstance(block, Table) and pictures_in(block._p):
            if (own := next((n for n in (i + 1, i - 1) if is_caption(n) and n not in found.values()), None)) is not None:
                found[i] = own
    return found


def basis_status(basis: str, section_note: str) -> str:
    """'Observed' or 'Proposed' from the Basis cell.

    A table with no Basis column (the NFR table) takes it from the sentence above
    the table, which says "These are proposed targets".
    """
    for status in ("Observed", "Proposed"):
        if basis.startswith(status):
            return status
    if not basis and "proposed" in section_note.lower():
        return "Proposed"
    return ""


def heading_level(block) -> int:
    """1 to 9 for a Word heading, also for a client's own style based on one; 0 for anything else."""
    style = None if isinstance(block, Table) else block.style
    while style is not None:
        if m := re.fullmatch(r"heading (\d)", style.name or "", re.IGNORECASE):
            return int(m[1])
        style = style.base_style
    return 0


def read_blocks(document: Document, doc: DocInfo) -> tuple[list, list[Place]]:
    """Paragraphs and tables in reading order, and where each one stands."""
    blocks = list(document.iter_inner_content())
    headings = [(level, block.text.strip()) if (level := heading_level(block)) and block.text.strip() else (0, "")
                for block in blocks]
    return blocks, outline(headings, f"{doc.source} {doc.title}")


def parse_docx(path: Path) -> list[Chunk]:
    """Read the Word file top to bottom and return its chunks in document order."""
    document = docx.Document(str(path))
    doc = read_doc_info(document, path)
    chunks: list[Chunk] = []
    section_note = ""  # last prose paragraph seen in the current section
    table_no = paragraph_no = question_no = 0

    blocks, places = read_blocks(document, doc)
    of_pictures = set(captions(blocks).values())
    pictured: dict[str, int] = {}  # use case or view -> the block with its first picture
    for n, (block, place) in enumerate(zip(blocks, places)):
        if place.req and pictures_in(block._tbl if isinstance(block, Table) else block._p):
            pictured.setdefault(place.req, n)
        if n in of_pictures:
            continue  # part of the screenshot's own chunk, and not a note about the section
        if isinstance(block, Table):
            table_no += 1
            chunks += _table_chunks(block, table_no, n, place, section_note, doc)
            continue

        text = block.text.strip()
        style = block.style.name if block.style is not None else ""
        if heading_level(block):
            section_note = ""  # title and byline go into DocInfo, headings into the section of each chunk
        elif not text or BYLINE_PATTERN.match(text) or style.lower().startswith(("toc ", "table of figures")):
            continue
        elif text.startswith(OPEN_QUESTION_MARK):
            question_no += 1
            question = text.lstrip(OPEN_QUESTION_MARK).strip()
            body = f"Open question for the product owner. It is undecided: the document gives no answer. Question: {question}"
            chunks.append(_make_chunk(f"oq{question_no:02d}", "open_question", place, doc, [body]))
        else:
            paragraph_no += 1
            section_note = text
            chunk = _make_chunk(f"p{paragraph_no:02d}", "paragraph", place, doc, [text])
            if place.req:
                is_item = style.lower().startswith("list") or block._p.pPr is not None and block._p.pPr.numPr is not None
                _in_use_case(chunk, place, n * ROWS, text, is_rule=is_item or bool(RULE.search(text)))
            chunks.append(chunk)

    have = {c.req_id for c in chunks}
    for req, n in pictured.items():  # a view that has only screenshots is a requirement too (R-U06)
        if req not in have:
            chunk = _make_chunk(f"p-{req}", "paragraph", places[n], doc, [f"{places[n].name}: described by screenshots only."])
            _in_use_case(chunk, places[n], n * ROWS, "", is_rule=False)
            chunks.append(chunk)
    split_parts(chunks)
    return chunks


def _in_use_case(chunk: Chunk, place: Place, position: int, text: str, is_rule: bool) -> None:
    """R-U01, R-U02: a chunk of a use case, view or batch job. The headings below it are part of what it says."""
    chunk.req_id, chunk.use_case, chunk.id_type = place.req, place.base, place.base.split("-")[0]
    chunk.name, chunk.position = place.name, position
    chunk.related_ids = [i for i in find_ids(text) if base_of(i) != place.base]
    said = " ".join(": ".join([*place.under, text]).split())
    if is_rule:
        chunk.criterion = said
    elif text:
        chunk.context = said


def read_doc_info(document: Document, path: Path) -> DocInfo:
    """Title from the file properties or first heading; date and author from the byline."""
    title, date, author = document.core_properties.title or "", "", ""
    # with several Heading 1 the first one is a chapter ("Introduction"), not the title
    chapters = sum(p.style is not None and p.style.name == "Heading 1" and bool(p.text.strip()) for p in document.paragraphs) > 1
    for paragraph in document.paragraphs[:5]:
        text = paragraph.text.strip()
        if not title and not chapters and paragraph.style is not None and paragraph.style.name == "Heading 1":
            title = text
        if match := BYLINE_PATTERN.match(text):
            date, author = match["date"], match["author"]
    return DocInfo(source=path.name, title=title or path.stem, date=date, author=author)


def _cell_text(cell) -> str:
    """The text of a cell, with a table inside it: cell.text alone would leave that out."""
    parts = [" | ".join(_cell_text(c) for c in row.cells) for t in cell.tables for row in t.rows]
    return "\n".join([cell.text.strip(), *parts]).strip()


def _fields(headers: list[str], cells: list[str]) -> dict[str, str]:
    """Column name -> text. A column without a name, or a second one with the same name, is kept too."""
    out: dict[str, str] = {}
    for name, value in zip(headers, cells):
        if name not in out:
            out[name] = value
        elif value and value not in out[name].split("\n"):  # merged cells repeat their text
            out[name] = f"{out[name]}\n{value}".strip()
    return out


# The first column of a table that describes a use case: "Actor | Admin", one fact per row and no header row.
ABOUT = re.compile(r"(use case( (id|name|no\.?))?|actors?|(primary |secondary )?actor|pre-?\s?conditions?|post-?\s?conditions?|"
                   r"description|trigger|objective|purpose)\s*:?", re.IGNORECASE)
ROW_NUMBER = re.compile(r"(no\.?|s/?n\.?|#|seq\.?|item no\.?)", re.IGNORECASE)


def _table_chunks(
    table: Table, table_no: int, block: int, place: Place, section_note: str, doc: DocInfo
) -> list[Chunk]:
    """One chunk per body row. Row 0 holds the column names and is not a chunk itself."""
    rows = [[_cell_text(cell) for cell in row.cells] for row in table.rows]
    if not rows:
        return []
    about = bool(place.req) and len(rows[0]) == 2 and sum(bool(ABOUT.fullmatch(r[0])) for r in rows if r) >= 2
    if about:  # "Actor: Admin", not a header row and its values
        headers, body = ["", ""], [[f"{r[0].rstrip(' :')}: {r[1]}"] for r in rows if len(r) == 2 and r[1]]
    else:
        headers, body = rows[0], rows[1:]
    chunks = []
    is_change_table = "Change" in headers and "Affects" in headers
    for row_no, cells in enumerate(body, start=1):
        fields = _fields(headers, cells)
        req_id = fields.get("ID", "") if not place.req or is_id(fields.get("ID", "")) else ""
        basis = fields.get("Basis", "")
        # A change request row names the section it belongs to ("3.5 Cart") in its own cell.
        row_section = fields.pop("Section", "") if is_change_table else ""
        lines = [f"{name}: {value}" if name else value for name, value in fields.items() if value]
        if place.req and not lines:
            continue  # an empty row of a form
        said = "; ".join(line for line in lines if not ROW_NUMBER.fullmatch(line.split(":")[0]))
        if section_note:
            lines.append(f"Section note: {section_note}")
        chunk = _make_chunk(req_id or f"t{table_no:02d}-r{row_no:02d}", "table_row", place, doc, lines, row_section)
        chunk.req_id = req_id
        chunk.id_type = req_id.split("-")[0] if req_id else ""
        chunk.basis = basis
        chunk.basis_status = basis_status(basis, section_note)
        chunk.priority = fields.get("Priority", "")
        chunk.severity = fields.get("Severity", "")
        chunk.related_ids = [i for i in find_ids(" ".join(cells)) if i != req_id]
        if is_change_table:
            _mark_change(chunk, fields, doc)
        elif place.req and not req_id:
            one_cell = len({c for c in cells if c}) == 1 and len(headers) > 1  # "Contact details": a title inside the table
            _in_use_case(chunk, place, block * ROWS + row_no, said, is_rule=not about and not one_cell)
        chunks.append(chunk)
    return chunks


def _mark_change(chunk: Chunk, fields: dict[str, str], doc: DocInfo) -> None:
    """A change request row: what kind of change, which IDs, when. Approved means not yet in
    the app, so its Basis is Proposed: the existing 'proposed' handling applies unchanged."""
    raw = fields.get("Change", "").strip()
    chunk.change = next((t for t in CHANGE_TYPES if t.lower() == raw.lower()), raw)
    chunk.affects = find_ids(fields.get("Affects", ""))
    chunk.change_date = fields.get("Date", "") or doc.date
    approved = fields.get("Approved by", "")
    chunk.basis = f"Change request{', approved by ' + approved if approved else ''} ({chunk.change_date})"
    chunk.basis_status = "Proposed"


def _make_chunk(local_id: str, kind: str, place: Place, doc: DocInfo, body_lines: list[str], section: str = "") -> Chunk:
    """Build a chunk whose text starts with the document title and section, so it reads alone.
    section: a change request row names its own."""
    path = " > ".join([*place.path[:1], section]) if section else place.section_path
    text = "\n".join([f"Document: {doc.title}", f"Section: {path}", *body_lines])
    return Chunk(chunk_id=f"{Path(doc.source).stem}::{local_id}", text=text, kind=kind, section=section or place.section,
                 section_path=path, doc=doc)


def not_read(path: Path) -> list[str]:
    """Text Word shows but this reader cannot see. Said when a document is loaded, never silent (R-U07)."""
    body = docx.Document(str(path)).element.body
    def chars(tag: str, skip=lambda e: False) -> int:
        return sum(len(t.text or "") for e in body.iter(qn(tag)) if not skip(e) for t in e.iter(qn("w:t")))
    toc = lambda e: any("TOC" in (i.text or "") for i in e.iter(qn("w:instrText")))  # noqa: E731
    out = []
    if n := chars("w:ins"):
        out.append(f"{n} characters of tracked changes. Accept the changes in Word, save, and load the document again.")
    if n := chars("w:sdtContent", toc):
        out.append(f"{n} characters in content controls. Remove the content controls in Word (their text stays).")
    if n := chars("w:txbxContent") // 2:  # Word stores a text box twice
        out.append(f"about {n} characters in text boxes and drawings. Write them as normal text if they are requirements.")
    return out


def report(path: Path, chunks: list[Chunk]) -> str:
    """What became a requirement. The first thing to check for a new kind of document (R-U07)."""
    kinds = {k: sum(c.kind == k for c in chunks) for k in ("table_row", "paragraph", "open_question")}
    out = [f"{len(chunks)} chunks from {path.name}: {kinds}"]
    groups: dict[str, list[Chunk]] = {}
    for c in chunks:
        if c.req_id:
            groups.setdefault(c.req_id, []).append(c)
    rows = [r for r, cs in groups.items() if not cs[0].use_case]
    if rows:
        out.append(f"{len(rows)} requirements in table rows: {', '.join(rows[:8])}{', ...' if len(rows) > 8 else ''}")
    if heads := {r: cs for r, cs in groups.items() if cs[0].use_case}:
        out.append(f"{len(heads)} requirements from headings. Check that these are the right ones:")
        out += [f"  {r}: {cs[0].name} ({sum(bool(c.criterion) for c in cs)} rules)" for r, cs in heads.items()]
    if not groups:
        out.append("NO REQUIREMENTS FOUND: only the chat can use this document. Agent 1 needs an ID column (FR-01), "
                   "headings with use case numbers (UC-AB-002), or a batch job document (docs/agent_flows.md).")
    return "\n".join(out + [f"NOT READ: {x}" for x in not_read(path)])


if __name__ == "__main__":
    # uv run python -m rag_assistant.ingest docs/Shop_demo_app_software_requirements.docx
    file = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/Shop_demo_app_software_requirements.docx")
    all_chunks = parse_docx(file)
    print(report(file, all_chunks))
    sample = next((c for c in all_chunks if c.kind == "table_row"), all_chunks[0] if all_chunks else None)
    print(f"\nExample:\n{sample.text}" if sample else "No chunks found: check headings and tables.")
