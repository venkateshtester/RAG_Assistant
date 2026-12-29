"""Write the test cases into the team's template (Excel) and JSON (for programs).

The template is docs/tc_template.xlsx: the team's header row only (no sample data). Its
columns are filled BY NAME, so the team can reorder or rename columns without a code change.
Every template column is kept, in the template's order. Columns the agent has no grounded
value for (Tester, Execution Date, Result, Defect ID, ...) stay empty for the team. The
agent's own columns come after the last template column: Requirement ID, Covers, Type,
Why this test, Step source, Basis, Status (Draft / Blocked / Needs clarification), Version,
Notes, Review, Reviewer comment.

The template's Functional_Execution column is a person's: Yes means the steps are fine to be
executed. Execution Date, Result and Status are written by the execution agent; Execution_Review
is a person's. Agent 2 leaves them all empty.

One row per test step, so every step has exactly one expected result (R-T01). Test case
fields are on its first row, as in the template's own layout.

Sheet "Open items": everything a person must decide; the PO fills Answer.
"""

from __future__ import annotations

import json
from copy import copy
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from rag_assistant.ids import module_of
from testcase_agent.generate import GenerationResult, Step, TestCase

TEMPLATE = Path("docs/tc_template.xlsx")
PRIORITY = {"must": "High", "should": "Medium", "could": "Low"}  # MoSCoW in the FSD -> template's H/M/L
# The template columns the agent and feedback.py cannot work without.
REQUIRED = ("test case no", "test case description", "test condition no.", "test steps", "expected result")
EXTRA = [("Requirement ID", 12), ("Covers", 30), ("Type", 10), ("Why this test", 36), ("Step source", 12),
         ("Basis", 10), ("Status", 20), ("Version", 8), ("Notes", 50), ("Review", 12),
         ("Reviewer comment", 36), ("Automation", 12)]
TEST_DATA = "test data"  # how the template's column "Test Data/ System Date/ Test Cycle No." starts
AUTOMATION_COLUMN = "Automation"  # Yes on a test case's first row: Agent 3 writes its script (R-S01)
FUNCTIONAL_COLUMN = "Functional_Execution"  # the template's column: Yes = this step is fine to execute
REVIEWED_COLUMN = "Execution_Review"  # the template's column: a person's word on the result of an execution
RESULT_STATUS = "status ("  # how the template's column "Status (Pass/Fail/Pending Result Verification)" starts
AUTOMATION_CHOICES = '"Yes,No"'  # the list of both columns
STATUS_CHOICES = '"Pass,Fail,Pending Result Verification"'
REVIEWED_CHOICES = '"Accepted,Changed"'
OI_COLUMNS = [("Item ID", 18), ("Requirement ID", 12), ("Test case ID", 14), ("Type", 16),
              ("Question / gap", 70), ("Raised for", 10), ("Status", 10), ("Answer", 50), ("First seen", 11)]
REVIEW_CHOICES = '"Accepted,Edited,Rejected,Unnecessary"'
STATUS_FILL = {"Blocked": PatternFill("solid", fgColor="FCE4D6"),
               "Needs clarification": PatternFill("solid", fgColor="FFF2CC")}
AGENT_FILL = PatternFill("solid", fgColor="DDE7F0")  # marks the agent's columns as not the template's


def norm(header) -> str:
    """'Priority\\n(High/Medium/Low)' -> 'priority (high/medium/low)'."""
    return " ".join(str(header or "").split()).lower()


def template_value(key: str, tc: TestCase, step: Step | None, first: bool, row_no: int, app: str) -> object:
    """The value for one template column. Empty where the agent has nothing grounded to say."""
    every_row = {
        "no.": row_no,
        "test condition no.": step.no if step else "",
        "test steps": step.action if step else "",
        "expected result": step.expected if step else "",
    }
    if key in every_row:
        return every_row[key]
    if not first:
        return ""
    if key.startswith(TEST_DATA):
        return tc.test_data
    return {
        "name of the application": app,
        "function to test": f"FSD {tc.section}" if tc.section else "",
        "test condition description": tc.condition_text,
        "test case no": tc.id,
        "module": module_of(tc.section),
        "test case description": tc.title,
        "priority (high/medium/low)": PRIORITY.get(tc.priority.lower(), ""),
        "prerequisite activity/condition for this test": "\n".join(
            f"{n}. {p}" for n, p in enumerate(tc.preconditions, start=1)),
        "component": tc.requirement_id,
        "label": f"{tc.type}, {tc.covers}",
    }.get(key, "")


