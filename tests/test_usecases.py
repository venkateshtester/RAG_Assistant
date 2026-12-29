"""Documents whose requirements are use cases, views and batch jobs (rules/use_cases.md). No model is called."""

import io
import sys
from pathlib import Path

import docx
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent.parent / "evals"))
from test_requirements import FakeCollection  # noqa: E402
from usecase_sample import FIELDS, back_office, batch_jobs, table  # noqa: E402

from rag_assistant import index as ix  # noqa: E402
from rag_assistant.analysis import Analyzer, RequirementAnalysis, apply_rules, build_prompt, numbers_in, split_criteria  # noqa: E402
from rag_assistant.ids import base_of, expand, find_ids, ids_in, is_id, module_of  # noqa: E402
from rag_assistant.ingest import not_read, parse_docx, report  # noqa: E402
from rag_assistant.llm import FakeLLMClient  # noqa: E402
from rag_assistant.oq_links import link_open_questions  # noqa: E402
from rag_assistant.requirements import FactsLookup, UnknownTarget  # noqa: E402
from rag_assistant.retrieve import Hit, Retriever, tell_apart, tokenize  # noqa: E402
from rag_assistant.review import carry_forward, fingerprint, parse, section_from  # noqa: E402
from rag_assistant.rules import load_rules  # noqa: E402
from rag_assistant.screenshots import find_pictures, texts_of, update  # noqa: E402
from rag_assistant.usecases import outline, slug  # noqa: E402
from testcase_agent.coverage import requirement_metadata, sort_key  # noqa: E402


class WordCounter:
    """Stands in for the embedder: one token per word."""
    def count_tokens(self, text):
        return len(text.split())

    def embed_documents(self, texts):
        return [[float(len(t)), 1.0] for t in texts]


@pytest.fixture
def client():
    import chromadb
    c = chromadb.EphemeralClient()
    for col in c.list_collections():
        c.delete_collection(col.name)
    return c


@pytest.fixture
def office(tmp_path):
    back_office(tmp_path / "office.docx")
    return tmp_path / "office.docx"


def load(client, *paths, shots=()):
    for p in paths:
        col = ix.build_index(p, WordCounter(), client, flags={}, shots=list(shots))
    return FactsLookup(Retriever(col, embedder=None), {})


# ---------------------------------------------------------------- IDs

def test_ids_are_read_in_documents_and_in_questions():
    assert find_ids("see UC-AB-002, FR-01 to FR-03 and UC-CD-06-CREATE.") == ["FR-01", "FR-02", "FR-03", "UC-AB-002", "UC-CD-06-CREATE"]
    assert ids_in("what does uc ab 002 do, and fr 6? Is it job-related?") == ["UC-AB-002", "FR-06"]
    assert ids_in("TC-UC-AB-002-CREATE-01 failed") == []  # a test case, not a requirement
    assert is_id("JOB-DAILY-REPORT") and not is_id("Create View")
    assert "uc-ab-002" in tokenize("Section: UC-AB-002: Account Settings")
    assert numbers_in("UC-AB-002-CREATE allows 60 characters") == {60}


def test_an_id_means_the_whole_use_case_or_the_whole_view():  # R-U03
    known = ["UC-AB-002", "UC-AB-002-CREATE", "UC-AB-002-CREATE-P2", "UC-AB-002-DELETE", "UC-AB-0021-LIST", "FR-01"]
    assert expand("UC-AB-002", known) == known[:4]
    assert expand("UC-AB-002-CREATE", known) == known[1:3]
    assert expand("FR-01", known) == ["FR-01"] and expand("UC-AB-009", known) == expand("FR-02", known) == []
    assert base_of("UC-AB-002-CREATE-P2") == "UC-AB-002" and base_of("JOB-LOAN-REPORT-P2") == "JOB-LOAN-REPORT"


def test_module_names():
    assert [module_of(s) for s in ("3.5 Cart", "UC-AB-002: Account Settings", "Overdue Reminder Job", "3.1 UC-CD-06 Checkout")] == \
        ["Cart", "Account Settings", "Overdue Reminder Job", "Checkout"]


# ---------------------------------------------------------------- headings

def places(*headings, names=""):
    return [p.req for p in outline(headings, names)]


def test_views_and_actions_are_requirements_and_other_headings_are_not():  # R-U01
    assert places((1, "Intro"), (1, "Use cases"), (2, "3.1 UC-AB-002: Users"), (3, "Overview"), (3, "Create View"), (4, "Add button"),
                  (4, "Error messages"), (3, "Business rules"), (3, "Delete user"), (2, "Notes")) == \
        ["", "", "UC-AB-002", "UC-AB-002", "UC-AB-002-CREATE", "UC-AB-002-CREATE", "UC-AB-002-CREATE", "UC-AB-002", "UC-AB-002-DELETE-USER", ""]


