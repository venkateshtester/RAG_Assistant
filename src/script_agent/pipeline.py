"""The whole run: Excel -> checks -> browser -> script -> review -> two test runs -> report (Coordinate)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from execution_agent.files import FileSteps
from rag_assistant.config import GRAPH_LIMITS
from rag_assistant.llm import LLMError, RunStopped
from rag_assistant.providers import spent, without_keys
from script_agent.bdd import Steps, edited_by_person, scenario_of, script_text, slug, tag_of, without
from script_agent.cases import AutoCase, Doubt, check_case, read_cases, write_doubts
from script_agent.config import AUTOMATION, MAX_STEPS, Site, TestData
from script_agent.explore import CaseRun, Explorer
from script_agent.learn import Library, add_line, read_lines
from script_agent.mcp import Browser, BrowserError
from script_agent.passed import not_passed
from script_agent.write import Pages, action_code, code_review, digest, feature_path, key_action, save_script, scenario_text

TRACES = Path("data/traces")
ORIGINALS = Path("data/script_runs")  # what the agent wrote, to compare with a person's corrections later


class ScriptExplorer(FileSteps, Explorer):
    """The explorer, and steps about a downloaded file with the same rules as the execution agent (R-S41)."""

    difference = ""

    def __init__(self, *args, folder: Path):
        super().__init__(*args)
        self.folder = folder  # where the downloaded files are kept

    def run(self, case: AutoCase) -> CaseRun:
        run = super().run(case)
        run.notes += [n for f in self.found.values() for n in f.notes]
        return run


@dataclass
class ScriptResult:
    case: AutoCase
    status: str = ""  # Passing | Incomplete | Failing | Clarification | Possible defect | Edited by a person | Not executed | Not run
    script: Path | None = None
    script_hash: str = ""  # of the script this run wrote and tested
    confidence: int = 0
    reasons: list[str] = field(default_factory=list)  # why the confidence is below 100
    doubts: list[Doubt] = field(default_factory=list)
    run: CaseRun | None = None
    error: str = ""
    kept: bool = False  # nothing changed: the script on disk was only run again (R-S30)


def case_hash(case: AutoCase) -> str:
    """Changes when anything the agent reads in the test case changes, the Tester's answers included."""
    return digest(json.dumps(asdict(case), sort_keys=True))


def confidence(run: CaseRun, findings: list[str], status: str) -> tuple[int, list[str]]:
    """100 minus a fixed amount per known weakness. A guide for the reviewer, not a probability."""
    minus = [(20, f"step {s.step.no} has no check") for s in run.steps if not s.checks]
    minus += [(20, f"step {s.step.no} does not check: {', '.join(s.missing)}") for s in run.steps if s.checks and s.missing]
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
                          env={**without_keys(dict(os.environ)), "FORCE_COLOR": "0", "FILE_CHECK_PYTHON": sys.executable})


def type_check(root: Path) -> str:
    r = _npx(["tsc", "--noEmit"], root)
    return "" if r.returncode == 0 else (r.stdout or r.stderr).strip()[:600]


def run_script(script: Path, case_id: str, root: Path, times: int = 2, extra: Path | None = None) -> str:
    """Run the scenario of a test case twice in a fresh browser (R-S11). Returns the error, or '' when it passed every time.
    `extra` is one more file with step definitions, for the proof run."""
    out = root / "test-results" / "agent-run.json"
    out.parent.mkdir(exist_ok=True)
    for _ in range(times):
        out.unlink(missing_ok=True)
        r = _npx(["cucumber-js", str(script.relative_to(root)), "--tags", tag_of(case_id), "--profile", "agent", "--format", f"json:{out.relative_to(root)}",
                  *(["--require", str(extra.relative_to(root))] if extra else [])], root)
        try:
            features = json.loads(out.read_text())
        except (FileNotFoundError, ValueError):
            return (r.stderr or r.stdout).strip()[:600] or "cucumber gave no report"
        finally:
            out.unlink(missing_ok=True)  # it can hold what was typed
        if error := first_error(features):
            return error
        if r.returncode:
            return (r.stderr or r.stdout).strip()[:600] or "cucumber failed without a message"
    return ""


