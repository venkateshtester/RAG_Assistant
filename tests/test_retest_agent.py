"""Agent 5 (retest and impact) without a model, a browser or the index."""

import pytest
from docx import Document
from openpyxl import Workbook, load_workbook

from retest_agent.bugs import Bug, read_bugs
from retest_agent.data import load_cases, ways_to_run
from retest_agent.impact import Case, Requirement, find, together
from retest_agent.run import Result, after_script, bug_result
from retest_agent.sheet import Selection, is_selection, write

CASES = [Case("TC-FR24-01", "Max quantity", "FR-24", "Cart"), Case("TC-FR24-02", "Quantity 0", "FR-24", "Cart", ("BUG-7",)),
         Case("TC-FR25-01", "Remove", "FR-25", "Cart"), Case("TC-FR31-01", "Review details", "FR-31", "Checkout and order"),
         Case("TC-FR01-01", "Sign in", "FR-01", "Sign-in and session")]
REQS = {r.id: r for r in [
    Requirement("FR-24", "limit quantity", "3.5 Cart", ("GAP-04",)), Requirement("FR-25", "remove", "3.5 Cart"),
    Requirement("FR-27", "keep the cart", "3.5 Cart"), Requirement("GAP-04", "100,000 accepted", "6. Gaps", ("FR-24",)),
    Requirement("FR-31", "show details", "3.6 Checkout and order", ("GAP-03",)),
    Requirement("FR-33", "no checkout without a cart", "3.6 Checkout and order", ("GAP-03",)),
    Requirement("GAP-03", "undefined", "6. Gaps", ("FR-31", "FR-33")), Requirement("FR-01", "sign in", "3.1 Sign-in and session")]}


def chosen(bug):
    i = find(bug, CASES, REQS)
    return i, {c.case.id: (c.level, c.own) for c in i.choices}


def test_a_named_test_case_is_the_retest_and_the_others_follow_by_level():
    i, got = chosen(Bug("BUG-1", "Too many accepted", case="TC-FR24-01"))
    assert got == {"TC-FR24-01": (1, True), "TC-FR24-02": (1, False), "TC-FR25-01": (3, False)}
    assert i.requirements == ["FR-24"] and i.uncovered == {"FR-27": "same module, Cart"} and not i.notes


def test_the_defect_id_in_the_excel_finds_the_test_case():
    _, got = chosen(Bug("bug-7", "Zero accepted"))
    assert got["TC-FR24-02"] == (1, True)


def test_a_link_through_a_gap_is_level_2_and_a_bug_without_its_own_case_says_so():
    i, got = chosen(Bug("BUG-2", "Checkout opens without a cart, see FR-33"))
    assert got["TC-FR31-01"] == (2, False) and "through GAP-03" in next(c.why for c in i.choices if c.case.id == "TC-FR31-01")
    assert any("cannot be proven" in n for n in i.notes) and i.uncovered["FR-33"] == "the bug's own requirement"
    assert got["TC-FR25-01"] == (3, False)  # the text says "cart"


def test_a_bug_without_any_id_is_not_matched_and_gets_level_3_only():
    i, got = chosen(Bug("BUG-3", "The number is wrong", module="Cart"))
    assert not i.matched and {level for level, _ in got.values()} == {3} and "does not say which" in i.notes[-1]
    i, got = chosen(Bug("BUG-4", "Something is slow"))
    assert not got and "nothing was selected" in i.notes[-1]


def test_an_unknown_id_is_reported_and_never_ignored():
    i, _ = chosen(Bug("BUG-5", "x", case="TC-FR99-01", requirement="FR-99"))
    assert i.notes[:2] == ["TC-FR99-01 is not in the Excel", "FR-99 is not in the requirements"] and not i.matched


def test_a_case_of_two_bugs_is_listed_once_at_its_lowest_level_with_both_reasons():
    s = together([chosen(Bug("BUG-1", case="TC-FR25-01"))[0], chosen(Bug("BUG-2", case="TC-FR24-01"))[0]])
    one = next(x for x in s if x.case.id == "TC-FR24-01")
    assert (one.level, one.own, one.bugs, len(one.why)) == (1, True, ["BUG-1", "BUG-2"], 2)
    assert len({x.case.id for x in s}) == len(s) and [x.level for x in s] == sorted(x.level for x in s)


# ---- the client's list ------------------------------------------------------------------------------------