def write_excel(result: GenerationResult, path: Path, template: Path = TEMPLATE, application: str = "") -> None:
    wb = load_workbook(template)
    ws = wb.worksheets[0]
    if ws.max_row > 1:
        ws.delete_rows(2, ws.max_row)  # never carry sample rows into the output
    keys = [norm(c.value) for c in ws[1]]
    missing = [r for r in REQUIRED if r not in keys]
    if missing:
        raise ValueError(f"{template} lacks required columns: {missing}")

    # Keep No. .. Test Case No in view while scrolling right to the agent's columns.
    tc_col = keys.index("test case no") + 1
    ws.freeze_panes = f"{get_column_letter(tc_col + 1)}2"  # a string: ws.cell() would create row 2
    header_style = ws.cell(row=1, column=len(keys))
    for n, (name, width) in enumerate(EXTRA, start=len(keys) + 1):
        cell = ws.cell(row=1, column=n, value=name)
        cell.font, cell.alignment, cell.border = copy(header_style.font), copy(header_style.alignment), copy(header_style.border)
        cell.fill = AGENT_FILL
        ws.column_dimensions[cell.column_letter].width = width
    extra_col = {name: len(keys) + n for n, (name, _) in enumerate(EXTRA, start=1)}

    review_dv = DataValidation(type="list", formula1=REVIEW_CHOICES, allow_blank=True)
    ws.add_data_validation(review_dv)
    row, row_no = 2, 0
    for tc in result.test_cases:
        written = write_case(ws, keys, extra_col, tc, row, row_no, application, review_dv)
        row, row_no = row + written, row_no + written
    wrap(ws)
    automation_list(ws)

    oi = wb.create_sheet("Open items")
    oi.append([name for name, _ in OI_COLUMNS])
    for item in result.open_items:
        oi.append(open_item_row(item))
    format_open_items(oi)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def case_rows(tc: TestCase) -> int:
    """Rows one test case takes: one per step, one for a case without steps (Blocked)."""
    return max(1, len(tc.steps))


def write_case(ws, keys: list[str], extra_col: dict[str, int], tc: TestCase, row: int, row_no: int,
               application: str, review_dv) -> int:
    """Write one test case from `row` down; returns the number of rows written."""
    first = True
    for n, step in enumerate(tc.steps or [None]):
        r = row + n
        for col, key in enumerate(keys, start=1):
            value = template_value(key, tc, step, first, row_no + n + 1, application)
            if value != "":
                ws.cell(row=r, column=col, value=value)
        notes = (tc.notes if first else []) + (step.notes if step else [])
        extra = {
            "Requirement ID": tc.requirement_id,
            "Covers": f"{tc.covers}: {tc.covers_text}" if first else "",
            "Type": tc.type if first else "",
            "Why this test": tc.why if first else "",
            "Step source": step.source if step else "",
            "Basis": tc.basis_status if first else "",
            "Status": tc.status if first else "",
            "Version": tc.version if first else "",
            "Notes": "\n".join(notes),
        }
        for name, value in extra.items():
            if value != "":
                ws.cell(row=r, column=extra_col[name], value=value)
        if first:
            review_dv.add(ws.cell(row=r, column=extra_col["Review"]))
            if tc.status in STATUS_FILL:
                ws.cell(row=r, column=extra_col["Status"]).fill = STATUS_FILL[tc.status]
        first = False
    return case_rows(tc)


def wrap(ws, min_row: int = 2) -> None:
    for r in ws.iter_rows(min_row=min_row):
        for cell in r:
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def automation_list(ws) -> None:
    """The lists of the columns people choose from. Automation, Status and Execution_Review: on the first row of
    every test case; Functional_Execution: on every row with a step. Only Automation is added to an older file."""
    keys = [norm(c.value) for c in ws[1]]
    if norm(AUTOMATION_COLUMN) not in keys:
        cell, style = ws.cell(1, len(keys) + 1, AUTOMATION_COLUMN), ws.cell(1, len(keys))
        cell.font, cell.alignment, cell.border = copy(style.font), copy(style.alignment), copy(style.border)
        cell.fill = AGENT_FILL
        ws.column_dimensions[cell.column_letter].width = 12
        keys.append(norm(AUTOMATION_COLUMN))
    tc_col, step_col = keys.index("test case no") + 1, keys.index("test steps") + 1
    on_first_row = {AUTOMATION_CHOICES: [norm(AUTOMATION_COLUMN)], REVIEWED_CHOICES: [norm(REVIEWED_COLUMN)],
                    STATUS_CHOICES: [k for k in keys if k.startswith(RESULT_STATUS)]}
    ws.data_validations.dataValidation = [dv for dv in ws.data_validations.dataValidation if dv.formula1 not in on_first_row]
    for choices, names in on_first_row.items():
        dv = DataValidation(type="list", formula1=choices, allow_blank=True)
        for col in (keys.index(n) + 1 for n in names if n in keys):
            for r in range(2, ws.max_row + 1):
                if ws.cell(r, tc_col).value:
                    dv.add(ws.cell(r, col))
        if choices == AUTOMATION_CHOICES and norm(FUNCTIONAL_COLUMN) in keys:
            for r in range(2, ws.max_row + 1):
                if ws.cell(r, step_col).value:
                    dv.add(ws.cell(r, keys.index(norm(FUNCTIONAL_COLUMN)) + 1))
        if dv.sqref:
            ws.add_data_validation(dv)