def test_a_view_below_an_action_heading_is_still_a_view():
    assert places((2, "UC_AB–002 Users"), (3, "User list"), (4, "Create View"), (4, "Update View")) == \
        ["UC-AB-002", "UC-AB-002-USER-LIST", "UC-AB-002-CREATE", "UC-AB-002-UPDATE"]


def test_two_views_with_one_name_stay_two():
    assert places((2, "UC-01 A"), (3, "Create View"), (3, "Create View")) == ["UC-01", "UC-01-CREATE", "UC-01-CREATE-2"]
    assert slug("3.2.1 View Details") == "VIEW-DETAILS" and slug("The list of the users view") == "LIST-USERS"


def test_a_heading_that_only_mentions_a_use_case_is_none():
    assert places((2, "Changes to UC-AB-001 in this version"), (2, "UC-AB-002 Users")) == ["", "UC-AB-002"]


def test_jobs_only_in_a_batch_job_document():  # R-U01
    chapters = [(1, "Introduction"), (1, "Reference Data Load"), (2, "Process Flow"), (1, "Revision history")]
    assert places(*chapters, names="BatchJobs_v1.docx") == ["", "JOB-REFERENCE-DATA-LOAD", "JOB-REFERENCE-DATA-LOAD", ""]
    assert places(*chapters, names="Portal.docx") == ["", "", "", ""]


# ---------------------------------------------------------------- reading

def test_every_rule_is_a_criterion_and_the_rest_is_context(office, client):  # R-U02, R-U05
    f = load(client, office).facts("UC-LB-002-UPDATE")
    assert f.criteria == ["Field: Staff ID; Type: Label; Mandatory: -; Rule: Read only",
                          "Field: Full name; Type: Text; Mandatory: Yes; Rule: Maximum 60 characters",
                          "The system shall ask for a confirmation before the changes are saved."]
    assert f.requirement.startswith("UC-LB-002: Staff Management, Update View")
    assert "Actor: Library Admin" in f.requirement and "Pre-condition: The Library Admin is signed in" in f.requirement
    assert [c.id for c in split_criteria(f)] == ["AC1", "AC2", "AC3"]


def test_a_long_view_is_cut_between_tables(office, client):  # R-U04
    facts = load(client, office)
    first, second = facts.lookup("UC-LB-002-CREATE")
    assert (first.id, len(first.criteria), second.id, len(second.criteria)) == ("UC-LB-002-CREATE", 5, "UC-LB-002-CREATE-P2", 2)
    assert second.criteria[0].startswith("Error messages: Code: E101")
    assert "Staff ID" in second.elsewhere and "Staff ID" in build_prompt(second, split_criteria(second))


def test_a_table_with_many_rows_is_cut_and_nothing_is_lost(tmp_path):  # R-U04
    d = docx.Document()
    d.add_heading("UC-01 Form", 2)
    d.add_heading("Create View", 3)
    table(d, FIELDS, *[(str(n), f"Field {n}", "Text", "Yes", "Maximum 10") for n in range(1, 15)])
    d.save(tmp_path / "a.docx")
    chunks = parse_docx(tmp_path / "a.docx")
    assert [sum(c.req_id == r for c in chunks) for r in ("UC-01-CREATE", "UC-01-CREATE-P2", "UC-01-CREATE-P3")] == [6, 6, 2]
    assert len({c.chunk_id for c in chunks}) == 14


def test_cells_that_would_be_lost(tmp_path):
    d = docx.Document()
    d.add_heading("UC-01 Form", 2)
    t = d.add_table(rows=3, cols=3)
    for c, x in zip(t.rows[0].cells, ("Field", "Rule", "Rule")):
        c.text = x
    for c, x in zip(t.rows[1].cells, ("Name", "Mandatory", "Maximum 60")):
        c.text = x
    t.rows[1].cells[2].add_table(1, 1).cell(0, 0).text = "no symbols"
    t.rows[2].cells[0].merge(t.rows[2].cells[2]).text = "Contact details"
    d.save(tmp_path / "a.docx")
    row, title = parse_docx(tmp_path / "a.docx")
    assert row.criterion == "Field: Name; Rule: Mandatory Maximum 60 no symbols"
    assert not title.criterion and "Contact details" in title.context


def test_text_the_reader_cannot_see_is_said(tmp_path):  # R-U07
    d = docx.Document()
    p = d.add_paragraph("Visible. ")
    p._p.append(docx.oxml.parse_xml('<w:ins xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:id="1" w:author="x">'
                                    '<w:r><w:t>new rule</w:t></w:r></w:ins>'))
    d.save(tmp_path / "a.docx")
    assert not_read(tmp_path / "a.docx") == ["8 characters of tracked changes. Accept the changes in Word, save, and load the document again."]


