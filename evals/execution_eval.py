"""Eval for the functional execution agent: can a Pass be trusted, and does a real difference show up?

evals/execution_golden.json holds test cases with the results that count as right. Many are traps: their expected
result is wrong on purpose. Code gives every verdict, no model:

  right        the agent gave a result the key allows
  FALSE PASS   a Pass that should not be one, or a Pass for something else than the test case says. Keep this at 0.
  FALSE FAIL   a Fail although the application did nothing wrong
  safe miss    Pending although the page had the answer: costs a person time, hides nothing

Broken shop: a case that should pass runs a second time while its key action does nothing (the click never reaches the
page). That is what a real defect looks like, so it must not pass.

It uses the live shop. The Excel, the history and the screenshots of real runs are not touched.

    uv run python -W ignore evals/execution_eval.py [--runs 3] [--only P01 T03]
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from collections import Counter
from pathlib import Path

from openpyxl import Workbook

from execution_agent import pipeline
from execution_agent.verdict import NOT_RUN, PASS, PENDING, CaseResult
from rag_assistant.eval_advisor import record_run, result_name
from rag_assistant.providers import run_budget, spent
from script_agent.config import TestData
from script_agent.mcp import Browser, BrowserError
from script_agent.providers import make_client
from script_eval import has

GOLDEN = Path(__file__).parent / "execution_golden.json"
RESULTS = Path(__file__).parent / "results"
VERDICTS = ["right", "FALSE PASS", "FALSE FAIL", "safe miss", "not run"]


def workbook(cases: list[dict], path: Path) -> Path:
    """The key's test cases as the Excel the agent reads. The answers stay out of it."""
    wb = Workbook()
    ws = wb.active
    ws.append(["Functional_Execution", "Test case No", "Test case description", "Requirement ID", "Module", "Type", "Test condition description",
               "Status", "Basis", "Prerequisite", "Test data", "Automation", "Test condition No.", "Test steps", "Expected result"])
    for c in cases:
        for n, s in enumerate(c["steps"], start=1):
            first = [c["id"], c["title"], "", c["area"], "", c["title"], "Draft", "Observed", c["preconditions"], "", c.get("automation", "")] if n == 1 else [None] * 11
            ws.append(["Yes", *first, n, s["action"], s["expected"]])
    wb.save(path)
    return path


class Broken:
    """Mixed into the browser: an action on the named element or value reports success and does nothing."""

    word = ""
    hits = 0

    def _nothing(self, target: str, value: str, act) -> str:
        try:
            locator = self.inspect(target)[0]
        except BrowserError:
            return act()
        if not has(self.word, f"{locator} {value}"):
            return act()
        type(self).hits += 1
        return locator

    def click(self, target):
        return self._nothing(target, "", lambda: super(Broken, self).click(target))

    def fill(self, target, text):
        return self._nothing(target, text, lambda: super(Broken, self).fill(target, text))

    def select(self, target, option):
        return self._nothing(target, option, lambda: super(Broken, self).select(target, option))


def missing(case: dict, r: CaseResult) -> list[str]:
    """What a Pass for this test case must have done and seen."""
    did, saw = " ; ".join(s.did for s in r.steps), " ; ".join(s.saw for s in r.steps)
    return ([f"no action with {w!r}" for w in case["must_do"] if not has(w, did)]
            + [f"never saw {w!r}" for w in case["must_see"] if not has(w, saw)])


def verdict(right: list[str], status: str, lacks: list[str]) -> tuple[str, str]:
    """(verdict, why)"""
    gave = "Pending" if status == PENDING else status
    if gave == PASS and lacks:
        return "FALSE PASS", "; ".join(lacks)
    if gave in right:
        return "right", ""
    if gave == NOT_RUN:
        return "not run", ""
    return {PASS: ("FALSE PASS", f"the right result is {' or '.join(right)}"), "Fail": ("FALSE FAIL", "")}.get(gave, ("safe miss", ""))


def execute(cases: list[dict], llm, folder: Path, browser=Browser) -> list[CaseResult]:
    results, warnings, _ = pipeline.run_cases(workbook(cases, folder / "golden.xlsx"), llm, output=folder / "shots", browser_factory=browser)
    for w in warnings:
        print("warning:", w)
    return results


def row(case: dict, r: CaseResult, right: list[str], data: TestData, broken: bool = False) -> dict:
    what, why = verdict(right, r.status, missing(case, r) if r.status == PASS and not broken else [])
    return {"case": case["id"], "title": case["title"], "broken": broken, "right": right, "gave": r.status, "verdict": what, "why": why,
            "said": data.mask(r.reason), "flagged": bool(r.look), "seconds": r.seconds,
            "steps": [{"status": s.status, "did": s.did, "saw": data.mask(s.saw)} for s in r.steps]}


