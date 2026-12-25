"""Tests for Agent 2 (test cases), the Excel export and the feedback loop. No model, temp files."""

import json

import pytest
from openpyxl import load_workbook

from rag_assistant.llm import FakeLLMClient, LLMReply
from rag_assistant.notes import add_note
from rag_assistant.requirements import FactsLookup
from rag_assistant.retrieve import Retriever
from rag_assistant.review import Approved, ReviewSection, approved_analysis
from rag_assistant.rules import load_rules
from test_requirements import FakeCollection
from testcase_agent import feedback
from testcase_agent.export import TEMPLATE, write_excel
from testcase_agent.generate import ASSUMED_NOTE, TestCaseAgent, parse_test_case

DRAFT = "C | boundary | AC1 | quantity 0 is rejected | just below the lower limit | none"
BLOCKED = "C | boundary | AC1 | a quantity equal to the maximum is accepted | upper limit | oq02"
GOOD_TC = ("TITLE | Verify quantity 0 is rejected\nPRE | The user is signed in\n"
           "STEP | ASSUMED | Open the cart page | The cart page shows the product\n"
           "STEP | FSD | Set the quantity to 0 | The quantity is rejected")


class Fake(FakeLLMClient):
    """Plain calls get the canned replies; verify calls (with a schema) return `verdict`."""

    def __init__(self, replies, verdict=(True, True), contradicts=False, tests=(True, False)):
        super().__init__(replies)
        self.verdict, self.contradicts, self.tests = verdict, contradicts, tests

    def chat(self, system, user, schema=None):
        if schema is None:
            return super().chat(system, user)
        self.calls.append({"system": system, "user": user, "schema": schema})
        if "tests_condition" in schema["properties"]:  # R-T15
            return LLMReply(text=json.dumps({"reason": "r", "tests_condition": self.tests[0],
                                             "tests_more": self.tests[1]}), model="fake")
        if "contradicts" in schema["properties"]:  # R-T14 check on an ASSUMED step
            return LLMReply(text=json.dumps({"reason": "r", "contradicts": self.contradicts}), model="fake")
        return LLMReply(text=json.dumps({"reason": "r", "action_supported": self.verdict[0],
                                         "expected_supported": self.verdict[1]}), model="fake")


def approved(lines, req="FR-24", comments=(), version=1, notes=None):
    lookup = FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24"]}, notes_file=notes)
    facts = lookup.facts(req)
    section = ReviewSection(id=req, reviewed=True, lines=list(lines))
    return Approved(approved_analysis(facts, section), list(comments), version)


def run(lines, replies, verdict=(True, True), contradicts=False, **kw):
    llm = Fake(replies, verdict, contradicts)
    result = TestCaseAgent(llm, load_rules(), trace_dir=None).generate([approved(lines, **kw)])
    return result, llm


def test_draft_condition_becomes_a_test_case_with_why_and_one_expected_per_step():
    r, _ = run([DRAFT], [GOOD_TC])
    [tc] = r.test_cases
    assert (tc.id, tc.title, tc.why, tc.covers) == ("TC-FR24-01", "Verify quantity 0 is rejected",
                                                    "just below the lower limit", "AC1")
    assert [(s.no, s.source, s.expected) for s in tc.steps] == [
        (1, "ASSUMED", "The cart page shows the product"), (2, "FSD", "The quantity is rejected")]
    assert tc.preconditions == ["The user is signed in"] and tc.status == "Draft"
    assert any("Proposed" in n for n in tc.notes)  # FR-24 is Proposed


def test_R_T09_blocked_condition_gets_no_steps_and_no_llm_call():
    r, llm = run([BLOCKED], [])
    [tc] = r.test_cases
    assert tc.steps == [] and tc.status == "Blocked" and llm.calls == []
    assert any(n.startswith("Listed in Open items: OI-") for n in tc.notes)
    assert not any("oq02" in n for n in tc.notes)  # the question in plain words, never its id


def test_R_T01_step_without_expected_result_is_dropped():
    parsed = parse_test_case("TITLE | t\nSTEP | FSD | Click save\nSTEP | FSD | Click save | Saved")
    assert len(parsed["steps"]) == 1 and parsed["bad"] == ["STEP | FSD | Click save"]


def test_R_T02_and_R_T03_bad_tag_becomes_assumed_with_note_and_open_item():
    r, _ = run([DRAFT], ["TITLE | t\nSTEP | GUESS | Open cart | Cart shown\nSTEP | FSD | Set 0 | Rejected"])
    [tc] = r.test_cases
    assert tc.steps[0].source == "ASSUMED" and ASSUMED_NOTE in tc.steps[0].notes
    [item] = [i for i in r.open_items if i.type == "assumed step"]  # G5: one per requirement, for the Tester
    assert "Open cart" in item.text and item.raised_for == "Tester" and item.blocks == ["TC-FR24-01"]
    assert any("R-T02" in w for w in r.warnings)