def first_error(features: list[dict]) -> str:
    """What went wrong in a Cucumber JSON report, or ''. A run without a scenario proves nothing, so it is an error."""
    steps = [s for f in features for e in f["elements"] for s in e["steps"]]
    if not steps:
        return "cucumber found no scenario to run"
    for s in steps:
        if (status := s["result"]["status"]) != "passed":
            message = s["result"].get("error_message") or f"step {status}: {s.get('name', s['keyword'].strip())}"
            return re.sub(r"\x1b\[[\d;]*m", "", message)[:600]
    return ""


# How a test fails that has seen the difference. A page that did not load, or no report at all, proves nothing.
NOTICED = re.compile(r"^(?!.*(page\.goto|net::)).*(expect\(|Timeout)", re.I | re.S)


def run_without(script: Path, case_id: str, step: int, line: str, root: Path) -> str:
    """Run a copy of the scenario once, with one action of a step taken out (R-S37). Returns its error, or '' when it still passes."""
    folder = root / ".without"  # beside steps/, so that the imports are the same
    try:
        feature, extra = without(script, case_id, step, line, folder)
        return run_script(feature, case_id, root, times=1, extra=extra)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def generate(xlsx: Path, llm, only: set[str] | None = None, root: Path = AUTOMATION, headed: bool = False,
             force: bool = False, fresh: bool = False, say=print, browser_factory=Browser, need_pass: bool = True) -> tuple[list[ScriptResult], list[str], Path]:
    """`need_pass=False` is for the eval only: its made-up test cases were never executed (R-S40)."""
    cases, warnings = read_cases(xlsx)
    refused = not_passed(xlsx) if need_pass else {}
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

    graph = build_graph(llm, site, data, root, headed, force, fresh, trace, browser_factory)
    say(f"Environment: {site.where}")
    results = []
    for case in cases:
        say(f"{case.id} {case.title}")
        start: ScriptState = {"case": case, "source": xlsx.name, "stamp": stamp, "path": feature_path(root, case),
                              "result": ScriptResult(case), "refused": refused.get(case.id, "")}
        stopped = ""
        try:
            result = graph.invoke(start, GRAPH_LIMITS)["result"]
        except RunStopped as e:  # the finished cases are kept and reported
            stopped, result = str(e), ScriptResult(case, status="Not run", error=str(e))
        results.append(result)
        trace({"event": "result", "case": case.id, "status": result.status, "confidence": result.confidence,
               "seconds": result.run.seconds if result.run else 0, "error": data.mask(result.error)})
        if not result.kept and result.status != "Not executed":  # its last record still describes it
            add_line(ORIGINALS / "runs.jsonl", {**record(result, stamp, xlsx, root, data), "env": site.label, "site": site.base_url})
        say(f"  -> {result.status}" + (f": {result.reasons[0]}" if result.status == "Not executed" else "") + (" (unchanged, only run again)" if result.kept else "") + (f", confidence {result.confidence}" if result.script else ""))
        if stopped:
            left = [c.id for c in cases[len(results):]]
            warnings.append(f"The run stopped at {case.id}: {stopped}" + (f" Not started: {', '.join(left)}" if left else ""))
            break
    return results, warnings, trace_file


def record(r: ScriptResult, stamp: str, xlsx: Path, root: Path, data: TestData) -> dict:
    """One line per test case and run: what the pull request, the review and the weekly report read."""
    return {"at": datetime.now().isoformat(timespec="seconds"), "run": stamp, "xlsx": str(xlsx), "case": r.case.id,
            "case_hash": case_hash(r.case), "type": r.case.type, "status": r.status, "confidence": r.confidence,
            "script": r.script.relative_to(root).as_posix() if r.script else "", "script_hash": r.script_hash,
            "reasons": [data.mask(x) for x in r.reasons], "doubts": [data.mask(d.text) for d in r.doubts],
            "steps": [vars(s) for s in r.case.steps]}


class ScriptState(TypedDict, total=False):
    """What the nodes of the script graph hand to each other. TestData (the login details) is kept
    out on purpose. result.error is raw Playwright text and is only masked in the trace, so do not
    switch on LangSmith (LANGSMITH_TRACING), which sends the state to its server."""
    case: AutoCase
    source: str
    stamp: str
    path: Path
    refused: str  # why it may not be automated yet
    result: ScriptResult
    findings: list[str]


