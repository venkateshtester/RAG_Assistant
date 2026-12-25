"""Tests for context notes and the review gate. Fake collection, fake LLM, temp files."""

import pytest

from rag_assistant.analysis import Analyzer
from rag_assistant.notes import add_note, load_notes
from rag_assistant.requirements import FactsLookup
from rag_assistant.retrieve import Retriever
from rag_assistant.review import ReviewFile, gate, parse, run_analysis
from rag_assistant.rules import load_rules
from test_analysis import GOOD, ScriptedLLM
from test_requirements import FakeCollection

KNOWN = {"FR-23", "FR-24", "FR-30", "GAP-04", "NFR-01"}


@pytest.fixture
def env(tmp_path):
    notes = tmp_path / "notes.jsonl"
    lookup = FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24"]}, notes_file=notes)
    review = ReviewFile(tmp_path / "review" / "analysis_review.md")
    return lookup, review, notes, tmp_path


def analyzer(lookup, replies):
    return Analyzer(lookup, ScriptedLLM(replies), load_rules(), trace_dir=None)


def answer_oq02(notes):
    return add_note(["FR-24"], "Asha", "PO", "answer", "Maximum quantity per item is 10.", answers="oq02",
                    path=notes, known_ids=KNOWN, known_questions={"oq02"})


# ---------------------------------------------------------------- notes

def test_notes_get_ids_and_labels(env):
    _, _, notes, _ = env
    n1 = answer_oq02(notes)
    n2 = add_note(["FR-23"], "Ravi", "Developer", "clarification", "Quantity 0 removes the line.", path=notes)
    assert (n1.id, n2.id) == ("CN-001", "CN-002")
    assert n1.label().startswith("[NOTE CN-001, PO, ")
    assert [n.id for n in load_notes(notes)] == ["CN-001", "CN-002"]


def test_bad_notes_are_refused(env):
    _, _, notes, _ = env
    with pytest.raises(ValueError, match="FR-99"):
        add_note(["FR-99"], "A", "PO", "clarification", "x", path=notes, known_ids=KNOWN)
    with pytest.raises(ValueError, match="must name the open question"):
        add_note(["FR-24"], "A", "PO", "answer", "10", path=notes)
    with pytest.raises(ValueError, match="oq09"):
        add_note(["FR-24"], "A", "PO", "answer", "10", answers="oq09", path=notes, known_questions={"oq02"})


def test_R_A15_answer_note_removes_its_open_question(env):
    lookup, _, notes, _ = env
    assert [q.id for q in lookup.lookup("FR-24")[0].open_questions] == ["oq02"]
    answer_oq02(notes)
    [fr24] = lookup.lookup("FR-24")
    assert fr24.open_questions == [] and [n.id for n in fr24.notes] == ["CN-001"]
    assert lookup.lookup("FR-23")[0].notes == []  # only the requirements the note names


def test_note_is_a_criterion_and_its_numbers_are_source(env):
    lookup, _, notes, _ = env
    answer_oq02(notes)
    a = analyzer(lookup, ["C | boundary | CN-001 | quantity 10 is accepted | the PO set the maximum to 10 | none\n"
                          "C | boundary | CN-001 | quantity 11 is rejected | just above the maximum | none"])
    [r] = a.analyze("FR-24")
    assert [c.covers for c in r.conditions] == ["CN-001", "CN-001"]
    assert all(c.status == "Draft" for c in r.conditions)  # no open question left to block on
    assert not any("chosen by the agent" in n for c in r.conditions for n in c.notes)  # 10 and 11 come from CN-001
    assert '<note id="CN-001" role="PO" type="answer" answers="oq02">' in a.llm.calls[0]["user"]


def test_R_A16_conflict_line_becomes_open_item(env):
    lookup, _, _, _ = env
    [r] = analyzer(lookup, [GOOD[0] + "\nCONFLICT | FSD says whole numbers; CN-001 allows 0.5 steps"]).analyze("FR-24")
    assert any(i.type == "conflict" and "0.5" in i.text for i in r.open_items)


# ---------------------------------------------------------------- review file and gate

def test_first_run_writes_unreviewed_section(env):
    lookup, review, _, _ = env
    report = run_analysis(analyzer(lookup, ["\n".join(GOOD)]), "FR-24", review)
    assert "new, analysed -> v1" in report[0]
    s = parse(review.path.read_text())["FR-24"]
    assert (s.reviewed, s.version, s.changed) == (False, 1, "first analysis")
    assert any(line.startswith("C | boundary | AC1") for line in s.lines)
    assert any(line.startswith("GAP |") for line in s.lines)


