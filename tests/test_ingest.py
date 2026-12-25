"""Tests for Step 1 chunking. They read the real Word file; no model is called."""

from pathlib import Path

import pytest

from rag_assistant.ingest import Chunk, basis_status, find_ids, parse_docx

DOC = Path(__file__).parent.parent / "docs" / "Shop_demo_app_software_requirements.docx"


@pytest.fixture(scope="module")  # parse once, share across tests (like @BeforeAll)
def chunks() -> list[Chunk]:
    return parse_docx(DOC)


def by_id(chunks: list[Chunk], req_id: str) -> Chunk:
    return next(c for c in chunks if c.req_id == req_id)


def test_chunk_counts(chunks):
    # 90 body rows across 12 tables, 7 prose paragraphs, 4 open questions
    assert sum(c.kind == "table_row" for c in chunks) == 90
    assert sum(c.kind == "paragraph" for c in chunks) == 7
    assert sum(c.kind == "open_question" for c in chunks) == 4


@pytest.mark.parametrize("id_type, count", [("FR", 36), ("BR", 8), ("NFR", 10), ("GAP", 9)])
def test_every_id_appears_exactly_once(chunks, id_type, count):
    ids = [c.req_id for c in chunks if c.id_type == id_type]
    assert len(ids) == count
    assert ids == [f"{id_type}-{n:02d}" for n in range(1, count + 1)]


def test_header_row_is_not_a_chunk(chunks):
    assert not any("ID: ID" in c.text or "Item: Item" in c.text for c in chunks)


def test_chunk_ids_are_unique(chunks):
    assert len({c.chunk_id for c in chunks}) == len(chunks)


def test_fr24_reads_alone_and_links_to_its_gap(chunks):
    fr24 = by_id(chunks, "FR-24")
    assert fr24.section == "3.5 Cart"
    assert fr24.basis_status == "Proposed"
    assert fr24.priority == "Must"
    assert fr24.related_ids == ["GAP-04"]
    for line in ("Section: 3. Functional requirements > 3.5 Cart", "ID: FR-24",
                 "Acceptance criteria: Only whole numbers", "Basis: Proposed (see GAP-04)"):
        assert line in fr24.text


def test_gap_links_back_to_its_requirement(chunks):
    assert by_id(chunks, "GAP-04").related_ids == ["FR-24"]
    assert by_id(chunks, "GAP-03").related_ids == ["FR-31", "FR-33"]


def test_gap_severity_is_kept(chunks):
    assert [c.req_id for c in chunks if c.severity == "High"] == ["GAP-01", "GAP-02", "GAP-03"]


def test_nfr_without_basis_column_is_proposed(chunks):
    assert all(c.basis_status == "Proposed" for c in chunks if c.id_type == "NFR")


def test_open_questions_say_undecided(chunks):
    questions = [c for c in chunks if c.kind == "open_question"]
    assert all("undecided" in c.text for c in questions)
    assert any("maximum quantity per item" in c.text for c in questions)


def test_doc_metadata(chunks):
    doc = chunks[0].doc
    assert doc.title == "Shop demo app software requirements"
    assert (doc.date, doc.author) == ("Dec 24, 2026", "@Venkatesh")
    assert doc.source == DOC.name


def test_chunks_stay_well_under_embedder_limit(chunks):
    # bge-small reads at most 512 tokens. 300 words is a safe proxy until Step 2
    # counts real tokens with the embedder's own tokenizer.
    assert max(len(c.text.split()) for c in chunks) < 300


def test_find_ids_expands_ranges():
    assert find_ids("FR-22 to FR-25, BR-06") == ["FR-22", "FR-23", "FR-24", "FR-25", "BR-06"]


@pytest.mark.parametrize("basis, note, expected", [
    ("Observed (form only)", "", "Observed"),
    ("Proposed (see GAP-04)", "", "Proposed"),
    ("", "These are proposed targets.", "Proposed"),
    ("", "Some may be deliberate.", ""),
])
def test_basis_status(basis, note, expected):
    assert basis_status(basis, note) == expected


# ---------------------------------------------------------------- change request files

CR_DOC = Path(__file__).parent.parent / "docs" / "CR_demo_shop_changes.docx"


@pytest.fixture(scope="module")
def cr_chunks() -> list[Chunk]:
    return {c.req_id: c for c in parse_docx(CR_DOC) if c.req_id}


def test_change_rows_keep_kind_affects_and_date(cr_chunks):
    assert [(c.change, c.affects) for c in cr_chunks.values()] == [
        ("Add", []), ("Modify", ["FR-24"]), ("Remove", ["FR-13"])]
    assert all(c.change_date == "Dec 25, 2026" for c in cr_chunks.values())


def test_change_row_takes_its_section_from_its_own_cell(cr_chunks):
    assert cr_chunks["CR-02"].section == "3.5 Cart"
    assert "Section: 1. Approved changes > 3.5 Cart" in cr_chunks["CR-02"].text
    assert cr_chunks["CR-03"].section == "1. Approved changes"  # empty cell: the heading


def test_approved_change_is_proposed_not_yet_in_the_app(cr_chunks):
    c = cr_chunks["CR-01"]
    assert c.basis_status == "Proposed"
    assert c.basis == "Change request, approved by Product owner (Dec 25, 2026)"
    assert c.id_type == "CR"


def test_requirement_rows_are_not_change_rows(chunks):
    assert not any(c.change for c in chunks)
