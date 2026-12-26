"""testcase_agent update: answers in the Excel -> updated test cases in the same Excel. No model."""

from openpyxl import load_workbook

from rag_assistant.analysis import OpenItem
from rag_assistant.review import ReviewFile, parse
from testcase_agent import feedback
from testcase_agent.export import update_excel, update_json, write_excel, write_json
from testcase_agent.generate import GenerationResult, Step, TestCase
from testcase_agent.update import approve_after_answers, lock_file, out_of_date, resolved_requirements


def case(req, n, condition, steps=1, version=1):
    return TestCase(id=f"TC-{req.replace('-', '')}-{n:02d}", requirement_id=req, condition_id=f"{req}-C{n}", covers="AC1", covers_text="x",
                    type="positive", why="why", condition_text=condition, title=f"Verify {condition}",
                    steps=[Step(no=i + 1, source="FSD", action=f"do {i}", expected=f"see {i}") for i in range(steps)],
                    version=version)


def first_rows(ws):
    """Test case ID -> its first row as {header: value}."""
    header = [" ".join(str(c.value or "").split()).lower() for c in ws[1]]
    rows = [dict(zip(header, (c.value for c in r))) for r in ws.iter_rows(min_row=2)]
    return {r["test case no"]: r for r in rows if r["test case no"]}, rows


def sheet(tmp_path):
    """An Excel with FR-01 (2 steps), FR-24 (1 step), FR-26 (1 step) and two Open items."""
    items = [OpenItem(id="OI-aaaaa", requirement_id="FR-24, GAP-04", type="open question", raised_for="PO",
                      text="What is the maximum quantity per item?", condition_id="FR-24-C1"),
             OpenItem(id="FR-24-OI-bbbbb", requirement_id="FR-24", type="clarification", raised_for="Tester",
                      text="old doubt")]
    r = GenerationResult(test_cases=[case("FR-01", 1, "sign in", steps=2), case("FR-24", 1, "quantity 1"),
                                     case("FR-26", 1, "remove item")], open_items=items)
    xlsx = tmp_path / "tc.xlsx"
    write_excel(r, xlsx)
    write_json(r, xlsx.with_suffix(".json"))
    return xlsx


def test_update_replaces_only_the_updated_requirements_rows_and_keeps_the_teams_work(tmp_path):
    xlsx = sheet(tmp_path)
    wb = load_workbook(xlsx)
    ws = wb.worksheets[0]
    cases, _ = first_rows(ws)
    review_col = [c.value for c in ws[1]].index("Review") + 1
    tester_col = [c.value for c in ws[1]].index("Tester") + 1
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, 5).value in ("TC-FR01-01", "TC-FR24-01"):
            ws.cell(r, review_col, "Accepted")
            ws.cell(r, tester_col, "Ravi")
    oi = wb["Open items"]
    oi.cell(2, 7, "Resolved")
    oi.cell(2, 8, "10")
    wb.save(xlsx)

    new = GenerationResult(test_cases=[case("FR-24", 1, "quantity 1", version=2), case("FR-24", 2, "quantity 10", 3, 2)],
                           open_items=[OpenItem(id="OI-aaaaa", requirement_id="FR-24, GAP-04", type="open question",
                                                raised_for="PO", text="What is the maximum quantity per item?")])
    counts = update_excel(new, xlsx, {"FR-24"})

    ws = load_workbook(xlsx).worksheets[0]
    cases, rows = first_rows(ws)
    assert list(cases) == ["TC-FR01-01", "TC-FR24-01", "TC-FR24-02", "TC-FR26-01"]  # same place, same order
    assert cases["TC-FR01-01"]["tester"] == "Ravi" and cases["TC-FR01-01"]["review"] == "Accepted"  # untouched
    assert cases["TC-FR24-01"]["review"] == "Accepted"  # same ID and condition: review kept
    assert cases["TC-FR24-02"]["review"] is None and cases["TC-FR24-02"]["version"] == 2
    assert [r["no."] for r in rows] == list(range(1, len(rows) + 1))
    assert counts["rows removed"] == 1 and counts["rows written"] == 4
    oi = {r[0]: r for r in load_workbook(xlsx)["Open items"].iter_rows(min_row=2, values_only=True)}
    assert oi["OI-aaaaa"][6:8] == ("Resolved", "10")  # people's columns stay theirs
    assert "FR-24-OI-bbbbb" not in oi  # an Open doubt the new run no longer raises is removed