def test_a_table_is_read_below_its_title_from_excel_csv_and_word(tmp_path):
    rows = [["Release 1.4", None, None], ["Defect ID", "Summary", "Test Case"], ["BUG-1", "Wrong  total", "TC-FR24-01"], [None, None, None]]
    wb = Workbook()
    for r in rows:
        wb.active.append(r)
    wb.save(tmp_path / "b.xlsx")
    (tmp_path / "b.csv").write_text("Defect ID;Summary;Test Case\nBUG-1;Wrong  total;TC-FR24-01\n")
    doc = Document()
    t = doc.add_table(rows=2, cols=3)
    for r, row in enumerate(rows[1:3]):
        for c, v in enumerate(row):
            t.cell(r, c).text = v
    doc.save(tmp_path / "b.docx")
    for name in ("b.xlsx", "b.csv", "b.docx"):
        [b] = read_bugs(tmp_path / name)
        assert (b.id, b.text, b.case) == ("BUG-1", "Wrong total", "TC-FR24-01")


def test_release_notes_give_one_bug_per_line_and_requirement_ids_are_not_bugs(tmp_path):
    f = tmp_path / "notes.md"
    f.write_text("# Release\n- SHOP-12 Cart total fixed (FR-24)\n  also for two items\n- New look for FR-25\n- #45 Login message\n")
    assert [(b.id, b.text[-9:]) for b in read_bugs(f)] == [("SHOP-12", "two items"), ("#45", "n message")]


def test_open_bugs_are_not_fixed_and_doubles_are_joined(tmp_path):
    f = tmp_path / "b.csv"
    f.write_text("Bug ID,Description,Status\nB-1,one,Fixed\nB-2,two,Reopened\nB-3,three,Not fixed\nB-1,more,Fixed\nB-4,four,\n")
    bugs = read_bugs(f)
    assert [(b.id, b.fixed) for b in bugs] == [("B-1", True), ("B-2", False), ("B-3", False), ("B-4", True)]
    assert bugs[0].text == "one; more" and "more than once" in bugs[0].notes[0]


@pytest.mark.parametrize("name, content, says", [("a.pdf", "x", "use .xlsx"), ("a.csv", "Name,Age\nA,3\n", "No bugs found"), ("a.txt", "All good", "No bugs found")])
def test_a_list_that_cannot_be_read_says_what_is_needed(tmp_path, name, content, says):
    (tmp_path / name).write_text(content)
    with pytest.raises(ValueError, match=says):
        read_bugs(tmp_path / name)


# ---- the sheet ----------------------------------------------------------------------------------------------

def test_levels_1_and_2_get_yes_and_level_3_waits_and_client_text_is_no_formula(tmp_path):
    impacts = [find(Bug("BUG-1", "=1+1", case="TC-FR24-01"), CASES, REQS)]
    path = write(tmp_path / "r.xlsx", impacts, [Bug("BUG-9", status="Open")], together(impacts), lambda i: "yes", lambda i: "", lambda r: "text")
    wb = load_workbook(path)
    assert [(r[0], r[3], r[8]) for r in wb["Test cases"].iter_rows(min_row=2, values_only=True)] == [
        ("TC-FR24-01", "1 Direct (retest)", "Yes"), ("TC-FR24-02", "1 Direct", "Yes"), ("TC-FR25-01", "3 Same module", None)]
    assert wb["Bugs"]["B2"].data_type == "s" and "Skipped" in wb["Bugs"]["L3"].value
    assert wb["Not covered"]["A2"].value == "FR-27"


def test_how_a_case_can_run_comes_from_its_marks(tmp_path):
    from test_execution_agent import excel
    x = excel(tmp_path / "t.xlsx", ("TC-1", "Open", "Shown", "Yes"), ("TC-2", "Open", "Shown", None), ("TC-3", None, None, "Yes"))
    cases, auto = load_cases(x)
    ways = ways_to_run(x, auto, tmp_path, tmp_path / "runs.jsonl")
    assert [c.id for c in cases] == ["TC-1", "TC-2", "TC-3"] and ways["TC-1"].startswith("yes, by the execution")
    assert "Functional_Execution" in ways["TC-2"] and "no steps" in ways["TC-3"]


def test_an_accepted_pass_settles_the_doubt_about_a_test_case(monkeypatch, tmp_path):
    from types import SimpleNamespace as S

    from retest_agent import data
    monkeypatch.setattr(data, "not_passed", lambda x: {"TC-2": "nobody reviewed it"})
    auto = {i: S(id=i, status=st, requirement_id="FR-1") for i, st in (("TC-1", "Needs clarification"), ("TC-2", "Needs clarification"), ("TC-3", "Draft"))}
    assert list(data.doubts(tmp_path / "x.xlsx", auto)) == ["TC-2"]


# ---- running the selection (build step 2) ----------------------------------------------------------------------------

P, F, W, N = "Pass", "Fail", "Pending Result Verification", "Not run"