def test_note_tag_must_name_a_real_note(tmp_path):
    notes = tmp_path / "n.jsonl"
    add_note(["FR-24"], "Asha", "PO", "clarification", "Quantity is set with a text box.", path=notes)
    reply = "TITLE | t\nSTEP | NOTE CN-001 | Type 0 in the quantity box | Rejected\nSTEP | NOTE CN-009 | x | y"
    r, _ = run([DRAFT], [reply], notes=notes)
    assert [s.source for s in r.test_cases[0].steps] == ["NOTE CN-001", "ASSUMED"]


def test_R_T08_invented_quoted_text_needs_clarification():
    r, _ = run([DRAFT], ['TITLE | t\nSTEP | FSD | Set 0 | Message "Minimum is 1" is shown'])
    assert r.test_cases[0].status == "Needs clarification"
    assert any("Minimum is 1" in i.text for i in r.open_items)


def test_R_T10_agent_chosen_numbers_are_flagged():
    r, _ = run([DRAFT], ["TITLE | t\nSTEP | FSD | Set the quantity to 7 | Accepted\nSTEP | FSD | Set 0 | Rejected"])
    notes = [" ".join(s.notes) for s in r.test_cases[0].steps]
    assert "7" in notes[0] and "chosen by the agent" not in notes[1]


def test_R_T04_and_R_T05_clarify_and_conflict_lines():
    r, _ = run([DRAFT], [GOOD_TC + "\nCLARIFY | Is 0 removed or rejected?\nCONFLICT | FSD rejects; comment keeps"])
    assert r.test_cases[0].status == "Needs clarification"
    types = {i.type for i in r.open_items if i.condition_id == "TC-FR24-01"}
    assert {"clarification", "conflict"} <= types


def test_R_T07_unsupported_expected_result_needs_clarification():
    r, llm = run([DRAFT], [GOOD_TC], verdict=(True, False))
    assert r.test_cases[0].status == "Needs clarification"
    supported_checks = [c for c in llm.calls if c["schema"] and "expected_supported" in c["schema"]["properties"]]
    assert len(supported_checks) == 1  # only the non-ASSUMED step is checked for support


def test_R_T07_fsd_action_not_in_sources_becomes_assumed():
    r, _ = run([DRAFT], [GOOD_TC], verdict=(False, True))
    assert r.test_cases[0].steps[1].source == "ASSUMED"


def test_R_T11_retry_then_open_item():
    r, _ = run([DRAFT], ["no format here", "still nothing"])
    assert r.test_cases[0].status == "Needs clarification"
    assert any("write this test case by hand" in i.text for i in r.open_items)


def test_reviewer_comments_reach_the_prompt_and_version_is_kept():
    r, llm = run([DRAFT], [GOOD_TC], comments=["use the quantity box in the cart"], version=2)
    assert "<comment>use the quantity box in the cart</comment>" in llm.calls[0]["user"]
    assert r.test_cases[0].version == 2 and any("version 2" in n for n in r.test_cases[0].notes)


def col(ws, name):
    """1-based column of a header, matched like the exporter does (spaces and newlines folded)."""
    return [" ".join(str(c.value or "").split()).lower() for c in ws[1]].index(name.lower()) + 1


def test_template_columns_kept_in_order_with_agent_columns_after(tmp_path):
    r, _ = run([DRAFT, BLOCKED], [GOOD_TC])
    xlsx = tmp_path / "tc.xlsx"
    write_excel(r, xlsx, application="Shop demo app")
    ws = load_workbook(xlsx).worksheets[0]
    template = [c.value for c in load_workbook(TEMPLATE).worksheets[0][1]]
    header = [c.value for c in ws[1]]
    assert header[:len(template)] == template  # every template column, same order, same text
    assert header[len(template):] == ["Requirement ID", "Covers", "Type", "Why this test", "Step source", "Basis",
                                      "Status", "Version", "Notes", "Review", "Reviewer comment", "Automation"]
    assert ws.freeze_panes == "F2"  # No. .. Test Case No stay visible while scrolling right
    agent = {h: ws.cell(row=2, column=col(ws, h)).value for h in ("Covers", "Why this test", "Step source",
                                                                  "Basis", "Status")}
    assert agent == {"Covers": "AC1: Only whole numbers from 1 to the maximum are accepted",
                     "Why this test": "just below the lower limit", "Step source": "ASSUMED",
                     "Basis": "Proposed", "Status": "Draft"}
    assert "Proposed" in ws.cell(row=2, column=col(ws, "Notes")).value
    assert ws.max_row == 1 + 2 + 1  # two steps + one placeholder row for the Blocked case
    first = {h: ws.cell(row=2, column=col(ws, h)).value for h in
             ("No.", "Name of the Application", "Function to Test", "Test Case No", "Module",
              "Priority (High/Medium/Low)", "Test Condition No.", "Test Steps", "Expected Result", "Tester")}
    assert first == {"No.": 1, "Name of the Application": "Shop demo app", "Function to Test": "FSD 3.5 Cart",
                     "Test Case No": "TC-FR24-01", "Module": "Cart", "Priority (High/Medium/Low)": "High",
                     "Test Condition No.": 1, "Test Steps": "Open the cart page",
                     "Expected Result": "The cart page shows the product", "Tester": None}
    # second step: only the step columns, as in the template's own layout
    assert ws.cell(row=3, column=col(ws, "Test Case No")).value is None
    assert ws.cell(row=3, column=col(ws, "Test Condition No.")).value == 2
    assert ws.cell(row=2, column=col(ws, "Prerequisite Activity/Condition For This Test")).value == \
        "1. The user is signed in"


