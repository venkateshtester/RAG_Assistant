"""Tests for the whole Agent 1 -> review -> Agent 2 -> import cycle (gaps G1-G13, 2026-12-25).

No model: fake LLMs, a fake collection and temp files.
"""

import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from rag_assistant.answer import Assistant
from rag_assistant.api import create_app
from rag_assistant.llm import CachedLLM, FakeLLMClient
from rag_assistant.notes import add_note, load_notes
from rag_assistant.requirements import FactsLookup
from rag_assistant.retrieve import Retriever
from rag_assistant.review import ReviewFile, ReviewSection, approved_analysis, gate
from rag_assistant.rules import load_rules
from test_requirements import FakeCollection
from test_testcase_agent import BLOCKED, DRAFT, GOOD_TC, Fake, approved, col, run
from testcase_agent import feedback, register
from testcase_agent.export import write_excel, write_json
from testcase_agent.generate import TestCaseAgent

EXTRA = "C | negative | AC1 | letters in the quantity are rejected | type check | none"


def lookup(notes=None):
    return FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24"]}, notes_file=notes)


def excel(tmp_path, lines=(DRAFT, BLOCKED), replies=(GOOD_TC,)):
    r, _ = run(list(lines), list(replies))
    xlsx = tmp_path / "tc.xlsx"
    write_excel(r, xlsx)
    write_json(r, xlsx.with_suffix(".json"))
    return r, xlsx


def answer_row(xlsx, prefix, answer, status=None):
    wb = load_workbook(xlsx)
    oi = wb["Open items"]
    row = next(n for n in range(2, oi.max_row + 1) if (oi.cell(n, col(oi, "Question / gap")).value or "").startswith(prefix))
    oi.cell(row, col(oi, "Answer"), value=answer)
    if status:
        oi.cell(row, col(oi, "Status"), value=status)
    wb.save(xlsx)
    return oi.cell(row, 1).value


# ---------------------------------------------------------------- G1, G2: import

def test_G2_answer_is_stored_with_its_question(tmp_path):
    _, xlsx = excel(tmp_path)
    answer_row(xlsx, "What is the maximum quantity", "Maximum quantity is 10.")
    notes = tmp_path / "notes.jsonl"
    feedback.import_answers(xlsx, "Asha", "PO", notes_path=notes)
    [note] = load_notes(notes)
    assert note.text.startswith("Q: What is the maximum quantity") and "A: Maximum quantity is 10." in note.text


def test_G1_same_id_same_answer_skipped_new_answer_is_a_correction(tmp_path):
    _, xlsx = excel(tmp_path)
    answer_row(xlsx, "What is the maximum quantity", "Maximum quantity is 10.")
    notes = tmp_path / "notes.jsonl"
    assert len(feedback.import_answers(xlsx, "Asha", "PO", notes_path=notes)) == 1
    assert feedback.import_answers(xlsx, "Asha", "PO", notes_path=notes) == []
    answer_row(xlsx, "What is the maximum quantity", "Maximum quantity is 20.")
    [line] = feedback.import_answers(xlsx, "Asha", "PO", notes_path=notes)
    assert "correction" in line and len(load_notes(notes)) == 2  # never dropped silently


# ---------------------------------------------------------------- G6: register

def test_G6_register_keeps_first_seen_and_resolved_items_stay_resolved(tmp_path):
    reg = tmp_path / "reg.jsonl"
    r, xlsx = excel(tmp_path)
    assert register.sync_run(r.open_items, reg, today="2026-12-20")["new"] == len(r.open_items)
    item_id = answer_row(xlsx, "Steps not in the FSD", "", status="Resolved")
    feedback.import_answers(xlsx, "T", "Tester", notes_path=tmp_path / "n.jsonl", register_path=reg)
    r2, _ = run([DRAFT, BLOCKED], [GOOD_TC])
    counts = register.sync_run(r2.open_items, reg, today="2026-12-27")
    again = next(i for i in r2.open_items if i.id == item_id)
    assert (again.status, again.first_seen) == ("Resolved", "2026-12-20")
    assert counts["resolved earlier"] == 1 and counts["new"] == 0


# ---------------------------------------------------------------- G3: carry forward