def test_update_json_follows_the_excel(tmp_path):
    xlsx = sheet(tmp_path)
    update_json(GenerationResult(test_cases=[case("FR-24", 5, "quantity 10")]), xlsx.with_suffix(".json"), {"FR-24"})
    import json
    ids = [tc["id"] for tc in json.loads(xlsx.with_suffix(".json").read_text())["test_cases"]]
    assert ids == ["TC-FR01-01", "TC-FR26-01", "TC-FR24-05"]


def test_only_resolved_answers_count(tmp_path):
    xlsx = sheet(tmp_path)
    wb = load_workbook(xlsx)
    oi = wb["Open items"]
    oi.cell(2, 8, "10")  # answered but still Open
    oi.cell(3, 7, "Resolved")
    oi.cell(3, 8, "it is fine")
    wb.save(xlsx)
    assert resolved_requirements(xlsx) == {"FR-24"}  # GAP-04 comes with its requirement
    lines = feedback.import_answers(xlsx, "Asha", "PO", notes_path=tmp_path / "notes.jsonl", resolved_only=True)
    assert any("OI-aaaaa: has an answer but Status is Open; not used until Resolved" in x for x in lines)
    assert any(x.startswith("FR-24-OI-bbbbb ->") for x in lines)


SECTION = """## FR-24
reviewed: {reviewed}
version: {version}
fingerprint: abc
rules: r
changed: x
C | positive | AC1 | a quantity of 1 is accepted | lower limit | none
{extra}comment:
"""


def review_file(tmp_path, text):
    path = tmp_path / "review.md"
    path.write_text("# header\n\n" + text)
    return ReviewFile(path)


def test_previously_approved_requirement_is_approved_again_by_update(tmp_path):
    old = parse(SECTION.format(reviewed="yes", version=3, extra=""))
    review = review_file(tmp_path, SECTION.format(reviewed="no", version=4, extra=""))
    approved, held = approve_after_answers(review, old, ["FR-24"], "Asha", "PO", "2026-12-25")
    assert approved == ["FR-24"] and held == []
    review.save()
    s = ReviewFile(review.path).sections["FR-24"]
    assert s.reviewed and any("approved by update (Asha, PO, 2026-12-25)" in c for c in s.comments)
    assert s.lines == ["C | positive | AC1 | a quantity of 1 is accepted | lower limit | none"]


def test_new_conflict_or_never_approved_waits_for_a_person(tmp_path):
    old = parse(SECTION.format(reviewed="yes", version=3, extra=""))
    conflict = "CONFLICT | the answer 100 contradicts CR-02 (1 to 10)\n"
    review = review_file(tmp_path, SECTION.format(reviewed="no", version=4, extra=conflict))
    approved, [held] = approve_after_answers(review, old, ["FR-24"], "Asha", "PO", "2026-12-25")
    assert approved == [] and "conflicts" in held and "100 contradicts CR-02" in held
    assert not review.sections["FR-24"].reviewed

    never = parse(SECTION.format(reviewed="no", version=1, extra=""))
    review = review_file(tmp_path, SECTION.format(reviewed="no", version=2, extra=""))
    approved, [held] = approve_after_answers(review, never, ["FR-24"], "Asha", "PO", "2026-12-25")
    assert approved == [] and "not approved before" in held


def test_sheet_older_than_the_approved_analysis_is_out_of_date(tmp_path):
    xlsx = sheet(tmp_path)  # every case is version 1
    review = review_file(tmp_path, SECTION.format(reviewed="yes", version=2, extra="")
                         + SECTION.format(reviewed="yes", version=1, extra="").replace("FR-24", "FR-26"))
    assert out_of_date(xlsx, review) == {"FR-24"}


def test_open_excel_is_detected(tmp_path):
    xlsx = sheet(tmp_path)
    assert lock_file(xlsx).name == "~$tc.xlsx"


