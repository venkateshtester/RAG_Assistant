"""Change request files (docs/scope_testcase_agent.md, "Change request files"): R-A34 to R-A37.

The fake collection holds the requirement rows of test_requirements plus change request rows,
the way ingest stores them (change, affects, change_date). No model is called.
"""

import pytest

from rag_assistant.analysis import Analyzer
from rag_assistant.llm import FakeLLMClient
from rag_assistant.requirements import FactsLookup
from rag_assistant.retrieve import Retriever
from rag_assistant.review import Approved, ReviewFile, ReviewSection, approved_analysis, fingerprint, gate, parse, render, section_from
from rag_assistant.rules import load_rules
from test_requirements import FakeCollection

CR_02 = ("CR-02", "Modify", ["FR-24"], "Dec 25, 2026", "3.5 Cart",
         "The system shall: limit quantity to 1 to 10 per item\n"
         "Acceptance criteria: Only whole numbers from 1 to 10 are accepted")
CR_01 = ("CR-01", "Add", [], "Dec 25, 2026", "3.5 Cart",
         "The system shall: let the user apply a coupon code\nAcceptance criteria: SAVE10 takes 10% off")
CR_03 = ("CR-03", "Remove", ["FR-30"], "Dec 25, 2026", "1. Approved changes",
         "The system shall: no longer show an order summary")


class CRCollection(FakeCollection):
    def __init__(self, changes):
        self.changes = changes

    def get(self, include=None, where=None):
        data = super().get(include, where)
        for cr, kind, affects, day, section, body in self.changes:
            data["ids"].append(f"cr::{cr}")
            data["documents"].append(f"Document: CR\nSection: {section}\nID: {cr}\nChange: {kind}\n{body}")
            meta = {"req_id": cr, "section": section, "kind": "table_row", "basis_status": "Proposed",
                    "basis": f"Change request ({day})", "change": kind, "change_date": day,
                    "source": "CR.docx", "priority": "Must"}
            if affects:
                meta["affects"] = meta["related_ids"] = affects  # ingest links them as well
            data["metadatas"].append(meta)
        return data


def lookup(*changes):
    return FactsLookup(Retriever(CRCollection(list(changes)), embedder=None), {"oq02": ["FR-24"]})


def test_R_A34_modify_replaces_text_and_keeps_links_and_questions():
    [fr24] = lookup(CR_02).lookup("FR-24")
    assert fr24.requirement == "limit quantity to 1 to 10 per item"
    assert fr24.acceptance_criteria == "Only whole numbers from 1 to 10 are accepted"
    assert (fr24.changed_by, fr24.source, fr24.basis) == (["CR-02"], "CR.docx", "Change request (Dec 25, 2026)")
    assert [c.id for c in fr24.linked] == ["GAP-04"]  # the CR is applied, not listed as context
    assert [q.id for q in fr24.open_questions] == ["oq02"]  # a person confirms an answer (R-A36)


def test_R_A34_newer_change_wins():
    older = ("CR-05", "Modify", ["FR-24"], "Dec 20, 2026", "3.5 Cart",
             "Acceptance criteria: Only whole numbers from 1 to 5 are accepted")
    [fr24] = lookup(CR_02, older).lookup("FR-24")  # file order does not matter, the date does
    assert fr24.changed_by == ["CR-05", "CR-02"]
    assert fr24.acceptance_criteria == "Only whole numbers from 1 to 10 are accepted"
    assert fr24.change_conflict == ""


def test_cr_id_means_the_requirement_it_changed_and_sections_skip_folded_rows():
    lk = lookup(CR_01, CR_02, CR_03)
    assert lk.resolve("CR-02") == ["FR-24"]
    assert lk.resolve("cart") == ["FR-23", "FR-24", "CR-01"]  # CR-01 (Add) is a requirement of its own


def test_a_change_makes_the_review_stale_and_others_stay_current():
    plain, changed = lookup(), lookup(CR_02)
    assert fingerprint(plain.facts("FR-24")) != fingerprint(changed.facts("FR-24"))
    assert fingerprint(plain.facts("FR-23")) == fingerprint(changed.facts("FR-23"))


