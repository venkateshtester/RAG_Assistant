"""Run the chosen test cases through Agents 4 and 3, then give every bug its result. Code only; the model works inside Agent 3."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from execution_agent import pipeline as execution
from execution_agent.cases import read_marked
from execution_agent.results import save as save_report
from execution_agent.verdict import FAIL, NOT_RUN, PASS, PENDING, CaseResult
from rag_assistant.config import GRAPH_LIMITS
from rag_assistant.providers import spent
from retest_agent.data import SCRIPT, doubts, load_cases, ways_to_run
from retest_agent.sheet import BUG_RESULT, BUG_WHY, HAPPENED, RESULT, RUN, SIDE_EFFECTS, Selection
from script_agent import pipeline as scripts
from script_agent.config import AUTOMATION, Site, TestData
from script_agent.learn import add_line
from script_agent.providers import make_client
from script_agent.write import feature_path

HISTORY = Path("data/retest/runs.jsonl")
PASSED, FAILING, NOT_PROVEN = "Retest passed", "Still failing", "Not proven"


@dataclass
class Result:
    status: str
    why: str = ""


def after_script(error: str, seen: Result | None) -> Result:
    """A script that failed is no proof against the application: the fix may have changed the page. `seen`: what Agent 3
    found for the same test case, None when it may not run it."""
    failed = f"its script failed: {error}"
    if seen is None:
        return Result(PENDING, f"{failed}. Agent 3 could not take a second look, because the test case is not marked in Functional_Execution. "
                               "Is it the application or the script?")
    if seen.status in (FAIL, NOT_RUN):
        return Result(seen.status, f"{seen.why} (Also, {failed})")
    return Result(PENDING, f"{failed}. Agent 3 gave {seen.status} for the same test case{f' ({seen.why})' if seen.why else ''}. Which one is right?")


def bug_result(own: list[str], results: dict[str, Result], doubt: dict[str, str]) -> Result:
    """Only the bug's own test cases decide. In doubt it is Not proven: a wrong "passed" is the worst mistake."""
    if not own:
        return Result(NOT_PROVEN, "no test case is named for this bug")
    ran = {i: results.get(i, Result("", "it was not run: Run? is not Yes")) for i in own}
    if unsure := [f"{i} gave {ran[i].status or 'no result'}, but its expected result may be wrong: {doubt[i]}" for i in own if i in doubt]:
        return Result(NOT_PROVEN, "\n".join(unsure))
    if failed := [f"{i}: {r.why}" for i, r in ran.items() if r.status == FAIL]:
        return Result(FAILING, "\n".join(failed))
    if open_ := [f"{i}: {f'{r.status}, ' if r.status else ''}{r.why}" for i, r in ran.items() if r.status != PASS]:
        return Result(NOT_PROVEN, "\n".join(open_))
    return Result(PASSED, "\n".join(f"{i}: {r.why}" for i, r in ran.items()))


def sentences(*parts: str) -> str:
    return " ".join(p if p.endswith((".", "?", "!")) else f"{p}." for p in parts)


def ids(text: str) -> list[str]:
    return [i.strip() for i in text.split(",") if i.strip() and i.strip() != "none"]


class RetestState(TypedDict, total=False):
    left: list[str]  # test cases for Agent 3
    failed: dict[str, str]  # test case -> error of its script