def test_reviewer_edit_after_the_sheet_was_written_makes_it_out_of_date(tmp_path):
    import json
    from rag_assistant.review import review_hash
    xlsx = sheet(tmp_path)
    review = review_file(tmp_path, SECTION.format(reviewed="yes", version=1, extra=""))
    js = xlsx.with_suffix(".json")
    data = json.loads(js.read_text())
    data["review_hashes"] = {"FR-24": review_hash(review.sections["FR-24"])}
    js.write_text(json.dumps(data))
    assert out_of_date(xlsx, review) == set()
    edited = review_file(tmp_path, SECTION.format(reviewed="yes", version=1,
                                                  extra="C | negative | AC1 | a quantity of 10.1 is rejected | none\n"))
    assert out_of_date(xlsx, edited) == {"FR-24"}


def test_items_answered_in_the_review_file_are_resolved_in_open_items(tmp_path):
    from testcase_agent.update import apply_review_answers
    review = review_file(tmp_path, """## FR-24 (v4)
reviewed: yes
C1 | positive | GAP-04 | a quantity of 100,000 is accepted | none

GAP: the error message is not specified
answer: cart cannot hold that many
CONFLICT: The limit is 1 to 10, but GAP-04 suggests 100,000 might be accepted.
answer: accept 100,000
IDEA: a quantity of 10.1 is rejected
answer:

comment:
""")
    items = [OpenItem(id="FR-24-OI-1", requirement_id="FR-24", type="knowledge gap", raised_for="PO",
                      text="the error message is not specified"),
             OpenItem(id="FR-24-OI-2", requirement_id="FR-24", type="conflict", raised_for="PO",
                      text="The limit is 1 to 10, but GAP-04 suggests 100,000 might be accepted."),
             OpenItem(id="FR-24-OI-3", requirement_id="FR-24", type="suggestion", raised_for="Tester",
                      text="a quantity of 10.1 is rejected")]
    assert apply_review_answers(items, review, tmp_path / "register.jsonl") == 2
    assert [(i.status, i.answer) for i in items] == [
        ("Resolved", "cart cannot hold that many (review file, FR-24)"),
        ("Resolved", "accept 100,000 (review file, FR-24)"),
        ("Open", "")]  # no answer: still asked


def test_resolved_item_is_written_into_an_existing_open_items_row(tmp_path):
    xlsx = sheet(tmp_path)
    item = OpenItem(id="FR-24-OI-bbbbb", requirement_id="FR-24", type="clarification", raised_for="Tester",
                    text="old doubt", status="Resolved", answer="settled (review file, FR-24)")
    update_excel(GenerationResult(open_items=[item]), xlsx, {"FR-24"})
    oi = {r[0]: r for r in load_workbook(xlsx)["Open items"].iter_rows(min_row=2, values_only=True)}
    assert oi["FR-24-OI-bbbbb"][6:8] == ("Resolved", "settled (review file, FR-24)")


def test_coverage_report_is_the_one_written_with_the_excel(tmp_path):
    from testcase_agent.update import coverage_path
    assert coverage_path(tmp_path / "testcases-2026-12-25-1328.xlsx").name == "coverage-2026-12-25-1328.xlsx"
    assert coverage_path(tmp_path / "mine.xlsx").name == "coverage-mine.xlsx"


def test_update_keeps_the_automation_mark_only_while_the_steps_are_the_same(tmp_path):
    from copy import deepcopy

    from testcase_agent.export import norm
    from testcase_agent.generate import GenerationResult, Step, TestCase
    tc = TestCase.model_construct(**{f: v for f, v in {
        "id": "TC-FR24-01", "requirement_id": "FR-24", "condition_text": "c", "title": "t", "section": "3.5 Cart",
        "priority": "Must", "preconditions": [], "type": "positive", "covers": "AC1", "covers_text": "x", "why": "w",
        "basis_status": "Observed", "status": "Draft", "version": 1, "notes": [],
        "steps": [Step(no=1, action="Open", expected="Shown", source="FSD")]}.items()})
    result = GenerationResult.model_construct(test_cases=[tc], open_items=[])
    x = tmp_path / "t.xlsx"
    write_excel(result, x)

    def mark(value=None):
        wb = load_workbook(x)
        ws = wb.worksheets[0]
        c = ws.cell(2, [norm(h.value) for h in ws[1]].index("automation") + 1)
        if value:
            c.value = value
            wb.save(x)
        return c.value
    mark("Yes")
    update_excel(result, x, {"FR-24"})
    assert mark() == "Yes"
    changed = deepcopy(result)
    changed.test_cases[0].steps[0].action = "Open the cart"
    update_excel(changed, x, {"FR-24"})
    assert mark() is None