def test_the_report_names_what_became_a_requirement(office):  # R-U07
    text = report(office, parse_docx(office))
    assert "UC-LB-002-DELETE: UC-LB-002: Staff Management, Delete View (1 rules)" in text


def test_batch_jobs(tmp_path, client):
    batch_jobs(tmp_path / "jobs_batch.docx")
    facts = load(client, tmp_path / "jobs_batch.docx")
    assert facts.resolve("all") == ["JOB-OVERDUE-REMINDER-JOB", "JOB-DAILY-LOAN-REPORT"]
    assert facts.facts("JOB-DAILY-LOAN-REPORT").criteria[0] == "Schedule: Item: Start time; Value: 02:30"


# ---------------------------------------------------------------- loading

def test_targets(office, client):  # R-U03
    facts = load(client, office)
    assert facts.resolve("UC-LB-002") == ["UC-LB-002-CREATE", "UC-LB-002-CREATE-P2", "UC-LB-002-UPDATE", "UC-LB-002-DELETE"]
    assert facts.resolve("Staff Management") == facts.resolve("UC-LB-002")
    with pytest.raises(UnknownTarget):
        facts.resolve("UC-LB-999")
    meta = requirement_metadata(facts)
    assert sorted(meta, key=sort_key)[0] == "UC-LB-002-CREATE" and len(meta) == 5


def test_an_id_of_another_document_stops_the_load(office, client, tmp_path):  # R-U07
    load(client, office)
    back_office(tmp_path / "newer.docx")
    with pytest.raises(ValueError, match="already loaded from office.docx"):
        load(client, tmp_path / "newer.docx")
    load(client, office)  # the same document again is fine


def test_open_questions_of_two_documents_keep_their_own_number(client, tmp_path):
    for name, question in (("a", "How long?"), ("b", "How many?")):
        d = docx.Document()
        d.add_paragraph(f"☐ {question}")
        d.save(tmp_path / f"{name}.docx")
    facts = load(client, tmp_path / "a.docx", tmp_path / "b.docx", tmp_path / "a.docx")
    assert {q: cid.split("::")[0] for q, cid in facts.questions.items()} == {"oq01": "a", "oq02": "b"}


def test_a_long_row_is_split_for_search_and_whole_for_agent_1(client, tmp_path):  # R-U08
    d = docx.Document()
    d.add_heading("UC-01 Form", 2)
    long = " ".join(f"w{n}" for n in range(1200))
    table(d, ("Field", "Rule"), ("Name", long))
    d.save(tmp_path / "a.docx")
    facts = load(client, tmp_path / "a.docx")
    assert len(facts.r.ids) == 3 and all(len(t.split()) <= ix.MAX_TOKENS for t in facts.r.texts.values())
    assert facts.facts("UC-01").criteria == [f"Field: Name; Rule: {long}"]


def test_a_long_row_with_its_own_id_still_stops(client, tmp_path):
    d = docx.Document()
    table(d, ("ID", "The system shall"), ("FR-01", "w " * 600))
    d.save(tmp_path / "a.docx")
    with pytest.raises(ValueError, match="tokens"):
        load(client, tmp_path / "a.docx")