@dataclass
class Retest:
    """The steps of one run. Every result is in the Excel as soon as it exists."""

    sel: Selection
    root: Path = AUTOMATION
    headed: bool = False
    results: dict[str, Result] = field(default_factory=dict)

    def keep(self, case: str, r: Result) -> None:
        r = Result(r.status, TestData.load(self.root).mask(r.why))
        self.results[case] = r
        self.sel.put(self.sel.cases[case], {RESULT: r.status, HAPPENED: r.why})
        self.sel.save()
        print(f"{case} -> {r.status}: {r.why}")

    def run_scripts(self, s: RetestState) -> RetestState:
        _, auto = load_cases(self.sel.xlsx)
        ways = ways_to_run(self.sel.xlsx, auto, self.root)
        try:
            executable = {m.case.id for m in read_marked(self.sel.xlsx) if not m.problem}
        except ValueError:  # an Excel without the column Functional_Execution: Agent 3 may run nothing
            executable = set()
        left, failed = [], {}
        for i in s["left"]:
            way = ways.get(i, f"no: it is not in {self.sel.xlsx.name}")
            if way.startswith("no"):
                self.keep(i, Result(NOT_RUN, way.removeprefix("no: ")))
            elif way != SCRIPT:
                left.append(i)
            elif not (error := scripts.run_script(feature_path(self.root, auto[i]), i, self.root)):
                self.keep(i, Result(PASS, "its script passed twice (Agent 4)"))
            else:
                failed[i] = " ".join(error.split())[:300]
                if i in executable:
                    left.append(i)
                else:
                    self.keep(i, after_script(failed[i], None))
        return {"left": left, "failed": failed}

    def execute(self, s: RetestState) -> RetestState:
        llm = make_client()
        found, warnings, folder = execution.run_cases(self.sel.xlsx, llm, set(s["left"]), root=self.root, headed=self.headed)
        report = save_report(found, warnings, self.sel.xlsx, llm.model, folder, TestData.load(self.root), Site.load(self.root).where)
        by_id = {r.case.id: r for r in found}
        for i in s["left"]:
            seen = self.seen(by_id.get(i), report)
            self.keep(i, after_script(s["failed"][i], seen) if i in s["failed"] else seen)
        return {}

    @staticmethod
    def seen(r: CaseResult | None, report: Path) -> Result:
        if r is None:
            return Result(NOT_RUN, "Agent 3 stopped before this test case")
        look = [f"Look here first: {'; '.join(r.look)}"] if r.look else []
        return Result(r.status, sentences(r.reason or "every expected result was seen", *look, f"Screenshots: {report}"))

    def graph(self):
        g = StateGraph(RetestState)
        g.add_node("run_scripts", self.run_scripts)
        g.add_node("execute", self.execute)
        g.add_node("report", self.report)
        g.add_edge(START, "run_scripts")
        g.add_conditional_edges("run_scripts", lambda s: "execute" if s["left"] else "report", ["execute", "report"])
        g.add_edge("execute", "report")
        g.add_edge("report", END)
        return g.compile()

    def report(self, _: RetestState) -> RetestState:
        doubt = doubts(self.sel.xlsx, load_cases(self.sel.xlsx)[1])
        owned = {i for row in self.sel.bugs.values() for i in ids(Selection.text(row, "Its own test case"))}
        print()
        for bug, row in self.sel.bugs.items():
            if Selection.text(row, "Notes").startswith("Skipped:"):
                continue
            r = bug_result(ids(Selection.text(row, "Its own test case")), self.results, doubt)
            side = [f"{i}: {self.results[i].why}" + (f" Check first: {doubt[i]}" if i in doubt else "") for i, c in self.sel.cases.items()
                    if i not in owned and bug in ids(Selection.text(c, "Bugs")) and i in self.results and self.results[i].status == FAIL]
            self.sel.put(row, {BUG_RESULT: r.status, BUG_WHY: r.why, SIDE_EFFECTS: "\n".join(side)})
            add_line(HISTORY, {"at": datetime.now().isoformat(timespec="seconds"), "retest": str(self.sel.path), "site": self.sel.site, "bug": bug, "result": r.status,
                               "why": r.why, "side_effects": side,
                               "cases": {i: self.results[i].status for i, c in self.sel.cases.items() if bug in ids(Selection.text(c, "Bugs")) and i in self.results}})
            print(f"{bug}: {r.status}. {r.why}" + "".join(f"\n  possible side effect: {x}" for x in side))
        self.sel.save()
        return {}


def run(path: Path, root: Path = AUTOMATION, headed: bool = False, again: bool = False) -> int:
    if path.with_name(f"~${path.name}").exists():
        raise ValueError(f"{path.name} is open in Excel: save and close it first")
    sel = Selection(path)
    if not sel.xlsx.exists():
        raise ValueError(f"The test case Excel {sel.xlsx} of this selection does not exist any more: select again")
    site = Site.load(root)
    has_results = any(Selection.text(row, RESULT) not in ("", NOT_RUN) for row in sel.cases.values())
    if has_results and sel.site != site.base_url:  # a bug result never mixes two environments
        raise ValueError(f"{path} already has results from {sel.site or 'a run that did not note its environment'}, and this run is for {site.where}. "
                         "Make a new selection for it: run the bug list again with the same --env")
    sel.tested_on(site.base_url)
    job = Retest(sel, root, headed)
    todo = []
    for i, row in sel.cases.items():
        status = Selection.text(row, RESULT)
        if status and status != NOT_RUN and not (again and sel.yes(i)):
            job.results[i] = Result(status, Selection.text(row, HAPPENED))
        elif sel.yes(i):
            todo.append(i)
    print(f"Environment: {site.where}\n{len(todo)} test case(s) to run from {path}")
    job.graph().invoke({"left": todo}, GRAPH_LIMITS)
    count = Counter(job.results[i].status for i in todo)
    waiting = [i for i, row in sel.cases.items() if not Selection.text(row, RUN)]
    print(f"\nTest cases: {', '.join(f'{n} {s}' for s, n in count.items()) or 'none was run'}\n{spent()}\nExcel: {path}")
    if waiting:
        print(f"{len(waiting)} test case(s) wait for your decision: set Run? to Yes or No, then  uv run python -W ignore -m retest_agent run {path}")
    return int(count[NOT_RUN] > 0)
