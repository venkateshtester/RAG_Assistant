"""Agent 3's results: per test case the mark, the result in the Excel, a person's review, and the steps with screenshots.

Sources: the Excel (marks, results, reviews) and data/execution/runs.jsonl (one line per test case and run)."""

from __future__ import annotations

import re
from pathlib import Path

from execution_agent.cases import read_marked
from execution_agent.excel import BY_AGENT
from execution_agent.results import HISTORY, steps_hash
from script_agent.cases import read_cases
from script_agent.learn import read_lines
from workbench import sheet
from workbench.store import OUTPUT, Problem

SHOTS = OUTPUT / "execution"


def overview(name: str = "") -> dict:
    path = sheet.pick(name)
    data = sheet.read(path)
    try:
        problems, missing = {m.case.id: m.problem for m in read_marked(path)}, ""
    except ValueError as e:  # an Excel from before the column
        problems, missing = {}, str(e)
    last = {r["case"]: r for r in read_lines(HISTORY)}
    ran_on = {c["id"]: m[2] or "" for c in data["cases"] if (m := BY_AGENT.match(c["result_text"]))}
    rows = [{**{k: c[k] for k in ("id", "title", "requirement", "area")}, "marked": c["id"] in problems, "problem": problems.get(c["id"], ""),
             "has_steps": bool(c["steps"]), "result": c["result"], "date": c["executed"], "review": c["execution_review"],
             "by_agent": c["id"] in ran_on, "environment": ran_on.get(c["id"], ""), "has_run": c["id"] in last} for c in data["cases"]]
    return {"workbook": path.name, "all": sheet.names(), "missing": missing, "cases": rows}


def show(case_id: str, name: str = "") -> dict:
    """The run whose result is in the Excel, else the newest run of this test case."""
    view = overview(name)
    row = next((r for r in view["cases"] if r["id"] == case_id), None)
    if row is None:
        raise Problem(f"{case_id} is not in {view['workbook']}.", 404)
    text = next(c["result_text"] for c in sheet.read(sheet.pick(view["workbook"]))["cases"] if c["id"] == case_id)
    runs = [r for r in read_lines(HISTORY) if r["case"] == case_id]
    in_excel = BY_AGENT.match(text)
    run = next((r for r in reversed(runs) if in_excel and r["run"] == in_excel[1]), runs[-1] if runs else None)
    now = next((steps_hash(c) for c in read_cases(sheet.pick(view["workbook"]), marked_only=False)[0] if c.id == case_id), "")
    return {**row, "workbook": view["workbook"], "run": run, "outdated": bool(run and run["steps_hash"] != now),
            "in_excel": bool(run and in_excel and in_excel[1] == run["run"]),
            "history": [{"run": r["run"], "at": r["at"], "status": r["status"]} for r in reversed(runs)][:10]}


def evidence(run: str, case_id: str, file: str) -> Path:
    """A screenshot, or a file the test case downloaded."""
    if not re.fullmatch(r"[\d-]+", run) or not re.fullmatch(r"TC-[\w-]+", case_id) or not re.fullmatch(r"[\w][\w. ()-]*", file):
        raise Problem("Unknown file.", 404)
    path = SHOTS / run / case_id / file
    if not path.is_file() or path.is_symlink():
        raise Problem("This file is not on this computer any more.", 404)
    return path
