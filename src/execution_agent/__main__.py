"""Agent 3 command line.

  uv run python -m execution_agent check                       # what is marked, no browser, no model
  uv run python -m execution_agent run                         # newest output/testcases-*.xlsx
  uv run python -m execution_agent run output/testcases-....xlsx --cases TC-FR01-01 --headed

  uv run python -m execution_agent run --env uat               # another environment: automation/.env.uat

  uv run python -m execution_agent write 2026-12-27-002002    # put the results of an earlier run into the Excel

Only test cases with Functional_Execution = Yes on every step run. Screenshots and the report go to
output/execution/<run time>/, every result to data/execution/runs.jsonl. The run's results go into the Excel (Execution Date, Result,
Status); a result a person entered is never replaced. --no-excel leaves the Excel alone.
Model and login details: the same settings as the script agent.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from execution_agent.cases import read_marked
from execution_agent.pipeline import run_cases
from execution_agent.excel import write_results
from execution_agent.results import HISTORY, save
from execution_agent.verdict import NOT_RUN
from rag_assistant import environment
from rag_assistant.llm import RunStopped
from rag_assistant.providers import spent
from script_agent.config import Site, TestData
from script_agent.learn import read_lines
from script_agent.providers import make_client


def newest() -> Path:
    files = sorted(f for f in Path("output").glob("testcases-*.xlsx"))
    if not files:
        raise ValueError("No output/testcases-*.xlsx found: run Agent 2 first")
    return files[-1]


def write(run: str) -> int:
    records = [r for r in read_lines(HISTORY) if r["run"] == run]
    if not records:
        raise ValueError(f"There is no run {run} in {HISTORY}")
    xlsx = Path(records[0]["xlsx"])
    try:
        written, notes = write_results(xlsx, records)
    except ValueError as e:
        raise ValueError(f"{e}\nThe results are kept. Put them into the Excel later:  uv run python -m execution_agent write {run}") from e
    print("\n".join([f"Excel:  {written} result(s) written to {xlsx}", *(f"  {n}" for n in notes)]))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="execution_agent", description="Agent 3: executes the marked test cases in a browser.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "check"):
        p = sub.add_parser(name)
        p.add_argument("xlsx", type=Path, nargs="?")
        if name == "run":
            p.add_argument("--cases", nargs="+", default=[], help="only these test case IDs (they must be marked)")
            p.add_argument("--headed", action="store_true", help="show the browser while the agent works")
            p.add_argument("--no-excel", action="store_true", help="only the report and the history")
            environment.add_option(p)
    p = sub.add_parser("write", help="put the results of an earlier run into its Excel")
    p.add_argument("run", help="the run time, as in output/execution/<run time>")
    args = parser.parse_args()
    try:
        if args.command == "write":
            return write(args.run)
        xlsx = args.xlsx or newest()
        if xlsx.with_name(f"~${xlsx.name}").exists():
            if args.command == "run" and not args.no_excel:
                raise ValueError(f"{xlsx.name} is open in Excel: save and close it first")
            print(f"Note: {xlsx.name} is open in Excel; marks you have not saved are not seen.")
        if args.command == "check":
            marked = read_marked(xlsx)
            for m in marked:
                print(f"{m.case.id}: {m.problem or 'ready'}")
            print(f"{len(marked)} test case(s) marked in {xlsx}")
            return 0
        environment.use(args.env)
        llm = make_client()
        results, warnings, folder = run_cases(xlsx, llm, set(args.cases), headed=args.headed)
        print(f"Report: {save(results, warnings, xlsx, llm.model, folder, TestData.load(), Site.load().where)}\n{spent()}")
        if results and not args.no_excel:
            write(folder.name)
        return int(any(r.status == NOT_RUN for r in results))  # a Fail is a result, not an error of this program
    except (ValueError, FileNotFoundError, RunStopped) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
