"""The whole run: Excel -> check the marks -> browser -> verdict -> history (Coordinate)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from execution_agent.cases import Marked, read_marked
from execution_agent.execute import Executor
from execution_agent.results import HISTORY, record
from execution_agent.verdict import NOT_RUN, CaseResult, FileFound, decide
from rag_assistant.config import GRAPH_LIMITS
from rag_assistant.llm import LLMError, RunStopped
from script_agent.config import AUTOMATION, Site, TestData
from script_agent.explore import CaseRun
from script_agent.learn import add_line
from script_agent.mcp import Browser, BrowserError

TRACES = Path("data/traces")


class ExecutionState(TypedDict, total=False):
    """What the nodes hand to each other. The login details are kept out on purpose: do not switch on
    LangSmith (LANGSMITH_TRACING), which sends the state to its server."""
    marked: Marked
    run: CaseRun
    difference: str
    shots: dict[int, list[Path]]
    files: dict[int, FileFound]
    held: list[str]
    failed: dict[str, str]
    result: CaseResult


def build_graph(llm, site: Site, data: TestData, root: Path, headed: bool, trace: Callable[[dict], None], folder: Path,
                browser_factory):
    """check_case -> execute -> verdict. A result set on the way means: stop."""

    def check(s: ExecutionState) -> ExecutionState:
        """Code only, before a browser opens (R-E01)."""
        m = s["marked"]
        return {"result": CaseResult(m.case, NOT_RUN, m.problem)} if m.problem else {}

    def execute(s: ExecutionState) -> ExecutionState:
        case = s["marked"].case
        try:
            with browser_factory(site, root, headed) as browser:
                ex = Executor(llm, browser, site, data, trace, folder / case.id)
                run = ex.run(case)
        except (BrowserError, LLMError) as e:  # R-E06: this says nothing about the application
            return {"result": CaseResult(case, NOT_RUN, data.mask(str(e)))}
        if not run.steps:  # the sign-in before step 1 did not work
            return {"result": CaseResult(case, NOT_RUN, run.doubts[0].text if run.doubts else "no step was started", seconds=run.seconds)}
        return {"run": run, "difference": ex.difference, "shots": ex.shots, "files": ex.found, "held": ex.held, "failed": ex.failed}

    def verdict(s: ExecutionState) -> ExecutionState:
        names = site.conventions.get("page_words", {})
        return {"result": decide(s["run"], s["difference"], s["shots"], names, s["marked"].assumed, s["files"], s["held"], s["failed"])}

    g = StateGraph(ExecutionState)
    g.add_node("check_case", check)
    g.add_node("execute", execute)
    g.add_node("verdict", verdict)
    g.add_edge(START, "check_case")
    g.add_conditional_edges("check_case", lambda s: END if s.get("result") else "execute", ["execute", END])
    g.add_conditional_edges("execute", lambda s: END if s.get("result") else "verdict", ["verdict", END])
    g.add_edge("verdict", END)
    return g.compile()


def run_cases(xlsx: Path, llm, only: set[str] | None = None, root: Path = AUTOMATION, headed: bool = False,
              output: Path = Path("output/execution"), say=print, browser_factory=Browser) -> tuple[list[CaseResult], list[str], Path]:
    """Returns the results, warnings, and the folder with the screenshots."""
    marked, warnings = read_marked(xlsx), []
    if only:
        warnings += [f"{i}: not marked in {xlsx.name}, so not executed" for i in sorted(only - {m.case.id for m in marked})]
        marked = [m for m in marked if m.case.id in only]
    site, data = Site.load(root), TestData.load(root)
    stamp = f"{datetime.now():%Y-%m-%d-%H%M%S}"
    folder, trace_file = output / stamp, TRACES / f"execution-{stamp}.jsonl"

    def trace(event: dict) -> None:
        add_line(trace_file, {"at": datetime.now().isoformat(timespec="seconds"), **event})

    graph = build_graph(llm, site, data, root, headed, trace, folder, browser_factory)
    say(f"Environment: {site.where}")
    results: list[CaseResult] = []
    for m in marked:
        say(f"{m.case.id} {m.case.title}")
        stopped = ""
        try:
            result = graph.invoke({"marked": m}, GRAPH_LIMITS)["result"]
        except RunStopped as e:  # the spending limit: finished cases are kept and reported
            stopped = str(e)
            result = CaseResult(m.case, NOT_RUN, stopped)
        results.append(result)
        trace({"event": "result", "case": m.case.id, "status": result.status, "reason": data.mask(result.reason), "seconds": result.seconds})
        add_line(HISTORY, json.loads(data.mask(json.dumps(record(result, stamp, xlsx, folder, site)))))
        say(f"  -> {result.status}" + (f": {data.mask(result.reason)}" if result.reason else ""))
        if stopped:
            left = [x.case.id for x in marked[len(results):]]
            warnings.append(f"The run stopped at {m.case.id}: {stopped}" + (f" Not started: {', '.join(left)}" if left else ""))
            break
    return results, warnings, folder
