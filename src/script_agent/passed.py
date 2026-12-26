"""Only a test case with a reviewed Pass is automated (R-S40). Reads the Excel and the run history, no model."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from execution_agent.excel import BY_AGENT
from execution_agent.results import HISTORY, steps_hash
from execution_agent.verdict import PASS
from script_agent.cases import _table, read_cases
from script_agent.learn import read_lines
from testcase_agent.export import RESULT_STATUS, REVIEWED_COLUMN, norm

AGAIN = "Execute it again:  uv run python -m execution_agent run <Excel> --cases"


def why_not(status: str, result: str, reviewed: str, case: str, now: str, history: dict[tuple[str, str], str]) -> str:
    """'' when the test case may be automated. `history`: (run, case) -> the hash of the steps as they were executed."""
    if status != PASS:
        return f"its result is {status}, not Pass" if status else "it has no execution result. Mark and execute it, or enter Pass for a test by hand"
    if not (run := BY_AGENT.match(result)):
        return ""  # a person tested it by hand and entered the Pass
    if reviewed.lower() not in ("accepted", "changed"):
        return f"nobody has reviewed its Pass yet: look at the screenshots and write Accepted in {REVIEWED_COLUMN}"
    if (run[1], case) not in history:
        return f"run {run[1]} is not in {HISTORY}, so it is not known which steps passed. {AGAIN} {case}"
    if history[run[1], case] != now:
        return f"the test case changed after its Pass. {AGAIN} {case}"
    return ""


def not_passed(xlsx: Path, history_file: Path = HISTORY) -> dict[str, str]:
    """Test case ID -> why it may not be automated yet."""
    history = {(r["run"], r["case"]): r["steps_hash"] for r in read_lines(history_file)}
    now = {c.id: steps_hash(c) for c in read_cases(xlsx, marked_only=False)[0]}
    out = {}
    for r in _table(load_workbook(xlsx).worksheets[0]):
        if not (case := r["test case no"]):
            continue
        status = next((v for k, v in r.items() if k.startswith(RESULT_STATUS)), "")
        if why := why_not(status, r.get("result", ""), r.get(norm(REVIEWED_COLUMN), ""), case, now[case], history):
            out[case] = why
    return out
