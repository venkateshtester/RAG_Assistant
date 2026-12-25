"""Tests for R-A29 (uncovered criterion) and the coverage report. No model."""

from openpyxl import load_workbook

from rag_assistant.review import ReviewSection
from rag_assistant.rules import load_rules
from test_testcase_agent import BLOCKED, DRAFT, GOOD_TC, Fake, approved
from testcase_agent import coverage
from testcase_agent.generate import TestCaseAgent

META = {"FR-23": {"id_type": "FR", "section": "3.5 Cart"}, "FR-24": {"id_type": "FR", "section": "3.5 Cart"},
        "NFR-01": {"id_type": "NFR", "section": "5. NFR"}, "GAP-04": {"id_type": "GAP", "section": "6."}}
GAP_LINE = "C | negative | GAP-04 | quantity 100,000 is rejected | linked gap | oq02"


def test_R_A29_criterion_without_condition_becomes_tester_open_item():
    a = approved([GAP_LINE]).analysis  # only the linked gap is covered; AC1 is not
    [item] = [i for i in a.open_items if i.type == "uncovered criterion"]
    assert item.raised_for == "Tester" and item.text.startswith("AC1 of FR-24 has no test condition")
    assert not [i for i in approved([DRAFT, GAP_LINE]).analysis.open_items if i.type == "uncovered criterion"]


def test_R_A30_linked_gap_row_needs_a_condition():
    a = approved([DRAFT]).analysis  # GAP-04 is an observed defect: it must be tested (G8)
    assert any(i.text.startswith("GAP-04 of FR-24") for i in a.open_items if i.type == "uncovered criterion")


def run_and_build(lines, replies):
    ap = approved(lines)
    result = TestCaseAgent(Fake(replies), load_rules(), trace_dir=None).generate([ap])
    review = {"FR-24": ReviewSection(id="FR-24", reviewed=True, version=2),
              "FR-23": ReviewSection(id="FR-23", reviewed=False)}
    return coverage.build(META, review, [ap], result), result


def test_requirement_levels_and_gap_rows_excluded():
    (reqs, crits), _ = run_and_build([DRAFT], [GOOD_TC])
    by_id = {r.id: r for r in reqs}
    assert list(by_id) == ["FR-23", "FR-24", "NFR-01"]  # GAP rows are not requirements
    assert by_id["FR-24"].status == "Gaps" and by_id["FR-24"].uncovered == ["GAP-04"]
    assert by_id["FR-24"].analysed == "v2"
    assert by_id["FR-23"].status == "Awaiting review"
    assert by_id["NFR-01"].status == "Not analysed"
    assert {c.criterion_id: c.coverage for c in crits} == {"AC1": "Yes", "GAP-04": "No"}


def test_blocked_only_is_waiting_and_uncovered_is_a_gap():
    (reqs, crits), _ = run_and_build([BLOCKED], [])
    fr24 = next(r for r in reqs if r.id == "FR-24")
    assert (fr24.status, fr24.waiting) == ("Gaps", 1)  # AC1 waiting, GAP-04 not covered
    (reqs, _), _ = run_and_build([GAP_LINE], [])
    fr24 = next(r for r in reqs if r.id == "FR-24")
    assert (fr24.status, fr24.uncovered) == ("Gaps", ["AC1"])


def test_excel_has_three_sheets_and_names_the_gaps(tmp_path):
    (reqs, crits), result = run_and_build([GAP_LINE], [])
    path = tmp_path / "coverage.xlsx"
    coverage.write(path, reqs, crits, result, {"Run": "test"})
    wb = load_workbook(path)
    assert wb.sheetnames == ["Summary", "Requirements", "Criteria"]
    summary = {r[0]: r[1] for r in wb["Summary"].iter_rows(values_only=True) if r[0]}
    assert summary["  NOT covered"].startswith("1: FR-24 AC1")
    assert summary["Not analysed yet"] == "NFR-01"