@pytest.mark.parametrize("own, results, doubt, gives", [
    (["A"], {"A": P}, {}, "Retest passed"),
    (["A"], {"A": F}, {}, "Still failing"),
    (["A", "B"], {"A": P, "B": F}, {}, "Still failing"),
    (["A", "B"], {"A": P, "B": W}, {}, "Not proven"),
    (["A", "B"], {"A": P}, {}, "Not proven"),  # B was not run
    (["A"], {"A": N}, {}, "Not proven"),
    ([], {"X": P}, {}, "Not proven"),  # only related test cases passed
    (["A"], {"A": P}, {"A": "100,000 or 10?"}, "Not proven"),  # a wrong test case passes while the bug is still there
    (["A"], {"A": F}, {"A": "100,000 or 10?"}, "Not proven"),  # ... and fails when the bug is fixed
    (["A"], {"A": P}, {"X": "not this one"}, "Retest passed"),
])
def test_only_a_sure_pass_of_all_its_own_test_cases_proves_a_fix(own, results, doubt, gives):
    assert bug_result(own, {i: Result(s, "why") for i, s in results.items()}, doubt).status == gives


@pytest.mark.parametrize("seen, gives", [(None, W), (Result(P), W), (Result(W, "?"), W), (Result(F, "no"), F), (Result(N, "net"), N)])
def test_a_failed_script_is_a_fail_only_when_agent_3_sees_it_too(seen, gives):
    r = after_script("Timeout", seen)
    assert r.status == gives and "Timeout" in r.why


@pytest.fixture
def job(tmp_path, monkeypatch):
    """A selection of four test cases: 01 has a script and is marked, 02 has a script only, 03 is marked, 04 is neither."""
    from execution_agent.verdict import CaseResult
    from retest_agent import run as module
    x = tmp_path / "t.xlsx"
    x.touch()
    cases = [Case(f"TC-0{n}", "t", "FR-24", "Cart") for n in range(1, 5)]
    impacts = [find(Bug("BUG-1", "a", case="TC-01"), cases, REQS), find(Bug("BUG-2", "b", case="TC-03"), cases, REQS), find(Bug("BUG-3", "c"), cases, REQS)]
    path = write(tmp_path / "r.xlsx", impacts, [Bug("BUG-9", status="Open")], together(impacts), lambda i: "", lambda i: "", lambda r: "", x)
    from types import SimpleNamespace as S
    calls, script_errors, agent, address = [], {}, {}, ["https://sit.test"]

    def run_cases(xlsx, llm, only, **_):
        calls.append(("agent", sorted(only)))
        return [CaseResult(S(id=i), agent.get(i, P), "seen by the agent") for i in sorted(only) if agent.get(i) != "stopped"], [], tmp_path

    def run_script(script, case, root):
        calls.append(("script", case))
        return script_errors.get(case, "")
    monkeypatch.setattr(module, "load_cases", lambda x: (cases, {c.id: c for c in cases}))
    monkeypatch.setattr(module, "ways_to_run", lambda *a: {"TC-01": module.SCRIPT, "TC-02": module.SCRIPT, "TC-03": "yes, by the execution agent (Agent 3)", "TC-04": "no: mark every step"})
    monkeypatch.setattr(module, "read_marked", lambda x: [S(case=S(id="TC-01"), problem=""), S(case=S(id="TC-03"), problem="")])
    monkeypatch.setattr(module, "doubts", lambda *a: {})
    monkeypatch.setattr(module, "make_client", lambda: S(model="fake"))
    monkeypatch.setattr(module, "save_report", lambda *a: tmp_path / "report.md")
    monkeypatch.setattr(module, "feature_path", lambda root, c: tmp_path / "f")
    monkeypatch.setattr(module, "HISTORY", tmp_path / "history.jsonl")
    monkeypatch.setattr(module.TestData, "load", lambda root: S(mask=lambda t: t.replace("secret", "***")))
    monkeypatch.setattr(module.Site, "load", lambda root: module.Site(address[0], {}, "sit"))
    monkeypatch.setattr(module.scripts, "run_script", run_script)
    monkeypatch.setattr(module.execution, "run_cases", run_cases)
    return S(run=lambda **k: module.run(path, **k), path=path, calls=calls, script_errors=script_errors, agent=agent, tmp=tmp_path, address=address)


def sheet(path, name, column):
    rows = list(load_workbook(path)[name].iter_rows(values_only=True))
    return {r[0]: r[rows[0].index(column)] for r in rows[1:]}


def test_scripts_run_first_and_agent_3_takes_the_rest(job):
    assert job.run() == 1  # TC-04 could not run
    assert job.calls == [("script", "TC-01"), ("script", "TC-02"), ("agent", ["TC-03"])]
    assert sheet(job.path, "Test cases", "Result") == {"TC-01": P, "TC-02": P, "TC-03": P, "TC-04": N}
    assert sheet(job.path, "Bugs", "Retest result") == {"BUG-1": "Retest passed", "BUG-2": "Retest passed", "BUG-3": "Not proven", "BUG-9": None}