def execution_columns(keys: list[str]) -> list[int]:
    """The columns (from 1) that say whether a test case may be executed and how that went. They belong to
    the steps as they were, so an update keeps them only while the steps are the same."""
    exact = {norm(FUNCTIONAL_COLUMN), norm(REVIEWED_COLUMN), "execution date", "result"}
    return [n for n, k in enumerate(keys, start=1) if k in exact or k.startswith((RESULT_STATUS, "defect id"))]


def step_texts(ws, row: int, tc_col: int, step_col: int, expected_col: int) -> list[tuple]:
    """Actions and expected results of the test case that starts at `row`."""
    out = []
    while row <= ws.max_row and (not out or not ws.cell(row, tc_col).value):
        out.append((ws.cell(row, step_col).value, ws.cell(row, expected_col).value))
        row += 1
    return out


def open_item_row(item) -> list:
    return [item.id, item.requirement_id, ", ".join([item.condition_id] * bool(item.condition_id) + item.blocks),
            item.type, item.text, item.raised_for, item.status, item.answer, item.first_seen]


def format_open_items(oi) -> None:
    """Header style, widths, the Open / Resolved list on Status, wrapped text."""
    for n, (_, width) in enumerate(OI_COLUMNS, start=1):
        cell = oi.cell(row=1, column=n)
        cell.font, cell.fill = Font(bold=True), AGENT_FILL
        oi.column_dimensions[cell.column_letter].width = width
    oi.freeze_panes = "A2"
    oi.data_validations.dataValidation = []
    status_dv = DataValidation(type="list", formula1='"Open,Resolved"', allow_blank=False)
    oi.add_data_validation(status_dv)
    if oi.max_row >= 2:
        status_dv.add(f"G2:G{oi.max_row}")
    wrap(oi)


def write_json(result: GenerationResult, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result.model_dump(), indent=1))


