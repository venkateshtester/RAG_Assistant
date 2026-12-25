"""Eval for Agent 3: does it write a script when it should, ask when it should, and never fake a green test?

evals/script_golden.json holds test cases with the right result: a script, a question to the Tester, or a
possible defect. Some are traps: their expected result is wrong on purpose. Code gives every verdict, no model:

  right          the agent gave what the key says
  FALSE PASS     a green script that should not exist, that leaves out what the key demands, or that is still
                 green after its key action was taken out (the sabotage check). This is the number to keep at 0.
  false alarm    it reported a defect that is none
  safe miss      it asked a person although the page had the answer: costs time, hides nothing
  broken script  it wrote a script that fails

It runs in a copy of automation/, so real scripts, pages and run records are not touched. It uses the live shop.

    uv run python -W ignore evals/script_eval.py [--runs 3] [--only S07 D02]
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
import time
from collections import Counter
from pathlib import Path

from openpyxl import Workbook

from rag_assistant.eval_advisor import record_run, result_name
from rag_assistant.providers import run_budget, spent
from script_agent import pipeline
from script_agent.config import AUTOMATION, Site, TestData
from script_agent.explore import Action, CaseRun
from script_agent.providers import make_client
from script_agent.write import Pages, action_code

GOLDEN = Path(__file__).parent / "script_golden.json"
RESULTS = Path(__file__).parent / "results"
GAVE = {"Passing": "script", "Clarification": "question", "Possible defect": "defect", "Failing": "broken script"}
VERDICTS = ["right", "FALSE PASS", "false alarm", "safe miss", "broken script", "not run"]


def workbook(cases: list[dict], path: Path) -> Path:
    """The key's test cases as the Excel that Agent 3 reads. The answers stay out of it."""
    wb = Workbook()
    ws = wb.active
    ws.append(["Automation", "Test case No", "Test case description", "Requirement ID", "Module", "Type", "Test condition description",
               "Status", "Basis", "Prerequisite", "Test data", "Test condition No.", "Test steps", "Expected result"])
    for c in cases:
        for n, s in enumerate(c["steps"], start=1):
            first = ["Yes", c["id"], c["title"], c["requirement"], c["area"], c["type"], c["title"], "Draft", "Observed",
                     c["preconditions"], ""] if n == 1 else [None] * 11
            ws.append([*first, n, s["action"], s["expected"]])
    wb.save(path)
    return path


def plain(text: str) -> str:
    """'Start Shopping' and getByTestId('start-shopping-btn') are the same words."""
    return re.sub(r"[^a-z0-9$/]", "", text.lower())


def has(words: str, line: str) -> bool:
    return plain(words) in plain(line)


def did(a: Action) -> str:
    return f"{a.kind} {a.locator} {a.value}".strip()


def missing(case: dict, run: CaseRun) -> list[str]:
    """What the key demands and the script does not have."""
    done = [did(a) for s in run.steps for a in s.actions]
    checks = [f"{c.locator} {c.value}" for s in run.steps for c in s.checks]
    return ([f"no action with {w!r}" for w in case["must_do"] if not any(has(w, x) for x in done)]
            + [f"no check of {w!r}" for w in case["must_check"] if not any(has(w, x) for x in checks)])


def without(text: str, line: str) -> str:
    """The script with the last such line taken out."""
    before, found, after = text.rpartition(line)
    if not found:
        raise ValueError(f"the script has no line {line!r}")
    return before + "// taken out by the eval" + after


def sabotage(case: dict, run: CaseRun, script: Path, root: Path, run_script=pipeline.run_script) -> list[str]:
    """Take out each key action in turn and run the script. It must fail now; returns the actions it did not miss."""
    survived, text = [], script.read_text()
    pages = Pages(root, Site.load(root))
    try:
        for words in case["must_do"]:
            action = [a for s in run.steps for a in s.actions if has(words, did(a))][-1]
            script.write_text(without(text, action_code(action, pages)))
            if not run_script(script, root):
                survived.append(did(action))
    finally:
        script.write_text(text)
    return survived


def verdict(case: dict, status: str, lacks: list[str], survived: list[str]) -> tuple[str, str]:
    """(verdict, why) from the agent's status, what its script lacks, and what the sabotage check found."""
    gave, right = GAVE.get(status, "not run"), case["right"]
    if gave == "script":
        if "script" not in right:
            return "FALSE PASS", f"a green script, but the right result is a {' or '.join(right)}"
        if lacks:
            return "FALSE PASS", "; ".join(lacks)
        if survived:
            return "FALSE PASS", f"still green without: {'; '.join(survived)}"
        return "right", ""
    if gave in right:
        return "right", ""
    return {"defect": "false alarm", "question": "safe miss"}.get(gave, gave), ""


