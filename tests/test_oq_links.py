"""The agent links open questions (R-A39) and lists each one once (R-T19). Fake LLM, temp files."""

import json

from openpyxl import Workbook

from rag_assistant.analysis import OpenItem
from rag_assistant.llm import FakeLLMClient, LLMError
from rag_assistant.notes import load_notes
from rag_assistant.oq_links import build_lookup, link_open_questions, parse
from rag_assistant.requirements import FactsLookup
from rag_assistant.retrieve import Retriever
from test_change_requests import CR_02, CRCollection
from test_requirements import FakeCollection
from testcase_agent import feedback
from testcase_agent.generate import one_entry_per_question


def fresh_lookup(collection=None):
    return FactsLookup(Retriever(collection or FakeCollection(), embedder=None), {})


def test_R_A39_links_come_from_the_model_and_only_listed_ids_count(tmp_path):
    llm = FakeLLMClient(["Sure.\nAFFECTS | FR-24, FR-99"])
    links = link_open_questions(fresh_lookup(), llm, tmp_path / "links.json")
    assert links == {"oq02": ["FR-24", "GAP-04"]}  # FR-99 is not a requirement: dropped
    state = json.loads((tmp_path / "links.json").read_text())["oq02"]
    assert state["links"]["GAP-04"] == "observed gap of FR-24 in the document"  # added by code
    assert "FR-99" in state["warning"]


def test_R_A39_unchanged_requirements_are_not_asked_again(tmp_path):
    path = tmp_path / "links.json"
    link_open_questions(fresh_lookup(), FakeLLMClient(["AFFECTS | FR-24"]), path)
    llm = FakeLLMClient([])  # any call would raise
    assert link_open_questions(fresh_lookup(), llm, path) == {"oq02": ["FR-24", "GAP-04"]} and llm.calls == []


def test_R_A39_a_changed_requirement_is_asked_again_and_a_link_never_drops(tmp_path):
    path = tmp_path / "links.json"
    link_open_questions(fresh_lookup(), FakeLLMClient(["AFFECTS | FR-24"]), path)
    llm = FakeLLMClient(["AFFECTS | none"])  # after CR-02 the model thinks oq02 no longer matters
    links = link_open_questions(fresh_lookup(CRCollection([CR_02])), llm, path)
    [call] = llm.calls
    assert "[FR-24] limit quantity to 1 to 10" in call["user"] and "FR-23" not in call["user"]  # only the changed one
    assert links == {"oq02": ["FR-24", "GAP-04"]}  # a change request does not settle the question (R-A36)


def test_R_A39_no_model_uses_stored_links_and_a_failed_call_is_retried(tmp_path):
    path = tmp_path / "links.json"

    class Down(FakeLLMClient):
        def chat(self, system, user, schema=None):
            raise LLMError("Ollama is not running")

    assert link_open_questions(fresh_lookup(), Down([]), path) == {"oq02": []}
    assert link_open_questions(fresh_lookup(), None, path) == {"oq02": []}  # still not checked
    assert link_open_questions(fresh_lookup(), FakeLLMClient(["AFFECTS | FR-24"]), path) == {"oq02": ["FR-24", "GAP-04"]}


def test_build_lookup_gives_the_analysis_its_links(tmp_path):
    lk = build_lookup(Retriever(FakeCollection(), embedder=None), FakeLLMClient(["AFFECTS | FR-24"]),
                      path=tmp_path / "links.json")
    assert [q.id for q in lk.facts("FR-24").open_questions] == ["oq02"]
    assert lk.facts("FR-23").open_questions == []


def test_parse_reads_the_affects_line_written_loosely():
    assert parse("- **AFFECTS** | fr 24, GAP-4", {"FR-24", "GAP-04"}) == (["FR-24", "GAP-04"], [])
    assert parse("AFFECTS | none", {"FR-24"}) == ([], [])


# ---------------------------------------------------------------- R-T19: one row per question

