"""What the selection needs from the other agents: test cases, requirements, and how a test case can run now. Reads only."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from execution_agent.cases import read_marked
from retest_agent.impact import Case, Requirement
from script_agent.bdd import scenario_of
from script_agent.cases import AutoCase, _table, read_cases
from script_agent.config import AUTOMATION
from script_agent.learn import RUNS, last_runs
from script_agent.passed import not_passed
from script_agent.pipeline import case_hash
from script_agent.write import feature_path


SCRIPT = "yes, with its script (Agent 4)"
AGENT = "yes, by the execution agent (Agent 3)"


def load_cases(xlsx: Path) -> tuple[list[Case], dict[str, AutoCase]]:
    auto = {c.id: c for c in read_cases(xlsx, marked_only=False)[0]}
    out = []
    for r in _table(load_workbook(xlsx).worksheets[0]):
        if (c := auto.get(r["test case no"])) and r["test case no"]:
            defect = next((v for k, v in r.items() if k.startswith("defect id")), "")
            out.append(Case(c.id, c.title, c.requirement_id, c.area, tuple(d.strip() for d in defect.replace(";", ",").split(",") if d.strip())))
    return out, auto


def load_requirements(facts) -> dict[str, Requirement]:
    """`facts`: Agent 1's lookup. Withdrawn requirements are left out: nothing of them is left to break."""
    from testcase_agent.coverage import requirement_metadata
    out = {}
    for rid in [*requirement_metadata(facts), *(r for r in facts.r.by_req if r.startswith("GAP-"))]:
        f = facts.facts(rid)
        if not f.withdrawn_by:
            out[rid] = Requirement(rid, f.requirement, f.section, tuple(x.id for x in f.linked))
    return out


def ways_to_run(xlsx: Path, auto: dict[str, AutoCase], root: Path = AUTOMATION, runs: Path = RUNS) -> dict[str, str]:
    """Test case -> how it runs today, or what is missing."""
    try:
        marked = {m.case.id: m.problem for m in read_marked(xlsx)}
    except ValueError as e:  # no such column: say so instead of stopping, the selection is still useful
        marked, missing = {}, f"no: {e}"
    else:
        missing = "no: mark every step Yes in Functional_Execution"
    last, out = last_runs(runs), {}
    for i, c in auto.items():
        run = last.get(i, {})
        if run.get("status") == "Passing" and run.get("case_hash") == case_hash(c) and scenario_of(feature_path(root, c), i):
            out[i] = SCRIPT
        elif i in marked:
            out[i] = f"no: {marked[i]}" if marked[i] else AGENT
        else:
            out[i] = missing
    return out


def doubts(xlsx: Path, auto: dict[str, AutoCase]) -> dict[str, str]:
    """Test case -> why its expected result may be wrong. A correct fix would then fail its retest."""
    waiting = not_passed(xlsx)  # a person who accepted a Pass of the same steps has settled what the test case expects
    out = {i: f"the test case is marked {c.status}, and nobody has accepted a Pass of it yet" for i, c in auto.items()
           if c.status and c.status != "Draft" and i in waiting}
    differ = {}
    try:
        from workbench import mismatch
        from workbench.store import Problem
        try:
            for m in mismatch.find(xlsx.name)["mismatches"]:
                differ.setdefault(m["requirement"], m["title"])
        except Problem:
            pass  # an Excel outside output/: nothing to compare with
    except ImportError:
        pass
    for i, c in auto.items():
        if c.requirement_id in differ:
            text = f"the review file and the Excel disagree about {c.requirement_id} ({differ[c.requirement_id]}): settle that before you trust a Fail"
            out[i] = f"{out[i]}; {text}" if i in out else text
    return out