def test_R_A35_withdrawn_requirement_is_not_analysed(tmp_path):
    lk = lookup(CR_03)
    llm = FakeLLMClient([])  # any model call would raise
    [r] = Analyzer(lk, llm, load_rules(), trace_dir=tmp_path).analyze("CR-03")
    assert r.facts.id == "FR-30" and r.facts.withdrawn_by == "CR-03"
    assert (r.conditions, llm.calls) == ([], [])
    assert "withdrawn by CR-03" in r.open_items[0].text and "obsolete" in r.open_items[0].text


def test_R_A35_withdrawn_requirement_never_passes_the_gate(tmp_path):
    lk = lookup(CR_03)
    approved, waiting = gate([lk.facts("FR-30")], ReviewFile(tmp_path / "review.md"))
    assert approved == [] and waiting[0].type == "change request"


def test_R_A36_change_on_a_requirement_with_an_open_question_asks_a_person(tmp_path):
    reply = "C | positive | AC1 | quantity 10 is accepted | upper limit of the range | none"
    [r] = Analyzer(lookup(CR_02), FakeLLMClient([reply, '{"reason": "x", "depends": false}']),
                   load_rules(), trace_dir=tmp_path).analyze("FR-24")
    [ask] = [i for i in r.open_items if i.type == "change request"]
    assert ask.raised_for == "Tester" and "CR-02 changed FR-24 while this question is still open" in ask.text and "oq02" not in ask.text
    assert any(i.type == "open question" and i.key == "oq02" for i in r.open_items)  # still open


@pytest.mark.parametrize("row, issue", [
    (("CR-04", "Modify", ["FR-99"], "Dec 25, 2026", "3.5 Cart", "Acceptance criteria: x"), "unknown IDs"),
    (("CR-04", "Modify", [], "Dec 25, 2026", "3.5 Cart", "Acceptance criteria: x"), "no requirement ID"),
    (("CR-04", "Update", ["FR-24"], "Dec 25, 2026", "3.5 Cart", "Acceptance criteria: x"), "not Add, Modify"),
])
def test_R_A37_a_change_that_cannot_be_applied_is_not_guessed(tmp_path, row, issue):
    lk = lookup(row)
    assert lk.resolve("CR-04") == ["CR-04"]  # not folded into any requirement
    assert lk.facts("FR-24").changed_by == []
    [r] = Analyzer(lk, FakeLLMClient([]), load_rules(), trace_dir=tmp_path).analyze("CR-04")
    assert r.conditions == [] and issue in r.open_items[0].text


def test_R_A37_two_changes_on_the_same_day_go_to_the_po(tmp_path):
    rival = ("CR-06", "Modify", ["FR-24"], "Dec 25, 2026", "3.5 Cart",
             "Acceptance criteria: Only whole numbers from 1 to 20 are accepted")
    lk = lookup(CR_02, rival)
    assert "CR-02 and CR-06 change FR-24 differently" in lk.facts("FR-24").change_conflict
    [r] = Analyzer(lk, FakeLLMClient([]), load_rules(), trace_dir=tmp_path).analyze("FR-24")
    assert r.conditions == [] and (r.open_items[0].type, r.open_items[0].raised_for) == ("conflict", "PO")


# ---------------------------------------------------------------- R-A38: delta review after a change

OLD_AC1 = "C | boundary | AC1 | a quantity of the maximum is accepted | upper limit | oq02"
OLD_GAP = "C | negative | GAP-04 | a quantity of 100,000 is rejected | GAP-04 is a defect | none"


def reviewed_fr24(tmp_path, record_criteria=True):
    review = ReviewFile(tmp_path / "review.md")
    facts = lookup().facts("FR-24")
    review.update(approved_analysis(facts, ReviewSection("FR-24", lines=[OLD_AC1, OLD_GAP])), "first analysis")
    s = review.sections["FR-24"]
    s.reviewed = True
    if not record_criteria:  # a section written before R-A38
        s.criteria = {}
    return review


def reanalyse_with_cr02(review):
    facts = lookup(CR_02).facts("FR-24")
    fresh = approved_analysis(facts, ReviewSection("FR-24", lines=[
        "C | boundary | AC1 | a quantity of 10 is accepted | the new upper limit | none",
        "C | negative | GAP-04 | an agent rewording of the GAP line | x | none"]))
    review.update(fresh, "changed by CR-02")
    return review.sections["FR-24"]