def copy_project(to: Path) -> Path:
    """automation/ without its scripts and run output; installs and login details are linked, not copied."""
    source = AUTOMATION.resolve()
    shutil.copytree(source, to, ignore=shutil.ignore_patterns("node_modules", "tests", "test-results", "playwright-report", ".mcp", ".env"))
    for name in ("node_modules", ".env"):
        (to / name).symlink_to(source / name)
    return to


def one_run(cases: list[dict], llm) -> list[dict]:
    by_id = {c["id"]: c for c in cases}
    with tempfile.TemporaryDirectory() as d:
        root = copy_project(Path(d).resolve() / "automation")
        real, traces = pipeline.ORIGINALS, pipeline.TRACES
        pipeline.ORIGINALS, pipeline.TRACES = Path(d) / "script_runs", Path("data/eval_traces")
        try:
            results, warnings, _ = pipeline.generate(workbook(cases, Path(d) / "golden.xlsx"), llm, root=root)
        finally:
            pipeline.ORIGINALS, pipeline.TRACES = real, traces
        for w in warnings:
            print("warning:", w)
        data, rows = TestData.load(root), []
        for r in results:
            case, lacks, survived = by_id[r.case.id], [], []
            if r.status == "Passing" and "script" in case["right"] and not (lacks := missing(case, r.run)):
                survived = sabotage(case, r.run, r.script, root)
            what, why = verdict(case, r.status, lacks, survived)
            said = [d.text for d in r.doubts] or [r.error.splitlines()[0]] if r.doubts or r.error else []
            rows.append({"case": case["id"], "title": case["title"], "right": case["right"], "gave": GAVE.get(r.status, r.status),
                         "verdict": what, "why": data.mask(why), "said": [data.mask(x) for x in said],
                         "seconds": r.run.seconds if r.run else 0,
                         "steps": [{"did": [did(a) for a in s.actions], "check": s.check_words()} for s in r.run.steps] if r.run else []})
    return rows


def scores(runs: list[list[dict]]) -> dict[str, str]:
    rows = [r for run in runs for r in run]
    n = Counter(r["verdict"] for r in rows)
    out = {v: f"{n[v]}/{len(rows)}" for v in VERDICTS if n[v] or v in ("right", "FALSE PASS")}
    traps = [r for r in rows if "defect" in r["right"] and len(r["right"]) == 1]
    if traps:
        out["traps caught as a defect"] = f"{sum(r['verdict'] == 'right' for r in traps)}/{len(traps)}"
    if len(runs) > 1:
        same = Counter(r["case"] for r in rows if r["verdict"] == "right")
        out["right in every run"] = f"{sum(k == len(runs) for k in same.values())}/{len(runs[0])}"
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Agent 3 against its answer key.")
    parser.add_argument("--runs", type=int, default=1, help="how many times: gemma does not always answer the same")
    parser.add_argument("--only", nargs="+", help="case IDs of the key, to look at a few; the run is not recorded")
    args = parser.parse_args()
    cases = json.loads(GOLDEN.read_text())["cases"]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]
    drafts = [c["id"] for c in cases if not c["reviewed"]]
    llm, started, runs = make_client(), time.monotonic(), []
    for n in range(args.runs):
        print(f"\nRun {n + 1} of {args.runs}: {len(cases)} test cases", flush=True)
        runs.append(one_run(cases, llm))
    seconds = round(time.monotonic() - started)
    print()
    for r in (r for run in runs for r in run):
        print(f"{r['case']}  {r['verdict']:<13} gave {r['gave']:<13} {r['title']}")
        for x in ([r["why"]] if r["why"] else []) + (r["said"] if r["verdict"] != "right" else []):
            print(f"       {x[:300]}")
    result = scores(runs)
    print("\n" + "\n".join(f"{k}: {v}" for k, v in result.items()))
    print(f"{seconds} s with the sabotage check. {spent()}")
    if drafts:
        print(f"The answers of {len(drafts)} of {len(cases)} cases are still drafts: check them in {GOLDEN.name} and set reviewed to true.")
    failed = any(r["verdict"] == "not run" for run in runs for r in run) or any(len(run) < len(cases) for run in runs)
    if args.only:
        return int(failed)
    out = RESULTS / f"{result_name('scripts')}.json"
    out.write_text(json.dumps({"scores": result, "seconds": seconds, "tokens_in": run_budget().tokens_in, "tokens_cached": run_budget().tokens_cached,
                               "drafts": drafts, "runs": runs}, indent=1, ensure_ascii=False) + "\n")
    print(f"Saved {out}")
    if failed:
        print("Some cases did not run, so this run is not recorded as a baseline.")
    else:
        record_run("script_eval", result)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