def test_a_stop_in_the_middle_keeps_the_approvals_of_what_was_finished(tmp_path, monkeypatch):
    """Otherwise the next run finds them analysed but not approved, and does not know they were approved before."""
    from types import SimpleNamespace

    import pytest

    from rag_assistant.llm import RunStopped
    from testcase_agent import update
    xlsx, seen, saved = sheet(tmp_path), [], []
    facts = SimpleNamespace(r=SimpleNamespace(by_req={"FR-24": 0, "FR-26": 1}), questions={})

    def analysis(analyzer, target, review, progress):
        progress("[1/2] FR-24: changed, analysed -> v2, reviewed: no (1 conditions, 0 open items)")
        raise RunStopped("limit")
    monkeypatch.setattr(update, "run_analysis", analysis)
    monkeypatch.setattr(update, "resolved_requirements", lambda x: {"FR-24", "FR-26"})
    monkeypatch.setattr(update, "import_review_answers", lambda *a, **k: [])
    monkeypatch.setattr(update, "approve_after_answers", lambda review, before, analysed, *a: seen.append(analysed) or ([], []))
    review = SimpleNamespace(sections={}, save=lambda: saved.append(1))
    monkeypatch.setattr(update, "out_of_date", lambda x, r: set())
    before = xlsx.read_bytes()
    with pytest.raises(RunStopped):
        update.run_update(xlsx, "Asha", "PO", build_facts=lambda: facts, make_analyzer=lambda f: None, make_agent=None,
                          review=review, notes_path=tmp_path / "n", register_path=tmp_path / "r", feedback_file=tmp_path / "f",
                          decisions_file=tmp_path / "d", history=tmp_path / "h", say=lambda _: None)
    assert seen == [["FR-24"]] and saved and xlsx.read_bytes() == before


def test_functional_execution_comes_from_the_template_and_its_marks_survive_an_update(tmp_path):
    from testcase_agent.export import AUTOMATION_CHOICES
    xlsx = tmp_path / "tc.xlsx"
    old = GenerationResult(test_cases=[case("FR-01", 1, "sign in", steps=2), case("FR-24", 1, "quantity 1", steps=2),
                                       case("FR-26", 1, "blocked", steps=0)])
    write_excel(old, xlsx)

    def column():
        ws = load_workbook(xlsx).worksheets[0]
        return [c.value for c in ws[1]].index("Functional_Execution") + 1

    def marks():
        ws = load_workbook(xlsx).worksheets[0]
        return [ws.cell(r, column()).value for r in range(2, ws.max_row + 1)]

    def listed():
        ws = load_workbook(xlsx).worksheets[0]
        lists = [dv for dv in ws.data_validations.dataValidation if dv.formula1 == AUTOMATION_CHOICES]
        return [any(ws.cell(r, column()).coordinate in dv for dv in lists) for r in range(2, ws.max_row + 1)]
    assert marks() == [None] * 5  # a person's decision: the agent never fills it
    assert listed() == [True] * 4 + [False]  # every step, not the case without steps

    wb = load_workbook(xlsx)
    for r in range(2, 6):
        wb.worksheets[0].cell(r, column(), "Yes")
    wb.save(xlsx)
    update_excel(GenerationResult(test_cases=[case("FR-24", 1, "quantity 1", steps=2, version=2)]), xlsx, {"FR-24"})
    assert marks() == ["Yes"] * 4 + [None] and listed() == [True] * 4 + [False]
    update_excel(GenerationResult(test_cases=[case("FR-24", 1, "quantity 1", steps=3, version=3)]), xlsx, {"FR-24"})
    assert marks() == ["Yes"] * 2 + [None] * 4  # changed steps need a new Yes
