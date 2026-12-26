"""Agent 5 (retest and impact) without a model, a browser or the index."""

import pytest
from docx import Document
from openpyxl import Workbook, load_workbook

from retest_agent.bugs import Bug, read_bugs
from retest_agent.data import load_cases, ways_to_run
from retest_agent.impact import Case, Requirement, find, together
from retest_agent.sheet import write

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
    assert wb["Bugs"]["B2"].data_type == "s" and "Skipped" in wb["Bugs"]["I3"].value
    assert wb["Not covered"]["A2"].value == "FR-27"


def test_how_a_case_can_run_comes_from_its_marks(tmp_path):
    from test_execution_agent import excel
    x = excel(tmp_path / "t.xlsx", ("TC-1", "Open", "Shown", "Yes"), ("TC-2", "Open", "Shown", None), ("TC-3", None, None, "Yes"))
    cases, auto = load_cases(x)
    ways = ways_to_run(x, auto, tmp_path, tmp_path / "runs.jsonl")
    assert [c.id for c in cases] == ["TC-1", "TC-2", "TC-3"] and ways["TC-1"].startswith("yes, by the execution")
    assert "Functional_Execution" in ways["TC-2"] and "no steps" in ways["TC-3"]
