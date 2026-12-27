"""Agent 5 command line.

  uv run python -m retest_agent select <bug list>                            # newest output/testcases-*.xlsx
  uv run python -m retest_agent select <bug list> output/testcases-....xlsx

<bug list>: the client's fixed bugs or release notes, as .xlsx, .csv, .docx, .txt or .md.
Writes output/retest-<date>-<time>.xlsx: which test cases to run for which bug, and why. Levels 1 and 2 get Yes, level 3
waits for a person's Yes. `select` runs nothing and asks no model.

  uv run python -m retest_agent run <bug list>               # select, then run levels 1 and 2 straight away
  uv run python -m retest_agent run output/retest-....xlsx   # run what has Yes and no result yet, e.g. after your Yes for level 3
  uv run python -m retest_agent run <bug list> --env uat     # retest in another environment: automation/.env.uat

`run` writes the results into the retest Excel: per test case, and per bug "Retest passed", "Still failing" or "Not proven".
It never closes a bug and never changes the test case Excel.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from execution_agent.__main__ import newest
from rag_assistant import environment
from rag_assistant.llm import RunStopped
from retest_agent.bugs import read_bugs
from retest_agent.data import doubts, load_cases, load_requirements, ways_to_run
from retest_agent.impact import find, together
from retest_agent.run import run
from retest_agent.sheet import AUTOMATIC, LEVELS, is_selection, uncovered, write


def select(bug_list: Path, xlsx: Path, output: Path = Path("output")) -> Path:
    from testcase_agent.__main__ import _facts
    bugs = read_bugs(bug_list)
    cases, auto = load_cases(xlsx)
    requirements = load_requirements(_facts())
    impacts = [find(b, cases, requirements) for b in bugs if b.fixed]
    selected = together(impacts)
    ways, check = ways_to_run(xlsx, auto), doubts(xlsx, auto)
    path = write(output / f"retest-{datetime.now():%Y-%m-%d-%H%M%S}.xlsx", impacts, [b for b in bugs if not b.fixed], selected,
                 lambda i: ways[i], lambda i: check.get(i, ""), lambda r: requirements[r].text, xlsx)
    for i in impacts:
        count = Counter(c.level for c in i.choices)
        print(f"{i.bug.id}: {', '.join(i.requirements) or 'NOT MATCHED'}; " + ", ".join(f"level {n}: {count[n]}" for n in LEVELS))
        print("\n".join(f"  {n}" for n in i.notes), end="\n" if i.notes else "")
    if skipped := [b.id for b in bugs if not b.fixed]:
        print(f"Not fixed according to the list, so skipped: {', '.join(skipped)}")
    ready = sum(ways[s.case.id].startswith("yes") for s in selected)
    now = sum(s.level <= AUTOMATIC for s in selected)
    print(f"\n{len(selected)} test case(s): {now} marked to run, {len(selected) - now} wait for your Yes. {ready} of them can run today.")
    print(f"{len(uncovered(impacts))} impacted requirement(s) have no test case: sheet Not covered.\nExcel: {path}")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(prog="retest_agent", description="Agent 5: which test cases to run again after bug fixes.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("select", help="choose the test cases for a list of fixed bugs")
    p.add_argument("bugs", type=Path)
    p.add_argument("xlsx", type=Path, nargs="?")
    p = sub.add_parser("run", help="run the chosen test cases and report per bug")
    p.add_argument("file", type=Path, help="a bug list, or an output/retest-....xlsx")
    p.add_argument("xlsx", type=Path, nargs="?", help="the test case Excel, only with a bug list")
    p.add_argument("--headed", action="store_true", help="show the browser while Agent 3 works")
    p.add_argument("--again", action="store_true", help="also run the test cases that already have a result")
    environment.add_option(p)
    args = parser.parse_args()
    try:
        if args.command == "run":
            environment.use(args.env)  # a wrong name stops here, before anything is written
            chosen = args.file if is_selection(args.file) else select(args.file, args.xlsx or newest())
            return run(chosen, headed=args.headed, again=args.again)
        select(args.bugs, args.xlsx or newest())
        return 0
    except (ValueError, FileNotFoundError, RunStopped) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