def update_excel(result: GenerationResult, path: Path, requirement_ids: set[str], application: str = "",
                 today: str = "") -> dict[str, int]:
    """Write updated test cases INTO an existing Excel (testcase_agent update).

    Test cases sheet: the rows of `requirement_ids` are replaced by the new test cases, in the same
    place; every other row is left exactly as the team has it (Tester, Result, Review, edits).
    A replaced test case with the same ID and the same condition keeps its Review and Reviewer
    comment. When its steps are the same too, it also keeps its Automation and Functional_Execution
    marks and its execution result (date, result, status, defect, review). No. is renumbered.
    Open items sheet: items of this run are refreshed or added (Status and Answer as the people
    left them); an Open item that only these requirements raised and that this run no longer
    raises is removed when still Open (its doubt is gone), kept when Resolved (the record).
    """
    wb = load_workbook(path)
    ws = wb.worksheets[0]
    automation_list(ws)  # files written before Agent 3 have no Automation column
    keys = [norm(c.value) for c in ws[1]]
    first_extra = keys.index(norm(EXTRA[0][0]))  # the template's columns end where the agent's begin
    extra_col = {name: keys.index(norm(name)) + 1 for name, _ in EXTRA}
    col = {k: n for n, k in enumerate(keys, start=1)}
    req_col, tc_col = extra_col["Requirement ID"], col["test case no"]

    parts = (tc_col, col["test steps"], col["expected result"])
    run_cols = execution_columns(keys)
    kept_reviews, kept_marks, old_rows = {}, {}, []
    for r in range(2, ws.max_row + 1):
        if str(ws.cell(r, req_col).value or "") in requirement_ids:
            old_rows.append(r)
            if tc_id := ws.cell(r, tc_col).value:
                kept_reviews[tc_id] = (ws.cell(r, col["test condition description"]).value,
                                       ws.cell(r, extra_col["Review"]).value,
                                       ws.cell(r, extra_col["Reviewer comment"]).value)
                steps = step_texts(ws, r, *parts)
                kept_marks[tc_id] = (steps, ws.cell(r, extra_col[AUTOMATION_COLUMN]).value,
                                     [(n, c, ws.cell(r + n, c).value, ws.cell(r + n, c).number_format)
                                      for n in range(len(steps)) for c in run_cols])
    insert_at = old_rows[0] if old_rows else ws.max_row + 1
    for r in reversed(old_rows):
        ws.delete_rows(r)
    new_cases = [tc for tc in result.test_cases if tc.requirement_id in requirement_ids]
    rows = sum(case_rows(tc) for tc in new_cases)
    if rows and insert_at <= ws.max_row:
        ws.insert_rows(insert_at, rows)
    ws.data_validations.dataValidation = [dv for dv in ws.data_validations.dataValidation
                                          if dv.formula1 != REVIEW_CHOICES]
    review_dv = DataValidation(type="list", formula1=REVIEW_CHOICES, allow_blank=True)
    ws.add_data_validation(review_dv)
    row = insert_at
    for tc in new_cases:
        written = write_case(ws, keys[:first_extra], extra_col, tc, row, 0, application, review_dv)
        old = kept_reviews.get(tc.id)
        if old and old[0] == tc.condition_text:
            ws.cell(row, extra_col["Review"], old[1])
            ws.cell(row, extra_col["Reviewer comment"], old[2])
        if (mark := kept_marks.get(tc.id)) and mark[0] == step_texts(ws, row, *parts):
            ws.cell(row, extra_col[AUTOMATION_COLUMN], mark[1])  # changed steps need a new Yes
            for n, c, value, style in mark[2]:
                ws.cell(row + n, c, value).number_format = style
        row += written
    for r in range(2, ws.max_row + 1):  # one Review list over every test case's first row
        if ws.cell(r, tc_col).value and not (insert_at <= r < insert_at + rows):
            review_dv.add(ws.cell(r, extra_col["Review"]))
    if "no." in col:
        for n, r in enumerate(range(2, ws.max_row + 1), start=1):
            ws.cell(r, col["no."], n)
    for r in ws.iter_rows(min_row=insert_at, max_row=insert_at + rows - 1):
        for cell in r:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    automation_list(ws)

    oi = wb["Open items"]
    oi_col = {norm(c.value): n for n, c in enumerate(oi[1], start=1)}
    at = {oi.cell(r, 1).value: r for r in range(2, oi.max_row + 1) if oi.cell(r, 1).value}
    fresh = {i.id: i for i in result.open_items}
    added = refreshed = 0
    for item in result.open_items:
        values = open_item_row(item)
        if item.id in at:
            # a question's row lists blocked cases of every requirement: keep the other requirements'
            before = [b.strip() for b in str(oi.cell(at[item.id], 3).value or "").split(",") if b.strip()]
            others = [b for b in before if b.rsplit("-C", 1)[0] not in requirement_ids]
            values[2] = ", ".join(others + [b for b in values[2].split(", ") if b and b not in others])
            for n, name in enumerate(OI_COLUMNS, start=1):
                if name[0] not in ("Status", "Answer", "First seen"):  # people's columns stay theirs
                    oi.cell(at[item.id], n, values[n - 1])
            row = at[item.id]
            if item.status == "Resolved" and str(oi.cell(row, 7).value or "").lower() != "resolved":
                oi.cell(row, 7, "Resolved")  # answered elsewhere (the review file): not asked again
                if not oi.cell(row, 8).value:
                    oi.cell(row, 8, item.answer)
            refreshed += 1
        else:
            oi.append(values)
            added += 1
    removed = 0
    for r in range(oi.max_row, 1, -1):
        reqs = {x.strip() for x in str(oi.cell(r, oi_col["requirement id"]).value or "").split(",") if x.strip()}
        status = str(oi.cell(r, oi_col["status"]).value or "")
        if (reqs and reqs <= requirement_ids and oi.cell(r, 1).value not in fresh
                and status.lower() != "resolved"):
            oi.delete_rows(r)
            removed += 1
    format_open_items(oi)
    wb.save(path)
    return {"test cases": len(new_cases), "rows removed": len(old_rows), "rows written": rows,
            "open items added": added, "open items refreshed": refreshed, "open items removed": removed}


def update_json(result: GenerationResult, path: Path, requirement_ids: set[str]) -> None:
    """The JSON next to the Excel follows the same update (the import reads it)."""
    old = GenerationResult(**json.loads(path.read_text())) if path.exists() else GenerationResult()
    fresh_ids = {i.id for i in result.open_items}
    old.test_cases = [tc for tc in old.test_cases if tc.requirement_id not in requirement_ids] + \
        [tc for tc in result.test_cases if tc.requirement_id in requirement_ids]
    old.open_items = [i for i in old.open_items if i.id not in fresh_ids] + result.open_items
    old.warnings += result.warnings
    old.review_hashes = {k: v for k, v in old.review_hashes.items() if k not in requirement_ids} | result.review_hashes
    write_json(old, path)
