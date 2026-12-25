"""Agent 3 command line.

  uv run python -m script_agent generate                          # newest output/testcases-*.xlsx
  uv run python -m script_agent generate output/testcases-....xlsx --cases TC-FR01-01 TC-FR05-01
  uv run python -m script_agent check output/testcases-....xlsx   # what is marked, no browser, no model

Only test cases with Automation = Yes on their first row are automated. Scripts go to automation/,
questions to the Excel's Open items sheet, the report to output/scripts-<date>-<time>.md.
Model: SCRIPT_LLM_PROVIDER = ollama (default), anthropic or openai (see script_agent/config.py).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from script_agent.cases import check_case, read_cases
from script_agent.config import MAX_STEPS
from script_agent.pipeline import generate, save
from script_agent.providers import make_client


def newest() -> Path:
    files = sorted(Path("output").glob("testcases-*.xlsx"))
    if not files:
        raise ValueError("No output/testcases-*.xlsx found: run Agent 2 first")
    return files[-1]


def main() -> int:
    parser = argparse.ArgumentParser(prog="script_agent", description="Agent 3: Playwright scripts from approved test cases.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("generate", "check"):
        p = sub.add_parser(name)
        p.add_argument("xlsx", type=Path, nargs="?")
        if name == "generate":
            p.add_argument("--cases", nargs="+", default=[], help="only these test case IDs (they must be marked Yes)")
            p.add_argument("--headed", action="store_true", help="show the browser while the agent works")
            p.add_argument("--force", action="store_true", help="replace scripts a person has edited")
    args = parser.parse_args()
    try:
        xlsx = args.xlsx or newest()
        if args.command == "check":
            cases, warnings = read_cases(xlsx)
            for c in cases:
                print(f"{c.id}: {'; '.join(d.text for d in check_case(c, MAX_STEPS)) or 'ready'}")
            print("\n".join(warnings) or f"{len(cases)} test case(s) marked Yes in {xlsx}")
            return 0
        if xlsx.with_name(f"~${xlsx.name}").exists():
            raise ValueError(f"{xlsx.name} is open in Excel: close it first")
        llm = make_client()
        model = getattr(llm, "model", "") or llm.settings.model
        results, warnings, trace = generate(xlsx, llm, set(args.cases), headed=args.headed, force=args.force)
        print(f"Report: {save(results, warnings, xlsx, model)}\nTrace:  {trace}")
        return int(any(r.status in ("Failing", "Not run") for r in results))
    except (ValueError, FileNotFoundError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