def test_G3_reanalysis_keeps_the_review_unblocks_answered_lines_and_adds_only_new(tmp_path):
    notes = tmp_path / "notes.jsonl"
    review = ReviewFile(tmp_path / "review.md")
    facts = lookup(notes).facts("FR-24")
    review.update(approved_analysis(facts, ReviewSection("FR-24", lines=[DRAFT, BLOCKED])), "first analysis")
    s = review.sections["FR-24"]
    s.lines.append(EXTRA)  # the reviewer added a condition, commented and approved
    s.reviewed, s.comments = True, ["use the quantity box in the cart"]

    add_note(["FR-24"], "Asha", "PO", "answer", "Maximum quantity is 10.", answers="oq02", path=notes)
    facts2 = lookup(notes).facts("FR-24")
    fresh = approved_analysis(facts2, ReviewSection("FR-24", lines=[
        "C | positive | AC1 | a different agent wording | x | none",
        "C | boundary | CN-001 | quantity 10 is accepted | the answered maximum | none"]))
    review.update(fresh, "notes changed")
    new = review.sections["FR-24"]
    text = new.raw
    assert (new.version, new.reviewed) == (2, False)
    assert "letters in the quantity are rejected" in text  # the reviewer's line is kept
    assert "a different agent wording" not in text  # AC1 was covered by the review
    assert "NEW in v2: CN-001" in text and "quantity 10 is accepted" in text
    assert "now answered by CN-001" in text
    assert "comment: use the quantity box in the cart" in text


# ---------------------------------------------------------------- G11: stale approvals

def test_G11_approval_under_older_rules_passes_with_an_open_item(tmp_path):
    review = ReviewFile(tmp_path / "review.md")
    facts = lookup().facts("FR-24")
    review.update(approved_analysis(facts, ReviewSection("FR-24", lines=[DRAFT])), "first")
    review.sections["FR-24"].reviewed = True
    [a], _ = gate([facts], review, stamp="different")
    assert any(i.type == "stale review" for i in a.analysis.open_items)
    [a], _ = gate([facts], review, stamp=review.sections["FR-24"].rules)
    assert not any(i.type == "stale review" for i in a.analysis.open_items)


# ---------------------------------------------------------------- G7: repeatable runs

def test_G7_cached_llm_replays_the_same_prompt_across_runs(tmp_path):
    path = tmp_path / "cache.jsonl"
    inner = FakeLLMClient(["first answer"])
    cached = CachedLLM(inner, path)
    assert cached.chat("s", "u").text == cached.chat("s", "u").text == "first answer"
    assert len(inner.calls) == 1 and cached.hits == 1
    assert CachedLLM(FakeLLMClient([]), path).chat("s", "u").text == "first answer"  # next run
    with pytest.raises(Exception):
        CachedLLM(FakeLLMClient([]), path).chat("s", "changed prompt")  # new input is asked fresh


# ---------------------------------------------------------------- G9: tests its condition

def test_R_T15_case_that_misses_its_condition_needs_clarification():
    llm = Fake([GOOD_TC], tests=(False, False))
    r = TestCaseAgent(llm, load_rules(), trace_dir=None).generate([approved([DRAFT])])
    assert r.test_cases[0].status == "Needs clarification"
    assert any(i.type == "test design" and i.raised_for == "Tester" for i in r.open_items)
    llm = Fake([GOOD_TC], tests=(True, True))
    r = TestCaseAgent(llm, load_rules(), trace_dir=None).generate([approved([DRAFT])])
    assert r.test_cases[0].status == "Draft" and any("consider splitting" in n for n in r.test_cases[0].notes)


# ---------------------------------------------------------------- G4: reviewer decisions

def review_tc(xlsx, value, comment="", edit_step=None):
    wb = load_workbook(xlsx)
    ws = wb.worksheets[0]
    ws.cell(2, col(ws, "Review"), value=value)
    ws.cell(2, col(ws, "Reviewer comment"), value=comment)
    if edit_step:
        ws.cell(3, col(ws, "Test Steps"), value=edit_step)
    wb.save(xlsx)