def test_template_sample_rows_are_never_copied_and_required_columns_checked(tmp_path):
    from openpyxl import Workbook
    r, _ = run([DRAFT], [GOOD_TC])
    t = tmp_path / "t.xlsx"
    wb = Workbook()
    wb.active.append(["No.", "Test Case No", "Test case Description", "Test Condition No.", "Test Steps",
                      "Expected Result"])
    wb.active.append([1, "OLD-TC_001", "sample row from another project", 1, "x", "y"])
    wb.save(t)
    write_excel(r, tmp_path / "out.xlsx", template=t)
    ws = load_workbook(tmp_path / "out.xlsx").worksheets[0]
    assert "OLD-TC_001" not in [c.value for row in ws.iter_rows() for c in row]
    wb = Workbook()
    wb.active.append(["No.", "Test Steps"])
    wb.save(t)
    with pytest.raises(ValueError, match="test case no"):
        write_excel(r, tmp_path / "bad.xlsx", template=t)


def test_excel_roundtrip_reviews_and_answers(tmp_path):
    r, _ = run([DRAFT, BLOCKED], [GOOD_TC])
    xlsx = tmp_path / "tc.xlsx"
    write_excel(r, xlsx)
    wb = load_workbook(xlsx)
    ws = wb.worksheets[0]
    ws.cell(row=2, column=col(ws, "Review"), value="Accepted")
    ws.cell(row=4, column=col(ws, "Review"), value="Unnecessary")
    oi = wb["Open items"]
    oq_row = next(r for r in range(2, oi.max_row + 1)
                  if (oi.cell(row=r, column=5).value or "").startswith("What is the maximum quantity"))
    oi.cell(row=oq_row, column=col(oi, "Answer"), value="Maximum quantity is 10.")
    wb.save(xlsx)

    reviews = feedback.read_reviews(xlsx)
    assert [(x["test_case_id"], x["review"]) for x in reviews] == [("TC-FR24-01", "Accepted"),
                                                                   ("TC-FR24-02", "Unnecessary")]
    path = tmp_path / "fb.jsonl"
    assert feedback.store_reviews(reviews, path) == 2
    assert feedback.store_reviews(reviews, path) == 2 and len(path.read_text().splitlines()) == 2  # replaced
    assert "UNNECESSARY: TC-FR24-02" in feedback.report(path)

    notes = tmp_path / "notes.jsonl"
    lines = feedback.import_answers(xlsx, "Asha", "PO", notes_path=notes, known_questions={"oq02"})
    assert len(lines) == 1 and "(answer)" in lines[0]
    assert feedback.import_answers(xlsx, "Asha", "PO", notes_path=notes, known_questions={"oq02"}) == []  # not imported twice
    lookup = FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24"]}, notes_file=notes)
    assert lookup.facts("FR-24").open_questions == []  # the answer unblocks FR-24 (R-A15)


def test_bad_review_value_is_refused(tmp_path):
    r, _ = run([DRAFT], [GOOD_TC])
    xlsx = tmp_path / "tc.xlsx"
    write_excel(r, xlsx)
    wb = load_workbook(xlsx)
    ws = wb.worksheets[0]
    ws.cell(row=2, column=col(ws, "Review"), value="ok")
    wb.save(xlsx)
    with pytest.raises(ValueError, match="Accepted"):
        feedback.read_reviews(xlsx)


def test_R_T14_assumed_step_that_contradicts_the_fsd_needs_clarification():
    r, llm = run([DRAFT], [GOOD_TC], contradicts=True)
    assert r.test_cases[0].status == "Needs clarification"
    assert any("contradicts the FSD" in i.text for i in r.open_items)
    r, _ = run([DRAFT], [GOOD_TC], contradicts=False)
    assert r.test_cases[0].status == "Draft"


def test_R_T07_verifier_sees_the_approved_condition():
    """Without it, gemma flagged 'quantity 1 is accepted' as unsupported (evals/verifier_eval.py)."""
    r, llm = run([DRAFT], [GOOD_TC])
    [check] = [c for c in llm.calls if c["schema"] and "expected_supported" in c["schema"]["properties"]]
    assert '<approved_condition covers="AC1">quantity 0 is rejected</approved_condition>' in check["user"]


def test_prompts_have_no_stray_backslashes():
    from testcase_agent.generate import CONTRADICT_SYSTEM, SYSTEM, VERIFY_SYSTEM
    assert all("\\" not in p for p in (SYSTEM, VERIFY_SYSTEM, CONTRADICT_SYSTEM))