def test_R_A38_review_section_records_the_criteria(tmp_path):
    facts = lookup().facts("FR-24")
    review = ReviewFile(tmp_path / "review.md")
    review.sections["FR-24"] = section_from(approved_analysis(facts, ReviewSection("FR-24", lines=[OLD_AC1])), 1, "first")
    review.save()
    sections = ReviewFile(review.path).sections  # read back from the file and its meta
    assert sections["FR-24"].criteria["AC1"] == "Only whole numbers from 1 to the maximum are accepted"
    assert sections["FR-24"].lines == [OLD_AC1.replace("| oq02", "| blocked: What is the maximum quantity per item?")]
    assert sections["FR-24"].questions == {"What is the maximum quantity per item?"}


@pytest.mark.parametrize("record_criteria", [True, False])
def test_R_A38_lines_for_a_changed_criterion_are_dropped_and_written_new(tmp_path, record_criteria):
    new = reanalyse_with_cr02(reviewed_fr24(tmp_path, record_criteria))
    text = new.raw
    assert (new.version, new.reviewed) == (2, False)
    assert "C | boundary | AC1 | a quantity of the maximum is accepted" not in text  # approved for old text
    assert "Dropped from your v1 review, AC1 changed" in text
    assert "a quantity of 10 is accepted" in text and "NEW in v2: AC1 changed since your review." in text
    assert "a quantity of 100,000 is rejected" in text  # GAP-04 did not change: the review is kept
    assert "an agent rewording of the GAP line" not in text
    assert new.criteria["AC1"] == "Only whole numbers from 1 to 10 are accepted"


# ---------------------------------------------------------------- Agent 2: R-T18 and coverage

from test_testcase_agent import DRAFT, GOOD_TC, Fake  # noqa: E402
from testcase_agent import coverage  # noqa: E402
from testcase_agent.generate import GenerationResult, TestCaseAgent  # noqa: E402

GAP_TC = ("TITLE | Verify 100,000 is rejected\n"
          "STEP | ASSUMED | Open the cart page | The cart page shows the product\n"
          "STEP | FSD | Set the quantity to 100,000 | The quantity is rejected")


def cases_for(lines, replies, changes=(CR_02,), req="FR-24"):
    facts = lookup(*changes).facts(req)
    ap = Approved(approved_analysis(facts, ReviewSection(req, reviewed=True, lines=lines)), [], 1)
    return TestCaseAgent(Fake(replies), load_rules(), trace_dir=None).generate([ap]).test_cases


def test_R_T18_steps_from_a_changed_criterion_cite_the_cr_linked_rows_keep_fsd():
    ac1, gap = cases_for([DRAFT, OLD_GAP], [GOOD_TC, GAP_TC])
    assert [s.source for s in ac1.steps] == ["ASSUMED", "CR-02"]
    assert [s.source for s in gap.steps] == ["ASSUMED", "FSD"]  # GAP-04 still comes from the FSD


def test_R_T18_a_cr_added_requirement_cites_itself():
    [tc] = cases_for(["C | positive | AC1 | SAVE10 takes 10% off | the coupon works | none"], [GOOD_TC],
                     changes=(CR_01,), req="CR-01")
    assert tc.steps[-1].source == "CR-01"


def test_requirement_untouched_by_a_cr_keeps_fsd():
    [tc] = cases_for([DRAFT], [GOOD_TC], changes=())
    assert tc.steps[-1].source == "FSD"


def test_coverage_shows_withdrawn_and_cr_added_rows_and_hides_folded_cr_rows():
    lk = lookup(CR_01, CR_02, CR_03)
    meta = coverage.requirement_metadata(lk)
    assert "CR-01" in meta and "CR-02" not in meta and "CR-03" not in meta
    for rid, m in meta.items():  # ingest sets id_type; the fake rows do not
        m["id_type"] = rid.split("-")[0]
    reqs, _ = coverage.build(meta, {}, [], GenerationResult())
    by_id = {r.id: r for r in reqs}
    assert by_id["FR-30"].status == "Withdrawn by CR-03"
    assert by_id["CR-01"].status == "Not analysed"