def build_graph(llm, site: Site, data: TestData, root: Path, headed: bool, force: bool, fresh: bool, trace,
                browser_factory):
    """check_case -> rerun -> explore -> write -> test -> prove. A status set on the way means: stop."""
    library = Library.load()
    last = {r["case"]: r for r in read_lines(ORIGINALS / "runs.jsonl")}

    def check(s: ScriptState) -> ScriptState:
        """Code only, before a browser opens: is the case complete, and may its script be replaced, has it passed?"""
        result = s["result"]
        if s["refused"]:  # R-S40
            result.status, result.reasons = "Not executed", [s["refused"]]
        elif doubts := check_case(s["case"], MAX_STEPS):
            result.status, result.doubts = "Clarification", doubts
        elif edited_by_person(s["path"], s["case"].id) and not force:
            result.status, result.script = "Edited by a person", s["path"]
            result.reasons = ["left as it is; use --force to replace it"]
        return {"result": result}

    def rerun(s: ScriptState) -> ScriptState:
        """Same test case, same script, passed last time: run it again, about 3 s and no model (R-S30).
        If it fails now, the page has changed, so the agent explores it again."""
        result, path, old = s["result"], s["path"], last.get(s["case"].id, {})
        if (fresh or old.get("status") != "Passing" or old.get("case_hash") != case_hash(s["case"]) or not scenario_of(path, s["case"].id)
                or digest(script_text(path, s["case"].id)) != old["script_hash"]):
            return {"result": result}
        if error := run_script(path, s["case"].id, root):
            trace({"event": "old script fails", "case": s["case"].id, "error": data.mask(error)})
            if old.get("site", site.base_url) != site.base_url:  # R-S43: the environments differ, so this is no reason to rewrite it
                result.status, result.kept, result.script, result.script_hash = "Failing", True, path, old["script_hash"]
                result.error, result.confidence = data.mask(error), max(0, old["confidence"] - 50)
                result.reasons = [f"the script passed on {old['env']} and fails on {site.label}. It was not changed: is the feature or its data "
                                  f"different on {site.label}? --fresh writes the script anew for {site.label}"]
            return {"result": result}
        result.status, result.kept, result.script, result.script_hash = "Passing", True, path, old["script_hash"]
        result.confidence = old["confidence"]
        result.reasons = [*old["reasons"], f"unchanged since {old['at'][:10]}: only run again; --fresh writes it anew"]
        return {"result": result}

    def explore(s: ScriptState) -> ScriptState:
        """Run the case in the browser. Explorer has its own limits (retries, time)."""
        result = s["result"]
        try:
            with browser_factory(site, root, headed) as browser:
                run = ScriptExplorer(llm, browser, site, data, trace, library,
                                     folder=ORIGINALS / "files" / f"{slug(s['case'].id)}-{s['stamp']}").run(s["case"])
        except (BrowserError, LLMError) as e:
            result.status, result.error = "Not run", str(e)
            return {"result": result}
        result.run, result.doubts = run, run.doubts
        if run.outcome != "ready":
            result.status = "Possible defect" if run.outcome == "mismatch" else "Clarification"
            if scenario_of(s["path"], s["case"].id):
                result.reasons = [f"an older script is still there and was not changed: {s['path']}"]
        return {"result": result}

    def write(s: ScriptState) -> ScriptState:
        result, path = s["result"], s["path"]
        pages, steps = Pages(root, site), Steps(root)
        steps.forget(path, s["case"].id)
        scenario = scenario_text(result.run, pages, steps, s["source"])
        text = steps.script(scenario)
        findings = code_review(text, result.run, [data.values[n] for n in data.secret])
        pages.save()
        save_script(path, s["case"], scenario, steps, force)
        ORIGINALS.mkdir(parents=True, exist_ok=True)
        (ORIGINALS / f"{slug(s['case'].id)}-{s['stamp']}.txt").write_text(text)
        result.script, result.script_hash = path, digest(text)
        return {"result": result, "findings": findings}

    def test(s: ScriptState) -> ScriptState:
        result = s["result"]
        result.error = type_check(root) or run_script(s["path"], s["case"].id, root)
        unproven = any(not st.checks or st.missing for st in result.run.steps)  # its question is in Open items (R-S35)
        result.status = "Failing" if result.error else "Incomplete" if unproven else "Passing"
        result.confidence, result.reasons = confidence(result.run, s["findings"], result.status)
        return {"result": result}

    def prove(s: ScriptState) -> ScriptState:
        """Would the test notice if the feature did nothing? Take its last action out: it must fail (R-S37)."""
        result, run = s["result"], s["result"].run
        action = key_action(run, site.conventions["sign_in"]["lands_on"] if run.signed_in else "/")
        if action is None:
            result.reasons.append("the case only looks at the page, so there was no action to take out as a proof")
            return {"result": result}
        step = next(st.step.no for st in reversed(run.steps) if any(a is action for a in st.actions))
        started = time.monotonic()
        error = run_without(s["path"], s["case"].id, step, action_code(action, Pages(root, site)), root)
        did = data.mask(f"{action.kind} {action.locator or action.value}")
        trace({"event": "proof run", "case": s["case"].id, "without": did, "error": data.mask(error),
               "seconds": round(time.monotonic() - started, 1)})
        if not error:
            result.status, result.confidence = "Incomplete", max(0, result.confidence - 50)
            result.reasons.append(f"the script still passes without its last action ({did})")
            run.doubt("proof run", f"The script still passes when its last action is taken out ({did}), so it would not notice "
                                   "a broken feature. What is different on the page only after that action?")
        elif not NOTICED.search(error):  # not proven is not passing; no question for the Tester, only another run
            result.status = "Incomplete"
            result.reasons.append(f"the proof run without the last action ended with another error, run generate again: {data.mask(error)[:150]}")
        return {"result": result}

    g = StateGraph(ScriptState)
    g.add_node("check_case", check)
    g.add_node("rerun", rerun)
    g.add_node("explore", explore)
    g.add_node("write", write)
    g.add_node("test", test)
    g.add_node("prove", prove)
    g.add_edge(START, "check_case")
    g.add_conditional_edges("check_case", lambda s: END if s["result"].status else "rerun", ["rerun", END])
    g.add_conditional_edges("rerun", lambda s: END if s["result"].status else "explore", ["explore", END])
    g.add_conditional_edges("explore", lambda s: END if s["result"].status else "write", ["write", END])
    g.add_edge("write", "test")
    g.add_conditional_edges("test", lambda s: END if s["result"].status == "Failing" else "prove", ["prove", END])
    g.add_edge("prove", END)
    return g.compile()


