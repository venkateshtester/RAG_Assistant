"""The whole run: Excel -> checks -> browser -> script -> review -> two test runs -> report (Coordinate)."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from rag_assistant.config import GRAPH_LIMITS
from rag_assistant.llm import LLMError
from script_agent.cases import AutoCase, Doubt, check_case, read_cases, write_doubts
from script_agent.config import AUTOMATION, MAX_STEPS, Site, TestData
from script_agent.explore import CaseRun, Explorer
from script_agent.mcp import Browser, BrowserError
from script_agent.write import Pages, code_review, edited_by_person, spec, spec_path, write_spec

TRACES = Path("data/traces")
ORIGINALS = Path("data/script_runs")  # what the agent wrote, to compare with a person's corrections later


@dataclass
class ScriptResult:
    case: AutoCase
    status: str = ""  # Passing | Failing | Clarification | Possible defect | Edited by a person | Not run
    script: Path | None = None
    confidence: int = 0
    reasons: list[str] = field(default_factory=list)  # why the confidence is below 100
    doubts: list[Doubt] = field(default_factory=list)
    run: CaseRun | None = None
    error: str = ""


def confidence(run: CaseRun, findings: list[str], status: str) -> tuple[int, list[str]]:
    """100 minus a fixed amount per known weakness. A guide for the reviewer, not a probability."""
    minus = [(20, f"step {s.step.no} has no check") for s in run.steps if not s.checks]
    minus += [(10, f"step {s.step.no}: {s.weak}") for s in run.steps if s.weak]
    minus += [(5, f"step {s.step.no} needed {s.retries} more tries") for s in run.steps if s.retries]
    minus += [(10, f) for f in findings] + [(5, n) for n in run.notes]
    if run.case.status and run.case.status != "Draft":
        minus.append((10, f"the test case itself is marked {run.case.status}"))
    if status == "Failing":
        minus.append((50, "the script fails"))
    return max(0, 100 - sum(n for n, _ in minus)), [t for _, t in minus]


def _npx(args: list[str], root: Path, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(["npx", "--no-install", *args], cwd=root, capture_output=True, text=True, timeout=timeout,
                          env={**os.environ, "FORCE_COLOR": "0"})


def type_check(root: Path) -> str:
    r = _npx(["tsc", "--noEmit"], root)
    return "" if r.returncode == 0 else (r.stdout or r.stderr).strip()[:600]


def run_script(script: Path, root: Path) -> str:
    """Run the script twice in a fresh browser (R-S11). Returns the error, or '' when both passed."""
    r = _npx(["playwright", "test", str(script.relative_to(root)), "--repeat-each=2", "--reporter=json"], root)
    try:
        report = json.loads(r.stdout[r.stdout.index("{"):])
    except ValueError:
        return (r.stderr or r.stdout).strip()[:600] or "playwright gave no report"
    if report["stats"]["expected"] == 2 and report["stats"]["unexpected"] == 0:
        return ""
    messages = [e.get("message", "") for e in report.get("errors", [])]

    def walk(suite: dict) -> None:
        for s in suite.get("suites", []):
            walk(s)
        for sp in suite.get("specs", []):
            for t in sp["tests"]:
                messages.extend(e.get("message", "") for res in t["results"] for e in res.get("errors", []))
    walk(report)
    return re.sub(r"\x1b\[[\d;]*m", "", (messages or ["the script did not pass twice"])[0])[:600]


def generate(xlsx: Path, llm, only: set[str] | None = None, root: Path = AUTOMATION, headed: bool = False,
             force: bool = False, say=print, browser_factory=Browser) -> tuple[list[ScriptResult], list[str], Path]:
    cases, warnings = read_cases(xlsx)
    if only:
        warnings += [f"{i}: not marked Yes in {xlsx.name}, so not automated" for i in sorted(only - {c.id for c in cases})]
        cases = [c for c in cases if c.id in only]
    site, data = Site.load(root), TestData.load(root)
    stamp = f"{datetime.now():%Y-%m-%d-%H%M%S}"
    trace_file = TRACES / f"script-{stamp}.jsonl"
    trace_file.parent.mkdir(parents=True, exist_ok=True)

    def trace(event: dict) -> None:
        with open(trace_file, "a") as f:
            f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), **event}) + "\n")

    graph = build_graph(llm, site, data, root, headed, force, trace, browser_factory)
    results = []
    for case in cases:
        say(f"{case.id} {case.title}")
        start: ScriptState = {"case": case, "source": xlsx.name, "stamp": stamp, "path": spec_path(root, case),
                              "result": ScriptResult(case)}
        result = graph.invoke(start, GRAPH_LIMITS)["result"]
        results.append(result)
        trace({"event": "result", "case": case.id, "status": result.status, "confidence": result.confidence,
               "seconds": result.run.seconds if result.run else 0, "error": data.mask(result.error)})
        say(f"  -> {result.status}" + (f", confidence {result.confidence}" if result.script else ""))
    return results, warnings, trace_file


class ScriptState(TypedDict, total=False):
    """What the nodes of the script graph hand to each other. TestData (the login details) is kept
    out on purpose. result.error is raw Playwright text and is only masked in the trace, so do not
    switch on LangSmith (LANGSMITH_TRACING), which sends the state to its server."""
    case: AutoCase
    source: str
    stamp: str
    path: Path
    result: ScriptResult
    findings: list[str]


def build_graph(llm, site: Site, data: TestData, root: Path, headed: bool, force: bool, trace, browser_factory):
    """check_case -> explore -> write -> test. A status set on the way means: stop, a person looks."""

    def check(s: ScriptState) -> ScriptState:
        """Code only, before a browser opens: is the case complete, and may its script be replaced?"""
        result = s["result"]
        if doubts := check_case(s["case"], MAX_STEPS):
            result.status, result.doubts = "Clarification", doubts
        elif edited_by_person(s["path"]) and not force:
            result.status, result.script = "Edited by a person", s["path"]
            result.reasons = ["left as it is; use --force to replace it"]
        return {"result": result}

    def explore(s: ScriptState) -> ScriptState:
        """Run the case in the browser. Explorer has its own limits (retries, time)."""
        result = s["result"]
        try:
            with browser_factory(site, root, headed) as browser:
                run = Explorer(llm, browser, site, data, trace).run(s["case"])
        except (BrowserError, LLMError) as e:
            result.status, result.error = "Not run", str(e)
            return {"result": result}
        result.run, result.doubts = run, run.doubts
        if run.outcome != "ready":
            result.status = "Possible defect" if run.outcome == "mismatch" else "Clarification"
            if s["path"].exists():
                result.reasons = [f"an older script is still there and was not changed: {s['path']}"]
        return {"result": result}

    def write(s: ScriptState) -> ScriptState:
        result, path = s["result"], s["path"]
        pages = Pages(root, site)
        text = spec(result.run, pages, s["source"])
        findings = code_review(text, result.run, [data.values[n] for n in data.secret])
        pages.save()
        write_spec(path, text, force)
        ORIGINALS.mkdir(parents=True, exist_ok=True)
        (ORIGINALS / f"{path.stem}-{s['stamp']}.ts").write_text(text)
        result.script = path
        return {"result": result, "findings": findings}

    def test(s: ScriptState) -> ScriptState:
        result = s["result"]
        result.error = type_check(root) or run_script(s["path"], root)
        result.status = "Failing" if result.error else "Passing"
        result.confidence, result.reasons = confidence(result.run, s["findings"], result.status)
        return {"result": result}

    g = StateGraph(ScriptState)
    g.add_node("check_case", check)
    g.add_node("explore", explore)
    g.add_node("write", write)
    g.add_node("test", test)
    g.add_edge(START, "check_case")
    g.add_conditional_edges("check_case", lambda s: END if s["result"].status else "explore", ["explore", END])
    g.add_conditional_edges("explore", lambda s: END if s["result"].status else "write", ["write", END])
    g.add_edge("write", "test")
    g.add_edge("test", END)
    return g.compile()


def report(results: list[ScriptResult], warnings: list[str], xlsx: Path, model: str) -> str:
    """What was made, how sure the agent is, and what a person must look at (later: the PR text)."""
    count = {s: sum(r.status == s for r in results) for s in dict.fromkeys(r.status for r in results)}
    out = [f"# Script run {datetime.now():%Y-%m-%d %H:%M}", "", f"- Test cases: {xlsx}", f"- Model: {model}",
           "- Result: " + (", ".join(f"{n} {s.lower()}" for s, n in count.items()) or "no test case is marked Yes"), "",
           "| Test case | Status | Confidence | Script |", "|---|---|---|---|"]
    out += [f"| {r.case.id} {r.case.title} | {r.status} | {r.confidence if r.run and r.script else '-'} | {r.script or '-'} |"
            for r in results]
    for r in results:
        out += ["", f"## {r.case.id} {r.case.title}", ""]
        if r.case.status and r.case.status != "Draft":
            out.append(f"- The test case is marked **{r.case.status}** in the Excel; read its Notes before you trust the script.")
        if r.case.basis == "Proposed":
            out.append("- Basis is Proposed: the feature is not in the app yet, so a failure is not a defect.")
        for s in r.run.steps if r.run else []:
            did = "; ".join(f"{a.kind} {a.locator} {a.value}".strip() for a in s.actions) or "look only"
            out.append(f"- Step {s.step.no} {s.step.action}: {did}. Check: {s.check_words()}")
        out += [f"- {'Lower confidence' if r.run and r.script else 'Note'}: {x}" for x in r.reasons] + [f"- **Open item {d.id}:** {d.text}" for d in r.doubts]
        if r.error:
            out += ["- Error:", "", "```", r.error, "```"]
    if warnings:
        out += ["", "## Marks that were not used", ""] + [f"- {w}" for w in warnings]
    return "\n".join(out) + "\n"


def save(results: list[ScriptResult], warnings: list[str], xlsx: Path, model: str, output: Path = Path("output")) -> Path:
    """Open items into the Excel, report into output/."""
    ran = {r.case.id for r in results if r.status not in ("Edited by a person", "Not run")}
    if ran:
        write_doubts(xlsx, ran, [d for r in results for d in r.doubts])
    path = output / f"scripts-{datetime.now():%Y-%m-%d-%H%M%S}.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text(report(results, warnings, xlsx, model))
    return path