def test_R_T16_edited_test_case_is_reused_with_the_reviewers_text(tmp_path):
    _, xlsx = excel(tmp_path, lines=[DRAFT])
    review_tc(xlsx, "Edited", edit_step="Type 0 in the quantity box")
    decisions = tmp_path / "decisions.jsonl"
    assert feedback.store_decisions(xlsx, decisions) == 1
    llm = Fake([])  # no model call may happen
    r = TestCaseAgent(llm, load_rules(), trace_dir=None, decisions_file=decisions).generate([approved([DRAFT])])
    [tc] = r.test_cases
    assert tc.steps[1].action == "Type 0 in the quantity box" and tc.notes[0].startswith("Reused: edited")
    assert llm.calls == []


def test_R_T16_rejected_is_rewritten_with_comment_and_unnecessary_is_not_written(tmp_path):
    _, xlsx = excel(tmp_path, lines=[DRAFT])
    review_tc(xlsx, "Rejected", comment="test it from the cart page, not the product page")
    decisions = tmp_path / "decisions.jsonl"
    feedback.store_decisions(xlsx, decisions)
    llm = Fake([GOOD_TC])
    TestCaseAgent(llm, load_rules(), trace_dir=None, decisions_file=decisions).generate([approved([DRAFT])])
    assert "not the product page" in llm.calls[0]["user"]

    review_tc(xlsx, "Unnecessary")
    feedback.store_decisions(xlsx, decisions)  # the latest decision wins
    r = TestCaseAgent(Fake([]), load_rules(), trace_dir=None, decisions_file=decisions).generate([approved([DRAFT])])
    assert r.test_cases == [] and any("marked Unnecessary" in i.text for i in r.open_items)


# ---------------------------------------------------------------- G13: API runs the same cycle

def test_G13_api_review_and_generate(tmp_path):
    llm = Fake(["C | boundary | AC1 | quantity 0 is rejected | just below the lower limit | none\n"
                "C | negative | GAP-04 | quantity 100,000 is rejected | observed defect | oq02", GOOD_TC])
    llm.contradicts = False
    llm_depends = llm.chat

    def chat(system, user, schema=None):  # the R-A13 dependency check answers "does not depend"
        if schema and "depends" in schema["properties"]:
            from rag_assistant.llm import LLMReply
            return LLMReply(text=json.dumps({"reason": "r", "depends": False}), model="fake")
        return llm_depends(system, user, schema)
    llm.chat = chat
    review_file = tmp_path / "review.md"
    app = create_app(lambda: Assistant(Retriever(FakeCollection(), embedder=None), llm, verify=False,
                                       trace_dir=tmp_path / "traces"),
                     trace_dir=tmp_path / "traces", feedback_file=tmp_path / "f.jsonl", oq_links={"oq02": ["FR-24"]},
                     notes_file=tmp_path / "notes.jsonl", review_file=review_file, output_dir=tmp_path / "out",
                     register_file=tmp_path / "reg.jsonl", decisions_file=tmp_path / "dec.jsonl")
    with TestClient(app) as c:
        assert "new, analysed -> v1" in c.post("/review/analyze", json={"target": "FR-24"}).json()["lines"][0]
        assert c.get("/review/status").json()["approved"] == []
        review_file.write_text(review_file.read_text().replace("reviewed: no", "reviewed: yes"))
        body = c.post("/generate", json={"target": "FR-24", "domain": "none"}).json()
    assert [t["id"] for t in body["test_cases"]] == ["TC-FR24-01", "TC-FR24-02"]
    assert len(body["files"]) == 3 and all((tmp_path / "out").glob("coverage-*.xlsx"))
    assert any(k == "Reviewed (approved)" for k, _ in body["coverage"])


def test_G10_carried_lines_move_to_the_criterion_they_test_after_a_split():
    from rag_assistant.analysis import Criterion
    from rag_assistant.review import closest_criterion
    crit = [Criterion(id="AC1", text="Message “Your Cart is Empty”", source="acceptance criteria"),
            Criterion(id="AC2", text="total $0", source="acceptance criteria"),
            Criterion(id="AC3", text="Start Shopping button", source="acceptance criteria")]
    assert closest_criterion({"covers": "AC1", "condition": "the total is displayed as $0"}, crit) == "AC2"
    assert closest_criterion({"covers": "AC1", "condition": "the empty cart message is displayed"}, crit) is None
    assert closest_criterion({"covers": "GAP-04", "condition": "total $0"}, crit) is None
