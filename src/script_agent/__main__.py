"""Agent 4 command line.

  uv run python -m script_agent generate                          # newest output/testcases-*.xlsx
  uv run python -m script_agent generate output/testcases-....xlsx --cases TC-FR01-01 TC-FR05-01
  uv run python -m script_agent generate --fresh                  # also rewrite scripts of unchanged test cases
  uv run python -m script_agent generate --env uat                # another environment: automation/.env.uat (review too)
  uv run python -m script_agent check output/testcases-....xlsx   # what is marked, no browser, no model

  uv run python -m script_agent pr                                # preview the pull request; --open opens it
  uv run python -m script_agent review TC-FR01-01 accepted        # or minor-edit / rewrite, --reason "..."
  uv run python -m script_agent examples                          # the example library; --refresh rebuilds it now
  uv run python -m script_agent report                            # last 7 days; --days 30

Only test cases with Automation = Yes on their first row and a reviewed Pass are automated: the Pass of the execution
agent with Accepted in Execution_Review, or a Pass a person entered. Scripts go to automation/,
questions to the Excel's Open items sheet, the report to output/scripts-<date>-<time>.md.
Model: local gemma by default; Claude or OpenAI: see rag_assistant/providers.py.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from github import GithubException

from rag_assistant import environment
from rag_assistant.llm import RunStopped
from rag_assistant.providers import spent
from script_agent.cases import check_case, read_cases
from script_agent.config import AUTOMATION, MAX_STEPS, Site, TestData
from script_agent.learn import REFRESH_EVERY, TAGS, refresh, tag
from script_agent.passed import not_passed
from script_agent.pipeline import generate, run_script, save, type_check
from script_agent.pr import connect, github_files, make_plan, open_pr
from script_agent.providers import make_client
from script_agent.weekly import weekly


def newest() -> Path:
    files = sorted(Path("output").glob("testcases-*.xlsx"))
    if not files:
        raise ValueError("No output/testcases-*.xlsx found: run Agent 2 first")
    return files[-1]


def write_output(name: str, text: str) -> Path:
    path = Path("output") / f"{name}-{datetime.now():%Y-%m-%d-%H%M%S}.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    return path


def pull_request(xlsx: Path, really: bool) -> int:
    repo = connect(write=really)
    plan = make_plan(xlsx, github_files(repo), TestData.load(), read=lambda p: repo.get_contents(p).decoded_content.decode())
    preview = write_output("pr", f"# {plan.title}\n\n{plan.body}")
    for message, files in plan.commits:
        print(f"commit: {message}\n" + "\n".join(f"  {p}" for p in files))
    print(f"PR text: {preview}")
    if not really:
        print("Preview only: nothing was sent. Add --open to open the draft pull request.")
        return 0
    url, branch = open_pr(repo, plan)
    print(f"Opened: {url}\nTo correct a script on that branch (your local copies go to the stash first):\n"
          f"  git fetch && git stash push -u -- {AUTOMATION} && git switch {branch}")
    return 0


def review(case: str, value: str, reason: str) -> int:
    event = tag(case, value, reason, TestData.load(), lambda p, c: type_check(AUTOMATION) or run_script(p, c, AUTOMATION))
    print(f"Stored: {case} {value}, {len(event['examples'])} example(s) for the library")
    for u in event["untaught"]:
        print(f"  not learnable, the agent has no such line: {u}")
    library, rebuilt = refresh()
    if rebuilt:
        print(f"{REFRESH_EVERY} tags reached: the library now has {len(library.examples)} example(s)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="script_agent", description="Agent 4: Playwright scripts from approved test cases.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("generate", "check"):
        p = sub.add_parser(name)
        p.add_argument("xlsx", type=Path, nargs="?")
        if name == "generate":
            p.add_argument("--cases", nargs="+", default=[], help="only these test case IDs (they must be marked Yes)")
            p.add_argument("--headed", action="store_true", help="show the browser while the agent works")
            p.add_argument("--force", action="store_true", help="replace scripts a person has edited")
            p.add_argument("--fresh", action="store_true", help="write every script anew, also for unchanged test cases")
            p.add_argument("--pr", action="store_true", help="open the draft pull request after the run")
            environment.add_option(p)
    p = sub.add_parser("pr", help="preview the pull request; --open opens it")
    p.add_argument("xlsx", type=Path, nargs="?")
    p.add_argument("--open", action="store_true", help="really open it on GitHub (needs GITHUB_TOKEN)")
    p = sub.add_parser("review", help="tag a script after you looked at it")
    p.add_argument("case")
    p.add_argument("tag", choices=TAGS)
    p.add_argument("--reason", default="", help="what was wrong, in your words")
    environment.add_option(p)  # a corrected script is run before it is stored
    p = sub.add_parser("examples", help="the example library")
    p.add_argument("--refresh", action="store_true", help=f"rebuild it now, not only every {REFRESH_EVERY} tags")
    p = sub.add_parser("report", help="weekly generation report")
    p.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    try:
        environment.use(getattr(args, "env", None))
        if args.command == "review":
            return review(args.case, args.tag, args.reason)
        if args.command == "examples":
            library, _ = refresh(force=args.refresh)
            for e in library.examples:
                print(f"{e['case']} step {e['step']} ({e['type']}, {e['kind']}): {' ; '.join(e['not'])}  ->  {' ; '.join(e['better'])}")
            print(f"{len(library.examples)} example(s), built from {library.events} tag(s)")
            return 0
        if args.command == "report":
            text = weekly(make_client(), args.days) + f"\n{spent()}\n"
            print(f"{text}\nSaved: {write_output('scripts-weekly', text)}")
            return 0
        xlsx = args.xlsx or newest()
        if args.command == "pr":
            return pull_request(xlsx, args.open)
        if args.command == "check":
            cases, warnings = read_cases(xlsx)
            refused = not_passed(xlsx)
            for c in cases:
                print(f"{c.id}: {refused.get(c.id) or '; '.join(d.text for d in check_case(c, MAX_STEPS)) or 'ready'}")
            print("\n".join(warnings) or f"{len(cases)} test case(s) marked Yes in {xlsx}")
            return 0
        if xlsx.with_name(f"~${xlsx.name}").exists():
            raise ValueError(f"{xlsx.name} is open in Excel: close it first")
        if args.pr:
            connect(write=True)  # a missing token shows before the long run, not after it
        llm = make_client()
        model = llm.model
        results, warnings, trace = generate(xlsx, llm, set(args.cases), headed=args.headed, force=args.force, fresh=args.fresh)
        print(f"Report: {save(results, warnings, xlsx, model, where=Site.load().where)}\nTrace:  {trace}\n{spent()}")
        if args.pr:
            pull_request(xlsx, really=True)
        return int(any(r.status in ("Failing", "Not run") for r in results))
    except (ValueError, FileNotFoundError, RunStopped) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    except GithubException as e:
        print(f"GitHub refused: {e.status} {(e.data or {}).get('message', '') if isinstance(e.data, dict) else e.data}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