def test_R_T19_one_row_per_question_with_all_requirements_and_blocks():
    lk = FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24", "GAP-04"]})
    items = [OpenItem(requirement_id="FR-24", type="open question", raised_for="PO", key="oq02",
                      text="oq02: ...", blocks=["FR-24-C2"]),
             OpenItem(requirement_id="GAP-04", type="open question", raised_for="PO", key="oq02",
                      text="oq02: ...", blocks=["GAP-04-C1"]),
             OpenItem(requirement_id="FR-24", type="change request", raised_for="Tester", key="CR-02:oq02",
                      text="CR-02 changed FR-24 while oq02 is open."),
             OpenItem(requirement_id="FR-24", type="knowledge gap", raised_for="PO", text="error text")]
    [q, gap] = one_entry_per_question(items, lk)
    assert (q.id, q.requirement_id, q.blocks) == ("OI-9052a", "FR-24, GAP-04", ["FR-24-C2", "GAP-04-C1"])
    assert q.text.startswith("What is the maximum quantity per item?") and "CR-02 changed FR-24" in q.text
    assert gap.type == "knowledge gap"


def test_R_T19_a_question_that_affects_nothing_is_still_listed():
    [q] = one_entry_per_question([], fresh_lookup())
    assert q.requirement_id == "" and "found no requirement" in q.text


def test_R_T19_one_answer_becomes_one_note_for_all_its_requirements(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Open items"
    ws.append(["Item ID", "Requirement ID", "Test case ID", "Type", "Question / gap", "Raised for", "Status", "Answer"])
    from rag_assistant.analysis import OpenItem, item_id
    qid = {oq: item_id(OpenItem(requirement_id="", type="open question", raised_for="PO", key=oq, text=""))
           for oq in ("oq01", "oq02")}
    ws.append([qid["oq02"], "FR-24, GAP-04", "", "open question", "What is the maximum?", "PO", "Open", "10"])
    ws.append([qid["oq01"], "", "", "open question", "Which gaps?", "PO", "Open", "none"])
    xlsx = tmp_path / "tc.xlsx"
    wb.save(xlsx)
    notes = tmp_path / "notes.jsonl"
    lines = feedback.import_answers(xlsx, "Asha", "PO", notes_path=notes,
                                    known_ids={"FR-24", "GAP-04"}, known_questions={"oq01", "oq02"})
    [note] = load_notes(notes)
    assert (note.requirement_ids, note.answers) == (["FR-24", "GAP-04"], "oq02")
    assert lines[0].endswith("for FR-24 GAP-04") and "register" in lines[1]


def test_R_A39_gaps_do_not_pull_in_their_requirements(tmp_path):
    links = link_open_questions(fresh_lookup(), FakeLLMClient(["AFFECTS | GAP-04"]), tmp_path / "l.json")
    assert links == {"oq02": ["GAP-04"]}  # GAP-04 is linked to FR-24, but FR-24 is not added


# ---------------------------------------------------------------- R-A40: kept lines vs new questions

def test_R_A40_kept_line_is_checked_against_a_question_linked_since_the_review(tmp_path):
    from rag_assistant.review import ReviewFile, ReviewSection, approved_analysis
    line = "C | boundary | AC1 | a quantity equal to the maximum is accepted | upper limit | none"
    review = ReviewFile(tmp_path / "review.md")
    before = FactsLookup(Retriever(FakeCollection(), embedder=None), {})  # oq02 not linked yet
    review.update(approved_analysis(before.facts("FR-24"), ReviewSection("FR-24", lines=[line])), "first")
    review.sections["FR-24"].reviewed = True
    assert review.sections["FR-24"].questions == set()

    after = FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24"]})
    checked = []

    def recheck(result, questions):
        checked.append([q.id for q in questions])
        for c in result.conditions:
            if "maximum" in c.condition:
                c.status, c.depends_on = "Blocked", "oq02"

    fresh = approved_analysis(after.facts("FR-24"), ReviewSection("FR-24", lines=[line]))
    review.update(fresh, "oq02 linked", recheck=recheck)
    s = review.sections["FR-24"]
    assert checked == [["oq02"]] and "| blocked: What is the maximum quantity per item?" in next(x for x in s.lines if "maximum" in x)
    assert s.questions == {"What is the maximum quantity per item?"}