def test_a_failure_elsewhere_is_a_side_effect_and_not_the_bugs_result(job):
    job.script_errors.update({"TC-01": "expect(secret) failed", "TC-02": "expect() failed"})
    job.agent["TC-01"] = F
    job.run()
    assert sheet(job.path, "Test cases", "Result") == {"TC-01": F, "TC-02": W, "TC-03": P, "TC-04": N}
    assert sheet(job.path, "Bugs", "Retest result")["BUG-1"] == "Still failing"
    assert "secret" not in sheet(job.path, "Bugs", "Why")["BUG-1"]
    assert sheet(job.path, "Bugs", "Possible side effects")["BUG-2"] is None  # TC-01 belongs to BUG-1, TC-02 is not sure


def test_a_related_case_that_fails_is_listed_for_its_bug(job):
    wb = load_workbook(job.path)
    for row in wb["Bugs"].iter_rows():
        for c in row:
            if c.value == "TC-03":
                c.value = "none"
    wb.save(job.path)
    job.agent["TC-03"] = F
    job.run()
    assert sheet(job.path, "Bugs", "Retest result") == {"BUG-1": "Retest passed", "BUG-2": "Not proven", "BUG-3": "Not proven", "BUG-9": None}
    assert "TC-03" in sheet(job.path, "Bugs", "Possible side effects")["BUG-1"] or "TC-03" in sheet(job.path, "Bugs", "Possible side effects")["BUG-2"]


def test_only_yes_runs_and_a_second_run_takes_what_has_no_result_yet(job):
    wb = load_workbook(job.path)
    ws = wb["Test cases"]
    for r in range(2, 6):
        ws.cell(r, 9).value = {"TC-01": "Yes", "TC-02": None, "TC-03": "No", "TC-04": "No"}[ws.cell(r, 1).value]
    wb.save(job.path)
    assert job.run() == 0 and job.calls == [("script", "TC-01")]
    assert sheet(job.path, "Bugs", "Retest result") == {"BUG-1": "Retest passed", "BUG-2": "Not proven", "BUG-3": "Not proven", "BUG-9": None}
    wb = load_workbook(job.path)
    for r in range(2, 6):
        wb["Test cases"].cell(r, 9).value = "Yes" if wb["Test cases"].cell(r, 1).value in ("TC-01", "TC-02") else "No"
    wb.save(job.path)
    job.calls.clear()
    job.run()
    assert job.calls == [("script", "TC-02")] and sheet(job.path, "Bugs", "Retest result")["BUG-1"] == "Retest passed"
    job.run(again=True)
    assert job.calls[1:] == [("script", "TC-01"), ("script", "TC-02")]


def test_a_case_agent_3_did_not_reach_is_not_run(job):
    job.agent["TC-03"] = "stopped"
    job.run()
    assert sheet(job.path, "Test cases", "Result")["TC-03"] == N and sheet(job.path, "Bugs", "Retest result")["BUG-2"] == "Not proven"


def test_a_file_open_in_excel_and_another_excel_are_refused(job):
    (job.tmp / "~$r.xlsx").touch()
    with pytest.raises(ValueError, match="open in Excel"):
        job.run()
    Workbook().save(job.tmp / "b.xlsx")
    assert is_selection(job.path) and not is_selection(job.tmp / "b.xlsx") and not is_selection(job.tmp / "none.md")
    with pytest.raises(ValueError, match="not a complete selection"):
        Selection(job.tmp / "b.xlsx")


def test_a_crash_while_saving_leaves_the_excel_whole(job, monkeypatch):
    before = job.path.read_bytes()
    sel = Selection(job.path)

    def crash(path):
        path.write_bytes(b"half")
        raise OSError("disk full")
    monkeypatch.setattr(sel.wb, "save", crash)
    with pytest.raises(OSError):
        sel.save()
    assert job.path.read_bytes() == before


def test_a_selection_never_mixes_two_environments(job):
    job.run()
    assert Selection(job.path).site == "https://sit.test"
    job.calls.clear()
    job.address[0] = "https://uat.test"
    with pytest.raises(ValueError, match="already has results from https://sit.test"):
        job.run(again=True)
    assert job.calls == []


def test_results_of_an_unknown_environment_are_not_mixed_either(job):
    sel = Selection(job.path)  # as written before the environment was noted
    sel.put(sel.cases["TC-01"], {"Result": "Pass"})
    sel.save()
    with pytest.raises(ValueError, match="did not note its environment"):
        job.run()
