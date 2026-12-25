"""Tests for requirement facts (step 1a). A fake Chroma collection and the real Retriever:
no model, no network."""

import pytest

from rag_assistant.requirements import FactsLookup, UnknownTarget
from rag_assistant.retrieve import Retriever

D = "doc::"
ROWS = {
    "FR-23": ("3.5 Cart", "Proposed", [], "The system shall: show the cart total\n"
              "Acceptance criteria: Total equals the sum of line totals\nPriority: Must"),
    "FR-24": ("3.5 Cart", "Proposed", ["GAP-04"], "The system shall: limit quantity to a defined range\n"
              "Acceptance criteria: Only whole numbers from 1 to the maximum are accepted\n"
              "Priority: Must\nBasis: Proposed (see GAP-04)"),
    "FR-30": ("3.6 Checkout and order", "Observed", [], "The system shall: show an order summary\n"
              "Acceptance criteria: Summary lists every item"),
    "GAP-04": ("6. Observed gaps and open questions", "", ["FR-24"],
               "Observation: Quantity of 100,000 is accepted"),
    "NFR-01": ("5. Non-functional requirements", "", [], "Area: Performance\n"
               "Requirement: LCP <= 2.5 s\nHow to check: Lighthouse"),
}


class FakeCollection:
    def get(self, include=None, where=None):
        ids, docs, metas = [], [], []
        for rid, (section, basis, related, body) in ROWS.items():
            ids.append(D + rid)
            docs.append(f"Document: T\nSection: {section}\nID: {rid}\n{body}")
            meta = {"req_id": rid, "section": section, "kind": "table_row", "basis_status": basis,
                    "priority": "Must" if rid.startswith("FR") else ""}
            if related:
                meta["related_ids"] = related
            metas.append(meta)
        ids.append(D + "oq02")
        docs.append("Open question for the product owner. It is undecided: the document gives "
                    "no answer. Question: What is the maximum quantity per item?")
        metas.append({"req_id": "", "section": "Questions for the product owner", "kind": "open_question"})
        return {"ids": ids, "documents": docs, "metadatas": metas}


@pytest.fixture
def lookup():
    return FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24"]})


def test_fr24_facts_are_copied_word_for_word(lookup):
    [fr24] = lookup.lookup("FR-24")
    assert fr24.requirement == "limit quantity to a defined range"
    assert fr24.acceptance_criteria == "Only whole numbers from 1 to the maximum are accepted"
    assert (fr24.basis_status, fr24.priority, fr24.section) == ("Proposed", "Must", "3.5 Cart")


def test_linked_gap_and_open_question_come_along(lookup):
    [fr24] = lookup.lookup("fr 24")  # same ID written the way people type it
    assert [c.id for c in fr24.linked] == ["GAP-04"]
    assert [(q.id, q.question) for q in fr24.open_questions] == [
        ("oq02", "What is the maximum quantity per item?")]


def test_requirement_without_links_has_none(lookup):
    [fr23] = lookup.lookup("FR-23")
    assert fr23.linked == [] and fr23.open_questions == []


def test_section_by_full_name_or_short_name_in_document_order(lookup):
    assert lookup.resolve("3.5 Cart") == ["FR-23", "FR-24"]
    assert lookup.resolve("cart") == ["FR-23", "FR-24"]


def test_nfr_uses_how_to_check(lookup):
    [nfr] = lookup.lookup("NFR-01")
    assert (nfr.requirement, nfr.acceptance_criteria) == ("LCP <= 2.5 s", "Lighthouse")


def test_unknown_id_or_section_is_an_error(lookup):
    with pytest.raises(UnknownTarget):
        lookup.resolve("FR-99")
    with pytest.raises(UnknownTarget):
        lookup.resolve("payments")


def test_typo_in_links_file_fails_at_start():
    with pytest.raises(ValueError, match="oq09"):
        FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq09": ["FR-24"]})
    with pytest.raises(ValueError, match="FR-77"):
        FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-77"]})