def test_R_A17_unreviewed_waits_reviewed_goes_through_with_reviewer_edits(env):
    lookup, review, _, _ = env
    run_analysis(analyzer(lookup, ["\n".join(GOOD[:2])]), "FR-24", review)
    approved, waiting = gate(lookup.lookup("FR-24"), review)
    assert approved == [] and waiting[0].type == "awaiting review"

    # the reviewer approves, marks the 0 case for clarification, adds a line and a comment
    text = review.path.read_text().replace("reviewed: no", "reviewed: yes")
    text = text.replace("quantity 0 is rejected | none", "quantity 0 is rejected | clarify")  # C1 | type | criterion | condition | none
    text = text.replace("comment:", "C | negative | AC1 | quantity abc is rejected | text is not a whole number | none\n"
                                    "comment: use the quantity box in the cart, not the product page")
    review.path.write_text(text)
    [a], waiting = gate(lookup.lookup("FR-24"), ReviewFile(review.path))
    assert waiting == []
    assert [c.status for c in a.analysis.conditions] == ["Draft", "Needs clarification", "Draft"]
    assert a.comments == ["use the quantity box in the cart, not the product page"]
    assert any(i.condition_id == "FR-24-C2" for i in a.analysis.open_items)  # R-A14 still applies


def test_unchanged_requirement_is_kept_without_an_llm_call(env):
    lookup, review, _, _ = env
    run_analysis(analyzer(lookup, ["\n".join(GOOD[:2])]), "FR-24", review)
    review.path.write_text(review.path.read_text().replace("reviewed: no", "reviewed: yes"))
    review = ReviewFile(review.path)
    report = run_analysis(analyzer(lookup, []), "FR-24", review)  # no replies: an LLM call would fail
    assert "unchanged, kept (v1, reviewed: yes)" in report[0]


def test_R_A18_answer_note_reanalyses_as_next_version_and_needs_review_again(env):
    lookup, review, notes, tmp_path = env
    run_analysis(analyzer(lookup, ["\n".join(GOOD)]), "FR-24", review)
    review.path.write_text(review.path.read_text().replace("reviewed: no", "reviewed: yes"))
    review = ReviewFile(review.path)
    answer_oq02(notes)

    _, waiting = gate(lookup.lookup("FR-24"), review)  # changed since review: no test cases
    assert "changed since it was reviewed" in waiting[0].text

    report = run_analysis(analyzer(lookup, ["C | boundary | CN-001 | quantity 10 is accepted | PO max | none"]),
                          "FR-24", review)
    assert "changed, analysed -> v2" in report[0]
    s = ReviewFile(review.path).sections["FR-24"]
    assert (s.reviewed, s.version) == (False, 2) and "CN-001 answers oq02" in s.changed
    [old] = list((review.path.parent / "history").iterdir())
    assert old.name.startswith("FR-24-v1-") and "reviewed: yes" in old.read_text()


def test_suggestions_survive_the_review_file(env):
    lookup, review, _, _ = env
    run_analysis(analyzer(lookup, ["C | negative | NONE | page loads fast | speed | none\n" + GOOD[0]]),
                 "FR-24", review)
    review.path.write_text(review.path.read_text().replace("reviewed: no", "reviewed: yes"))
    [a], _ = gate(lookup.lookup("FR-24"), ReviewFile(review.path))
    assert any(i.type == "suggestion" and "page loads fast" in i.text for i in a.analysis.open_items)


def test_comment_written_on_the_reviewed_line_counts():
    s = parse("## FR-06\nreviewed: yes, we need to add signin\nC | positive | AC1 | x | y | none\ncomment:\n")["FR-06"]
    assert s.reviewed and s.comments == ["we need to add signin"]
    assert not parse("## FR-06\nreviewed: no\n")["FR-06"].reviewed


# ---------------------------------------------------------------- "all" and long runs

def test_all_means_every_requirement_row_in_document_order(env):
    lookup, _, _, _ = env
    assert lookup.resolve("all") == ["FR-23", "FR-24", "FR-30", "NFR-01"]  # GAP rows are not requirements


def test_failed_model_call_is_not_saved_and_is_retried_next_run(env):
    lookup, review, _, _ = env
    lines = []
    report = run_analysis(analyzer(lookup, []), "FR-24 FR-23", review, progress=lines.append)  # Ollama down
    assert all("FAILED, not saved" in line for line in report) and review.sections == {}
    assert lines[0].startswith("[1/2] FR-24: FAILED")
    report = run_analysis(analyzer(lookup, ["\n".join(GOOD)]), "FR-24", review)  # Ollama back
    assert report[0].startswith("FR-24: new, analysed -> v1")


def test_each_requirement_is_saved_as_soon_as_it_is_done(env):
    lookup, review, _, _ = env

    class StopsAfterOne:  # the run dies on the second requirement (Ollama killed, Ctrl-C)
        facts = lookup

        def __init__(self):
            self.inner = analyzer(lookup, ["\n".join(GOOD)])

        def analyze_one(self, facts):
            if facts.id != "FR-23":
                raise KeyboardInterrupt
            return self.inner.analyze_one(facts)

    with pytest.raises(KeyboardInterrupt):
        run_analysis(StopsAfterOne(), "FR-23 FR-24", review)
    assert "FR-23" in ReviewFile(review.path).sections  # on disk although the run never finished