def test_folders_and_double_names(tmp_path):
    for f in ("p1/a.docx", "p1/~$a.docx", "p1/sub/b.docx", "p2/a.docx"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_bytes(b"")
    assert [f.name for f in ix.documents([tmp_path / "p1"])] == ["a.docx", "b.docx"]
    with pytest.raises(ValueError, match="same name"):
        ix.documents([tmp_path])


def test_two_documents_with_the_same_chunk_number_are_cited_apart():
    a, b = tell_apart([Hit("a::t05-r03", "", {}, 1.0), Hit("b::t05-r03", "", {}, 0.9)])
    assert (a.local_id, b.local_id) == ("t05-r03", "t05-r03-doc2")


# ---------------------------------------------------------------- pictures

def picture(color):
    out = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(out, "PNG")
    out.seek(0)
    return out


def test_a_picture_belongs_to_its_view_and_to_the_part_next_to_it(office):  # R-U06
    assert [p.ids for p in find_pictures(office)] == [["UC-LB-002-CREATE"], ["UC-LB-002-UPDATE"]]


def test_where_other_pictures_belong(tmp_path):  # R-U06
    d = docx.Document()
    d.add_heading("UC-01 Form", 2)
    d.add_picture(picture("red"))  # under the use case, which has no rule of its own: context for its views
    d.add_heading("Create View", 3)
    d.add_paragraph("The name must be filled in.")
    d.add_picture(picture("blue"))
    d.add_paragraph("Figure 1: Update (UC-01-UPDATE)")
    d.add_heading("Update View", 3)
    d.add_picture(picture("green"))
    d.save(tmp_path / "a.docx")
    red, blue, green = find_pictures(tmp_path / "a.docx")
    assert (red.ids, red.sections) == ([], ["UC-01: Form"])
    assert blue.ids == ["UC-01-UPDATE"] and green.ids == ["UC-01-UPDATE"]  # the view has nothing but its picture
    assert "described by screenshots only" in next(c.text for c in parse_docx(tmp_path / "a.docx") if c.req_id == "UC-01-UPDATE")


def test_text_first_pictures_later(office, tmp_path):
    said = []
    assert update(office, lambda: pytest.fail("no model"), tmp_path / "s", say=said.append, read_new=False) == []
    assert "2 pictures not read yet" in said[0]
    llm = FakeLLMClient(["Save", "NONE", "1 | BUTTON", "Name", "NONE", "1 | FIELD"])
    assert len(update(office, lambda: llm, tmp_path / "s", say=said.append)) == 2
    assert len(update(office, lambda: pytest.fail("no model"), tmp_path / "s", say=said.append, read_new=False)) == 2


def test_an_empty_box_is_no_text():
    assert texts_of("Name\n[text field]\n[empty]\n[unclear]\n[Save]") == ["Name", "[Save]"]


# ---------------------------------------------------------------- Agent 1

def lines(*covers):
    return [{"type": "positive", "covers": c, "condition": f"check {n}", "why": "w", "depends": "none"} for n, c in enumerate(covers)]


def test_more_conditions_for_a_field_table(office, client):  # R-U04
    f = load(client, office).facts("UC-LB-002-CREATE")
    conditions, _, _ = apply_rules(f, split_criteria(f), lines(*["AC1"] * 20), [])
    assert len(conditions) == 15


def test_the_use_case_rules_are_sent_only_for_use_cases(office, client):  # R-U10
    llm = FakeLLMClient(["C | negative | AC1 | an empty Staff ID is refused | it is mandatory | none"])
    facts = load(client, office)
    result = Analyzer(facts, llm, load_rules(), trace_dir=None).analyze_one(facts.facts("UC-LB-002-DELETE"))
    assert result.conditions and "R-U10" in str(llm.calls[0])
    shop = FactsLookup(Retriever(FakeCollection(), embedder=None), {})
    llm = FakeLLMClient(["C | negative | AC1 | zero is refused | w | none"])
    Analyzer(shop, llm, load_rules(), trace_dir=None).analyze_one(shop.facts("FR-24"))
    assert "R-U10" not in str(llm.calls[0])


def test_a_row_added_above_keeps_the_approved_conditions(office, client):  # R-U09
    f = load(client, office).facts("UC-LB-002-UPDATE")
    def analysis(facts, conditions):
        r = RequirementAnalysis(facts=facts, criteria=split_criteria(facts))
        r.conditions, r.open_items, _ = apply_rules(facts, r.criteria, conditions, [])
        return r
    old = section_from(analysis(f, lines("AC1", "AC2", "AC3")), 1, "first")
    # a row on top, the first rule reworded, the others only moved
    now = f.model_copy(update={"criteria": ["Field: Photo", "Field: Staff ID; Rule: hidden", *f.criteria[1:]]})
    result = carry_forward(old, analysis(now, lines("AC1")), 2)
    assert [(c.covers, c.condition) for c in result.conditions] == [("AC3", "check 1"), ("AC4", "check 2"), ("AC1", "check 0")]
    assert any("check 0" in n for n in result.review_notes)  # its rule changed, so it is dropped and said


def test_a_change_in_another_part_does_not_reopen_this_one(office, client):
    f = load(client, office).facts("UC-LB-002-CREATE-P2")
    assert fingerprint(f) == fingerprint(f.model_copy(update={"elsewhere": "other"}))
    assert fingerprint(f) != fingerprint(f.model_copy(update={"criteria": f.criteria[:1]}))


def test_the_review_file_reads_the_new_ids_back(office, client):
    f = load(client, office).facts("UC-LB-002-CREATE-P2")
    s = section_from(RequirementAnalysis(facts=f, criteria=split_criteria(f)), 1, "first")
    assert list(parse(s.raw)) == ["UC-LB-002-CREATE-P2"]


def test_a_question_affects_only_use_cases_of_its_own_document(office, client, tmp_path):
    d = docx.Document()
    d.add_paragraph("☐ Are addresses India only?")
    d.save(tmp_path / "shop.docx")
    facts = load(client, office, tmp_path / "shop.docx")
    assert link_open_questions(facts, FakeLLMClient([]), tmp_path / "links.json") == {"oq01": []}  # no call at all
