"""Step 1: read a requirements Word file and turn it into chunks.

Rules (from CLAUDE.md and docs/scope.md):
- one chunk per table row, with the column names and section repeated in it
- one chunk per prose paragraph, one chunk per open question
- keep ID, Basis, priority and linked IDs as metadata, so answers can cite them
- pictures become chunks too: screenshots.py finds and reads them; a caption belongs to its picture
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
from docx.text.paragraph import Paragraph

# "FR-24", "GAP-04", "CR-02" ... The ID types used in the documents (CR = change request).
ID_PATTERN = re.compile(r"\b(FR|BR|NFR|GAP|CR)-(\d{2})\b")
# "FR-01 to FR-06" -> FR-01, FR-02, ... FR-06
ID_RANGE_PATTERN = re.compile(r"\b(FR|BR|NFR|GAP|CR)-(\d{2}) to \1-(\d{2})\b")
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


def find_ids(text: str) -> list[str]:
    """Return every ID mentioned in text, in order, without repeats. Ranges are expanded."""
    found: list[str] = []
    for prefix, start, end in ID_RANGE_PATTERN.findall(text):
        found += [f"{prefix}-{n:02d}" for n in range(int(start), int(end) + 1)]
    found += [f"{prefix}-{num}" for prefix, num in ID_PATTERN.findall(text)]
    return list(dict.fromkeys(found))  # dict keeps order and drops repeats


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


def parse_docx(path: Path) -> list[Chunk]:
    """Read the Word file top to bottom and return its chunks in document order."""
    document = docx.Document(str(path))
    doc = read_doc_info(document, path)
    chunks: list[Chunk] = []
    h2 = h3 = ""  # current headings
    section_note = ""  # last prose paragraph seen in the current section
    table_no = paragraph_no = question_no = 0

    # iter_inner_content() gives paragraphs and tables in reading order,
    # so we always know which heading a table sits under.
    blocks = list(document.iter_inner_content())
    of_pictures = set(captions(blocks).values())
    for n, block in enumerate(blocks):
        if n in of_pictures:
            continue  # part of the screenshot's own chunk, and not a note about the section
        if isinstance(block, Table):
            table_no += 1
            chunks += _table_chunks(block, table_no, h2, h3, section_note, doc)
            continue

        text = block.text.strip()
        style = block.style.name if block.style is not None else ""
        if not text or style == "Heading 1" or BYLINE_PATTERN.match(text):
            continue  # title and byline go into DocInfo, not into chunks
        if style == "Heading 2":
            h2, h3, section_note = text, "", ""
        elif style == "Heading 3":
            h3, section_note = text, ""
        elif text.startswith(OPEN_QUESTION_MARK):
            question_no += 1
            question = text.lstrip(OPEN_QUESTION_MARK).strip()
            chunks.append(
                _make_chunk(
                    f"oq{question_no:02d}",
                    "open_question",
                    h2,
                    h3,
                    doc,
                    [
                        "Open question for the product owner. It is undecided: "
                        f"the document gives no answer. Question: {question}"
                    ],
                )
            )
        else:
            paragraph_no += 1
            section_note = text
            chunks.append(_make_chunk(f"p{paragraph_no:02d}", "paragraph", h2, h3, doc, [text]))
    return chunks


def read_doc_info(document: Document, path: Path) -> DocInfo:
    """Title from the file properties or first heading; date and author from the byline."""
    title, date, author = document.core_properties.title or "", "", ""
    for paragraph in document.paragraphs[:5]:
        text = paragraph.text.strip()
        if not title and paragraph.style is not None and paragraph.style.name == "Heading 1":
            title = text
        if match := BYLINE_PATTERN.match(text):
            date, author = match["date"], match["author"]
    return DocInfo(source=path.name, title=title or path.stem, date=date, author=author)


def _table_chunks(
    table: Table, table_no: int, h2: str, h3: str, section_note: str, doc: DocInfo
) -> list[Chunk]:
    """One chunk per body row. Row 0 holds the column names and is not a chunk itself."""
    rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
    headers, body = rows[0], rows[1:]
    chunks = []
    is_change_table = "Change" in headers and "Affects" in headers
    for row_no, cells in enumerate(body, start=1):
        fields = dict(zip(headers, cells))
        req_id = fields.get("ID", "")
        basis = fields.get("Basis", "")
        # A change request row names the section it belongs to ("3.5 Cart") in its own cell.
        row_section = fields.pop("Section", "") if is_change_table else ""
        lines = [f"{name}: {value}" for name, value in fields.items() if value]
        if section_note:
            lines.append(f"Section note: {section_note}")
        chunk = _make_chunk(
            req_id or f"t{table_no:02d}-r{row_no:02d}", "table_row", h2, row_section or h3, doc, lines
        )
        chunk.req_id = req_id
        chunk.id_type = req_id.split("-")[0] if req_id else ""
        chunk.basis = basis
        chunk.basis_status = basis_status(basis, section_note)
        chunk.priority = fields.get("Priority", "")
        chunk.severity = fields.get("Severity", "")
        chunk.related_ids = [i for i in find_ids(" ".join(cells)) if i != req_id]
        if is_change_table:
            _mark_change(chunk, fields, doc)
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


def _make_chunk(
    local_id: str, kind: str, h2: str, h3: str, doc: DocInfo, body_lines: list[str]
) -> Chunk:
    """Build a chunk whose text starts with the document title and section, so it reads alone."""
    section_path = f"{h2} > {h3}" if h3 else h2
    text = "\n".join([f"Document: {doc.title}", f"Section: {section_path}", *body_lines])
    return Chunk(
        chunk_id=f"{Path(doc.source).stem}::{local_id}",
        text=text,
        kind=kind,
        section=h3 or h2,
        section_path=section_path,
        doc=doc,
    )


if __name__ == "__main__":
    # uv run python -m rag_assistant.ingest docs/Shop_demo_app_software_requirements.docx
    file = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/Shop_demo_app_software_requirements.docx")
    all_chunks = parse_docx(file)
    kinds = {k: sum(c.kind == k for c in all_chunks) for k in ("table_row", "paragraph", "open_question")}
    print(f"{len(all_chunks)} chunks from {file.name}: {kinds}\n")
    sample = next((c for c in all_chunks if c.kind == "table_row"), all_chunks[0] if all_chunks else None)
    print(sample.text if sample else "No chunks found: check headings and tables.")