def report(results: list[ScriptResult], warnings: list[str], xlsx: Path, model: str, where: str = "") -> str:
    """What was made, how sure the agent is, and what a person must look at."""
    count = {s: sum(r.status == s for r in results) for s in dict.fromkeys(r.status for r in results)}
    out = [f"# Script run {datetime.now():%Y-%m-%d %H:%M}", "", f"- Test cases: {xlsx}", *([f"- Environment: {where}"] if where else []), f"- Model: {model}", f"- {spent()}",
           "- Result: " + (", ".join(f"{n} {s.lower()}" for s, n in count.items()) or "no test case is marked Yes"), "",
           "| Test case | Status | Confidence | Feature file |", "|---|---|---|---|"]
    out += [f"| {r.case.id} {r.case.title} | {r.status} | {r.confidence if r.script and (r.run or r.kept) else '-'} | {r.script or '-'} |"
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
        out += ["", "## Warnings", ""] + [f"- {w}" for w in warnings]
    return "\n".join(out) + "\n"


def save(results: list[ScriptResult], warnings: list[str], xlsx: Path, model: str, output: Path = Path("output"), where: str = "") -> Path:
    """Open items into the Excel, report into output/."""
    ran = {r.case.id for r in results if r.status not in ("Edited by a person", "Not executed", "Not run") and not r.kept}
    if ran:
        write_doubts(xlsx, ran, [d for r in results for d in r.doubts])
    path = output / f"scripts-{datetime.now():%Y-%m-%d-%H%M%S}.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text(report(results, warnings, xlsx, model, where))
    return path
