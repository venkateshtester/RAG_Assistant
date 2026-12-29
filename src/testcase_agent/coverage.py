"""Test coverage report: a separate Excel file written after every `generate` (owner, 2026-12-25).

Plain code, no LLM. It answers two coverage questions with certainty:
  Level 1, requirements: is every FR, BR and NFR of the FSD analysed, reviewed and tested?
  Level 2, criteria: does every acceptance criterion of a requirement in this run have a test case?
Level 3 (are the right test ideas inside a criterion found?) needs a person: the reviewer and
the golden set (evals/testcase_golden.md). The Summary sheet says so.

Sheets: Summary, Requirements (one row per requirement), Criteria (one row per criterion).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from rag_assistant.analysis import requires_coverage
from rag_assistant.ids import is_id
from rag_assistant.requirements import REQUIREMENT_TYPES  # FR, BR, NFR, CR-added: what "all" covers
from rag_assistant.review import Approved, ReviewSection
from testcase_agent.generate import GenerationResult, item_requirements

GREEN, AMBER, RED = (PatternFill("solid", fgColor=c) for c in ("C6EFCE", "FFEB9C", "FFC7CE"))
HEADER_FILL = PatternFill("solid", fgColor="D9E1F2")


@dataclass
class CriterionRow:
    requirement_id: str
    criterion_id: str
    source: str
    text: str
    conditions: list[str] = field(default_factory=list)
    test_cases: list[str] = field(default_factory=list)
    coverage: str = "No"  # "Yes" | "Waiting" | "No" | "Context"


@dataclass
class RequirementRow:
    id: str
    type: str
    section: str
    priority: str
    basis: str
    analysed: str = ""  # "v2", or "" when not in the review file
    reviewed: str = ""  # "yes" | "no" | ""
    status: str = "Not analysed"
    criteria: int = 0
    covered: int = 0
    waiting: int = 0
    uncovered: list[str] = field(default_factory=list)
    test_cases: Counter = field(default_factory=Counter)
    open_items: int = 0
    next_step: str = ""  # G12: what a person does next for this requirement


def sort_key(req_id: str) -> tuple[int, int, str]:
    kind, _, num = req_id.partition("-")
    return (REQUIREMENT_TYPES.index(kind) if kind in REQUIREMENT_TYPES else 9, int(num) if num.isdigit() else 0, req_id)


def build(requirements: dict[str, dict], review: dict[str, ReviewSection], approved: list[Approved],
          result: GenerationResult) -> tuple[list[RequirementRow], list[CriterionRow]]:
    """requirements: req id -> index metadata (section, priority, basis_status, id_type)."""
    in_run = {a.analysis.facts.id: a for a in approved}
    waiting = {i.requirement_id: i.text for i in result.open_items if i.type == "awaiting review"}
    req_rows, crit_rows = [], []
    for rid in sorted((r for r, m in requirements.items() if m.get("id_type") in REQUIREMENT_TYPES), key=sort_key):
        m = requirements[rid]
        row = RequirementRow(id=rid, type=m.get("id_type", ""), section=m.get("section", ""),
                             priority=m.get("priority", ""), basis=m.get("basis_status", ""))
        if m.get("withdrawn_by"):  # R-A35: nothing to test, nothing counted
            row.status = f"Withdrawn by {m['withdrawn_by']}"
            row.next_step = "nothing to test; retire its earlier test cases"
            req_rows.append(row)
            continue
        s = review.get(rid)
        if s is not None:
            row.analysed, row.reviewed = f"v{s.version}", "yes" if s.reviewed else "no"
            row.status = "Reviewed, not in this run" if s.reviewed else "Awaiting review"
        if rid in waiting and s is not None:
            row.status = "Changed since review" if "changed" in waiting[rid] else "Awaiting review"
        tcs = [tc for tc in result.test_cases if tc.requirement_id == rid]
        row.test_cases = Counter(tc.status for tc in tcs)
        row.open_items = sum(rid in item_requirements(i) for i in result.open_items)
        if rid in in_run:
            for cr in in_run[rid].analysis.criteria:
                c = CriterionRow(rid, cr.id, cr.source, cr.text,
                                 conditions=[x.id for x in in_run[rid].analysis.conditions if x.covers == cr.id],
                                 test_cases=[f"{tc.id} ({tc.status})" for tc in tcs if tc.covers == cr.id])
                statuses = {tc.status for tc in tcs if tc.covers == cr.id}
                if not requires_coverage(cr):  # BR/NFR linked rows: shown, not counted (R-A29, R-A30)
                    c.coverage = "Context"
                elif "Draft" in statuses:
                    c.coverage = "Yes"
                elif statuses:
                    c.coverage = "Waiting"  # only Blocked / Needs clarification: no runnable steps yet
                crit_rows.append(c)
                if c.coverage == "Context":
                    continue
                row.criteria += 1
                row.covered += c.coverage == "Yes"
                row.waiting += c.coverage == "Waiting"
                if c.coverage == "No":
                    row.uncovered.append(cr.id)
            row.status = ("Gaps" if row.uncovered else "Partly covered" if row.waiting else "Covered")
        row.next_step = next_step(row)
        req_rows.append(row)
    return req_rows, crit_rows


def next_step(row: RequirementRow) -> str:
    """G12: one plain next action per requirement, so the cycle never stalls unseen."""
    if row.status == "Not analysed":
        return f'analyse: uv run python -m rag_assistant.review analyze "{row.id}"'
    if row.status == "Changed since review":
        return f're-analyse (your review is carried forward): uv run python -m rag_assistant.review analyze "{row.id}"'
    if row.status == "Awaiting review":
        return "review it in data/review/analysis_review.md and set reviewed: yes"
    if row.status == "Reviewed, not in this run":
        return f'generate: uv run python -m testcase_agent generate "{row.id}"'
    if row.uncovered:
        return f"add conditions for {', '.join(row.uncovered)} in the review file, or write why none is needed"
    if row.open_items:
        return f"answer its {row.open_items} open items in the Excel, then: testcase_agent import"
    return "review the test cases (Review column), then: testcase_agent import"


def next_steps(facts, target: str = "") -> str:
    """`testcase_agent next`: the next action for every requirement, grouped, without a model call."""
    from rag_assistant.review import ReviewFile
    from testcase_agent import register

    review = ReviewFile()
    meta = requirement_metadata(facts)
    wanted = set(facts.resolve(target)) if target else None
    open_by_req = Counter(rid for r in register.still_open() for rid in r["requirement_id"].split(", ") if rid)
    groups: dict[str, list[str]] = {}
    for rid in sorted((r for r, m in meta.items() if m.get("id_type") in REQUIREMENT_TYPES), key=sort_key):
        if wanted is not None and rid not in wanted:
            continue
        s = review.sections.get(rid)
        if meta[rid].get("withdrawn_by"):
            step = "0. Withdrawn by a change request: retire its earlier test cases"
        elif s is None:
            step = "1. Analyse (Agent 1)"
        elif review.state(facts.facts(rid)) == "changed":
            step = "2. Re-analyse: facts, notes or criteria changed (your review is carried forward)"
        elif not s.reviewed:
            step = "3. Review in data/review/analysis_review.md and set reviewed: yes"
        elif open_by_req[rid]:
            step = "5. Answer open items in the latest Excel, then import"
        else:
            step = "4. Generate test cases (Agent 2), or review the latest ones"
        groups.setdefault(step, []).append(rid + (f" ({open_by_req[rid]} open)" if open_by_req[rid] else ""))
    lines = []
    for step in sorted(groups):
        lines.append(f"{step}: {len(groups[step])}")
        lines.append("   " + ", ".join(groups[step]))
    lines.append("\nCommands: rag_assistant.review analyze \"<IDs>\" | testcase_agent generate \"<IDs>\" | "
                 "testcase_agent import <xlsx> --author <name> --role PO")
    try:  # the agents' own health: are any evals due, and why (no model call)
        from rag_assistant.eval_advisor import advise, summary_line
        lines.append(summary_line(advise(facts)))
    except Exception as e:  # never let the advisor break the daily view
        lines.append(f"Evals: advisor unavailable ({e})")
    return "\n".join(lines)


def summary(req_rows: list[RequirementRow], crit_rows: list[CriterionRow], result: GenerationResult,
            run: dict[str, str]) -> list[tuple[str, str]]:
    total = len(req_rows)
    by_type = Counter(r.type for r in req_rows)
    counted = [c for c in crit_rows if c.coverage != "Context"]
    cov = Counter(c.coverage for c in counted)
    tc = Counter(t.status for t in result.test_cases)
    oi = Counter(i.type for i in result.open_items)
    gaps = [f"{c.requirement_id} {c.criterion_id}" for c in counted if c.coverage == "No"]
    return [
        *run.items(),
        ("", ""),
        ("Requirements in the FSD", f"{total} ({', '.join(f'{k} {v}' for k, v in by_type.items())})"),
        ("Analysed (in the review file)", f"{sum(bool(r.analysed) for r in req_rows)} of {total}"),
        ("Reviewed (approved)", f"{sum(r.reviewed == 'yes' for r in req_rows)} of {total}"),
        ("Test cases written in this run for", f"{sum(bool(r.test_cases) for r in req_rows)} requirements"),
        ("Not analysed yet", ", ".join(r.id for r in req_rows if not r.analysed) or "none"),
        ("", ""),
        ("Criteria in this run", str(len(counted))),
        ("  covered (a Draft test case)", str(cov["Yes"])),
        ("  waiting (only Blocked / Needs clarification)", str(cov["Waiting"])),
        ("  NOT covered", f"{cov['No']}: {', '.join(gaps)}" if gaps else "0"),
        ("Test cases", ", ".join(f"{k} {v}" for k, v in tc.items()) or "0"),
        ("Open items", ", ".join(f"{k} {v}" for k, v in oi.most_common()) or "0"),
        ("", ""),
        ("Not measured here", "Whether the right test ideas were found inside each criterion. That is the "
                              "reviewer's judgement (Review column) and the golden set eval."),
    ]


def _sheet(ws, header: list[str], rows: list[list], widths: list[int]) -> None:
    ws.append(header)
    for cell in ws[1]:
        cell.font, cell.fill = Font(bold=True), HEADER_FILL
    for r in rows:
        ws.append(r)
    for col, w in zip("ABCDEFGHIJKLMNOPQ", widths):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions


def write(path: Path, req_rows: list[RequirementRow], crit_rows: list[CriterionRow],
          result: GenerationResult, run: dict[str, str]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    for label, value in summary(req_rows, crit_rows, result, run):
        ws.append([label, value])
        if label:
            ws.cell(ws.max_row, 1).font = Font(bold=True)
        if label == "  NOT covered" and value != "0":
            ws.cell(ws.max_row, 2).fill = RED
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 44, 100
    for row in ws.iter_rows():
        row[1].alignment = Alignment(wrap_text=True, vertical="top")

    status_fill = {"Covered": GREEN, "Partly covered": AMBER, "Gaps": RED, "Not analysed": RED,
                   "Awaiting review": AMBER, "Changed since review": AMBER}
    _sheet(wb.create_sheet("Requirements"),
           ["Requirement ID", "Type", "Section", "Priority", "Basis", "Analysed", "Reviewed", "Coverage status",
            "Criteria", "Covered", "Waiting", "Not covered", "Test cases Draft", "Blocked", "Needs clarification",
            "Open items", "Next step"],
           [[r.id, r.type, r.section, r.priority, r.basis, r.analysed, r.reviewed, r.status,
             r.criteria or "", r.covered if r.criteria else "", r.waiting if r.criteria else "",
             ", ".join(r.uncovered), r.test_cases["Draft"] or "", r.test_cases["Blocked"] or "",
             r.test_cases["Needs clarification"] or "", r.open_items or "", r.next_step] for r in req_rows],
           [14, 6, 28, 9, 10, 9, 9, 22, 8, 8, 8, 14, 10, 8, 12, 10, 60])
    ws = wb["Requirements"]
    for n, r in enumerate(req_rows, start=2):
        if r.status in status_fill:
            ws.cell(n, 8).fill = status_fill[r.status]

    cov_fill = {"Yes": GREEN, "Waiting": AMBER, "No": RED}
    _sheet(wb.create_sheet("Criteria"),
           ["Requirement ID", "Criterion", "Source", "Text", "Conditions", "Test cases", "Covered"],
           [[c.requirement_id, c.criterion_id, c.source, c.text, ", ".join(c.conditions),
             "\n".join(c.test_cases), c.coverage] for c in crit_rows],
           [14, 10, 20, 60, 22, 34, 10])
    ws = wb["Criteria"]
    for n, c in enumerate(crit_rows, start=2):
        if c.coverage in cov_fill:
            ws.cell(n, 7).fill = cov_fill[c.coverage]
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def requirement_metadata(facts) -> dict[str, dict]:
    """Requirement ID -> its index metadata, as the facts lookup sees it after change requests:
    a Modify or Remove CR row is not a requirement of its own, and a removed one is withdrawn."""
    r = facts.r
    folded, withdrawn = getattr(facts, "folded", {}), getattr(facts, "withdrawn", {})
    return {rid: {**r.metas[cid], "withdrawn_by": withdrawn.get(rid, "")} for rid, cid in r.by_req.items()
            if is_id(rid) and rid not in folded}