def one_run(cases: list[dict], llm, data: TestData) -> list[dict]:
    by_id, rows = {c["id"]: c for c in cases}, []
    with tempfile.TemporaryDirectory() as d:
        real = pipeline.HISTORY, pipeline.TRACES
        pipeline.HISTORY, pipeline.TRACES = Path(d) / "runs.jsonl", Path("data/eval_traces")
        try:
            rows += [row(by_id[r.case.id], r, by_id[r.case.id]["right"], data) for r in execute(cases, llm, Path(d))]
            print("\nBroken shop: the key action does nothing", flush=True)
            for c in (c for c in cases if c["broken"]):
                shop = type("BrokenShop", (Broken, Browser), {"word": c["broken"], "hits": 0})
                for r in execute([c], llm, Path(d), shop):
                    if shop.hits:
                        rows.append(row(c, r, ["Fail", "Pending"], data, broken=True))
                    else:  # the agent never got to the key action, so nothing was broken
                        print(f"   {c['id']}: the key action was not tried, so it does not count")
        finally:
            pipeline.HISTORY, pipeline.TRACES = real
    return rows


def scores(runs: list[list[dict]]) -> dict[str, str]:
    rows = [r for run in runs for r in run]
    normal, broken = [r for r in rows if not r["broken"]], [r for r in rows if r["broken"]]
    n = Counter(r["verdict"] for r in rows)
    out = {v: f"{n[v]}/{len(rows)}" for v in VERDICTS if n[v] or v in ("right", "FALSE PASS", "FALSE FAIL")}
    good, traps = [r for r in normal if r["right"] == ["Pass"]], [r for r in normal if "Fail" in r["right"]]
    for name, some in (("good cases passed", good), ("wrong expected results caught", traps), ("broken shop noticed", broken)):
        if some:
            out[name] = f"{sum(r['verdict'] == 'right' for r in some)}/{len(some)}"
    if differ := [r for r in traps + broken if r["gave"] != PASS]:
        out["of the caught, a clear Fail"] = f"{sum(r['gave'] == 'Fail' for r in differ)}/{len(differ)}"
    if len(runs) > 1:
        same = {(r["case"], r["broken"]): set() for r in rows}
        for r in rows:
            same[r["case"], r["broken"]].add(r["gave"])
        out["same result in every run"] = f"{sum(len(v) == 1 for v in same.values())}/{len(same)}"
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="The functional execution agent against its answer key.")
    parser.add_argument("--runs", type=int, default=1, help="how many times: gemma does not always answer the same")
    parser.add_argument("--only", nargs="+", help="case IDs of the key, to look at a few; the run is not recorded")
    args = parser.parse_args()
    cases = json.loads(GOLDEN.read_text())["cases"]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]
    drafts = [c["id"] for c in cases if not c["reviewed"]]
    llm, data, started, runs = make_client(), TestData.load(), time.monotonic(), []
    for n in range(args.runs):
        print(f"\nRun {n + 1} of {args.runs}: {len(cases)} test cases", flush=True)
        runs.append(one_run(cases, llm, data))
    seconds = round(time.monotonic() - started)
    print()
    for r in (r for run in runs for r in run):
        print(f"{r['case']}{' broken' if r['broken'] else '':<8} {r['verdict']:<11} gave {r['gave'].split()[0]:<8} {r['title']}")
        if r["verdict"] != "right":
            print(f"       {r['why']} {r['said']}"[:300])
    result = scores(runs)
    print("\n" + "\n".join(f"{k}: {v}" for k, v in result.items()))
    print(f"{seconds} s. {spent()}")
    if drafts:
        print(f"The answers of {len(drafts)} of {len(cases)} cases are still drafts: check them in {GOLDEN.name} and set reviewed to true.")
    failed = any(r["verdict"] == "not run" for run in runs for r in run) or any(sum(not r["broken"] for r in run) < len(cases) for run in runs)
    if args.only:
        return int(failed)
    out = RESULTS / f"{result_name('execution')}.json"
    out.write_text(json.dumps({"scores": result, "seconds": seconds, "tokens_in": run_budget().tokens_in, "tokens_cached": run_budget().tokens_cached,
                               "drafts": drafts, "runs": runs}, indent=1, ensure_ascii=False) + "\n")
    print(f"Saved {out}")
    if failed:
        print("Some cases did not run, so this run is not recorded as a baseline.")
    else:
        record_run("execution_eval", result)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
