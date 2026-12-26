"""Agent 2 command line.

  uv run python -m testcase_agent update output/testcases-....xlsx --author "Asha" --role PO
      # ONE command after the Open items are answered: answers (Status Resolved) -> re-analysis ->
      # updated test cases written into the same Excel (see testcase_agent/update.py)
  uv run python -m testcase_agent generate all                    # every approved requirement (R-A17)
  uv run python -m testcase_agent generate "FR-24 FR-06 FR-26"   # or some IDs, or a section
  uv run python -m testcase_agent generate "FR-24" --domain none  # without the domain view
  uv run python -m testcase_agent import output/testcases-....xlsx --author "Asha" --role PO
  uv run python -m testcase_agent check-data output/testcases-....xlsx   # records changed since? (R-Q08)
  uv run python -m testcase_agent report
  uv run python -m testcase_agent next ["3.5 Cart"]    # what each requirement needs next

generate writes output/testcases-<date>-<time>.xlsx and .json, and the coverage report
output/coverage-<date>-<time>.xlsx. Requirements that are not
approved in data/review/analysis_review.md get only an "awaiting review" Open item.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

OUTPUT = Path("output")
LLM_CACHE = Path("data/llm_cache/testcase_agent.jsonl")


def _facts(llm=None):
    """llm=None: the stored open question links are used, with no model call (R-A39)."""
    import chromadb

    from rag_assistant.index import CHROMA_PATH, open_collection
    from rag_assistant.notes import NOTES_FILE
    from rag_assistant.oq_links import build_lookup
    from rag_assistant.retrieve import Retriever

    retriever = Retriever(open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH))), embedder=None)
    return build_lookup(retriever, llm, NOTES_FILE)


def app_name(facts) -> str:
    """'Shop demo app software requirements' -> 'Shop demo app' (override with --app)."""
    title = next((m.get("title", "") for m in facts.r.metas.values() if m.get("title")), "")
    for suffix in (" software requirements", " requirements"):
        if title.lower().endswith(suffix):
            return title[: -len(suffix)]
    return title


def main() -> None:
    parser = argparse.ArgumentParser(prog="testcase_agent", description="Agent 2: test cases from approved analyses.")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("target", help='"all", IDs or a section, e.g. "FR-24 FR-26" or "3.5 Cart"')
    gen.add_argument("--app", default="", help="Name of the Application column (default: from the FSD title)")
    gen.add_argument("--template", type=Path, default=None, help="team template (default: docs/tc_template.xlsx)")
    gen.add_argument("--domain", default=None, help="domain view file in domains/ (default: config DOMAIN; 'none' = off)")
    gen.add_argument("--fresh", action="store_true", help="ask the model again instead of replaying cached replies")
    imp = sub.add_parser("import")
    imp.add_argument("xlsx", type=Path)
    imp.add_argument("--author", required=True)
    imp.add_argument("--role", required=True, choices=["PO", "Developer", "Tester"])
    upd = sub.add_parser("update", help="answers in the Excel -> updated test cases in the same Excel")
    upd.add_argument("xlsx", type=Path)
    upd.add_argument("--author", required=True)
    upd.add_argument("--role", required=True, choices=["PO", "Developer", "Tester"])
    upd.add_argument("--app", default="", help="Name of the Application column (default: from the FSD title)")
    upd.add_argument("--domain", default=None, help="domain view file in domains/ (default: config DOMAIN; 'none' = off)")
    upd.add_argument("--fresh", action="store_true", help="ask the model again instead of replaying cached replies")
    chk = sub.add_parser("check-data", help="are the records in the Test Data column still in the test database?")
    chk.add_argument("xlsx", type=Path)
    sub.add_parser("report")
    sub.add_parser("next").add_argument("target", nargs="?", default="")
    args = parser.parse_args()

    from testcase_agent import feedback, register

    if args.command == "report":
        print(feedback.report())
        return
    if args.command == "update":
        _update(args)
        return
    if args.command == "check-data":
        _check_data(args.xlsx)
        return
    facts = _facts()
    if args.command == "next":
        from testcase_agent.coverage import next_steps
        print(next_steps(facts, args.target))
        return
    if args.command == "import":
        n = feedback.store_reviews(feedback.read_reviews(args.xlsx))
        print(f"Stored {n} reviews in {feedback.FEEDBACK_FILE}")
        d = feedback.store_decisions(args.xlsx)
        print(f"Stored {d} decisions: accepted and edited test cases are reused next time, "
              "rejected ones are rewritten with your comment")
        lines = feedback.import_answers(args.xlsx, args.author, args.role, known_ids=set(facts.r.by_req),
                                        known_questions=set(facts.questions), register_path=register.REGISTER_FILE)
        for line in lines:
            print(line)
        if lines:
            ids = sorted({i for line in lines if " for " in line for i in line.split(" for ")[-1].split()})
            print(f"\nNext: uv run python -m rag_assistant.review analyze \"{' '.join(ids)}\" "
                  "then review and approve, then generate again.")
        print("\n" + feedback.report())
        return

    from rag_assistant.config import DOMAIN
    from rag_assistant.llm import CachedLLM
    from rag_assistant.providers import make_client, spent
    from rag_assistant.review import ReviewFile, gate
    from rag_assistant.rules import load_rules
    from rag_assistant.testdata import open_testdata
    from testcase_agent.domain import load_domain
    from testcase_agent.export import write_excel, write_json
    from testcase_agent.generate import (DECISIONS_FILE, TestCaseAgent, number_open_items,
                                         one_entry_per_question)

    data = open_testdata()  # before any model call: a wrong address stops here
    review = ReviewFile()
    approved, waiting = gate(facts.lookup(args.target), review)
    domain = load_domain(args.domain or DOMAIN)  # R-D01
    print(f"Domain view: {domain.title} ({len(domain.points)} points)" if domain else "Domain view: off")
    print(f"Test data: {len(data.queries)} queries" if data else "Test data: off (TEST_DB_URL is not set)")
    llm = make_client() if args.fresh else CachedLLM(make_client(), LLM_CACHE)  # G7
    result = TestCaseAgent(llm, load_rules(), domain=domain, decisions_file=DECISIONS_FILE, data=data).generate(approved)
    from rag_assistant.review import review_hash
    result.review_hashes = {a.analysis.facts.id: review_hash(review.sections[a.analysis.facts.id]) for a in approved}
    result.open_items = one_entry_per_question(result.open_items + waiting, facts)  # R-T19
    number_open_items(result.open_items)
    seen = register.sync_run(result.open_items)  # G6
    from testcase_agent.update import apply_review_answers
    apply_review_answers(result.open_items, review)  # answered in the review file -> Resolved
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M")
    xlsx, js = OUTPUT / f"testcases-{stamp}.xlsx", OUTPUT / f"testcases-{stamp}.json"
    app = args.app or app_name(facts)
    write_excel(result, xlsx, **({"template": args.template} if args.template else {}), application=app)
    write_json(result, js)
    from testcase_agent import coverage
    cov = OUTPUT / f"coverage-{stamp}.xlsx"
    req_rows, crit_rows = coverage.build(coverage.requirement_metadata(facts), review.sections, approved, result)
    coverage.write(cov, req_rows, crit_rows, result, {
        "Run": stamp, "Target": args.target, "Test cases file": xlsx.name,
        "Domain view": domain.title if domain else "off"})
    by_status: dict[str, int] = {}
    for tc in result.test_cases:
        by_status[tc.status] = by_status.get(tc.status, 0) + 1
    print(f"Test cases: {len(result.test_cases)} {by_status}; open items: {len(result.open_items)}; "
          f"waiting for review: {len(waiting)}")
    print(f"Open items: {seen['new']} new, {seen['still open']} still open from earlier runs, "
          f"{seen['resolved earlier']} already resolved; {len(register.still_open())} open in the register")
    if isinstance(llm, CachedLLM):
        print(f"Model calls: {llm.calls}, replayed from cache: {llm.hits} (use --fresh to ask again)")
    print(f"{spent()}\nWrote {xlsx}, {js} and {cov}")


def _check_data(xlsx: Path) -> None:
    from rag_assistant.testdata import open_testdata
    from testcase_agent.feedback import changed_data

    if (data := open_testdata()) is None:
        raise SystemExit("TEST_DB_URL is not set, so there is nothing to compare with")
    changed, checked = changed_data(xlsx, data)
    print(f"{checked} test cases with a record from the test database; {len(changed)} records changed or gone")
    if changed:
        print("\n".join(changed))
        raise SystemExit("Generate these test cases again, or restore the records, before you run their scripts.")


def _update(args) -> None:
    from rag_assistant.analysis import Analyzer
    from rag_assistant.config import DOMAIN
    from rag_assistant.llm import CachedLLM
    from rag_assistant.providers import make_client, spent
    from rag_assistant.rules import load_rules
    from rag_assistant.testdata import open_testdata
    from testcase_agent.domain import load_domain
    from testcase_agent.generate import DECISIONS_FILE, TestCaseAgent
    from testcase_agent.update import run_update

    rules = load_rules()
    data = open_testdata()
    domain = load_domain(args.domain or DOMAIN)  # R-D01
    llm = make_client() if args.fresh else CachedLLM(make_client(), LLM_CACHE)
    try:
        run_update(args.xlsx, args.author, args.role, build_facts=lambda: _facts(make_client()),  # R-A39
                   make_analyzer=lambda facts: Analyzer(facts, make_client(), rules, data=data),
                   make_agent=lambda: TestCaseAgent(llm, rules, domain=domain, decisions_file=DECISIONS_FILE,
                                                    data=data),
                   application=args.app or app_name(_facts()), say=lambda line: print(line, flush=True))
    except (RuntimeError, FileNotFoundError) as e:
        raise SystemExit(str(e))
    print(spent())


def cli() -> None:
    from rag_assistant.llm import RunStopped
    try:
        main()
    except ValueError as e:  # a setting is missing or wrong
        raise SystemExit(f"Error: {e}")
    except RunStopped as e:
        raise SystemExit(f"{e}\nThe replies so far are kept in {LLM_CACHE}: the same command replays them and goes on.")


if __name__ == "__main__":
    cli()
