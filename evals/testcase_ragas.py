"""Score Agent 2's test cases with RAGAS, gemma (local) as the judge.

Run:   uv run --group eval python -W ignore evals/testcase_ragas.py [output/testcases-<stamp>.json]
       (default: the newest output/testcases-*.json)
Saves: evals/results/testcase_ragas_<date>.json and appends to testcase_ragas_history.csv

For each test case with steps:
- user_input          the test condition (what the case must test)
- retrieved_contexts  the sources Agent 2 was given: requirement, criteria, linked rows, notes,
                      reviewer comments (rebuilt the same way Agent 2 builds them)
- faithfulness        on the steps that claim a source (FSD / NOTE / REVIEW) only. ASSUMED steps
                      are not in the sources by definition; they are flagged in Open items instead.
- answer_relevancy    on the whole test case: does it test its condition?

Weak evidence (CLAUDE.md, Testing rules): gemma judges gemma. Failures are counted, not hidden.
The owner's Review column (testcase_agent report) counts more.
"""

from __future__ import annotations

import asyncio
import csv
import json
import statistics
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ragas_eval import build_metrics  # noqa: E402  (same judge setup as the Flagship #1 RAGAS run)

RESULTS = Path(__file__).parent / "results"
OUTPUT = Path("output")
METRICS = ("faithfulness", "answer_relevancy")


def contexts_for(requirement_id: str, lookup, review) -> list[str]:
    from rag_assistant.analysis import split_criteria

    facts = lookup.facts(requirement_id)
    out = [f"Requirement {facts.id}: {facts.requirement}"]
    out += [f"{c.id} ({c.source}): {c.text}" for c in split_criteria(facts)]
    section = review.sections.get(requirement_id)
    out += [f"Reviewer comment: {c}" for c in (section.comments if section else [])]
    return out


async def score(metrics, tc: dict, contexts: list[str]) -> dict:
    checked = [s for s in tc["steps"] if s["source"] != "ASSUMED"]
    full = tc["title"] + ". " + " ".join(f"Step {s['no']}: {s['action']}; expected: {s['expected']}."
                                         for s in tc["steps"])
    sourced = " ".join(f"{s['action']}: {s['expected']}." for s in checked)
    out = {"id": tc["id"], "type": tc["type"], "status": tc["status"]}
    for name, metric in metrics.items():
        started = time.perf_counter()
        try:
            if name == "faithfulness":
                if not checked:
                    out[name] = None
                    continue
                result = await metric.ascore(user_input=tc["title"], response=sourced, retrieved_contexts=contexts)
            else:
                result = await metric.ascore(user_input=tc["title"], response=full)
            out[name] = round(float(result.value), 3) if result.value is not None else None
        except Exception as e:  # judge failures are data
            out[name] = None
            out.setdefault("errors", []).append(f"{name}: {type(e).__name__}: {str(e)[:150]}")
        out[f"{name}_s"] = round(time.perf_counter() - started, 1)
    return out


async def main() -> None:
    import chromadb

    from rag_assistant.index import CHROMA_PATH, open_collection
    from rag_assistant.notes import NOTES_FILE
    from rag_assistant.requirements import FactsLookup, load_oq_links
    from rag_assistant.retrieve import Retriever
    from rag_assistant.review import ReviewFile

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else max(OUTPUT.glob("testcases-*.json"))
    cases = [tc for tc in json.loads(path.read_text())["test_cases"] if tc["steps"]]
    retriever = Retriever(open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH))), embedder=None)
    lookup = FactsLookup(retriever, load_oq_links(), notes_file=NOTES_FILE)
    review = ReviewFile()
    metrics = build_metrics()
    del metrics["context_utilization"]
    print(f"Scoring {len(cases)} test cases from {path.name}...", file=sys.stderr)

    scored = []
    for n, tc in enumerate(cases, 1):
        scored.append(await score(metrics, tc, contexts_for(tc["requirement_id"], lookup, review)))
        s = scored[-1]
        print(f"{n:2}/{len(cases)} {s['id']} " + " ".join(f"{m[:5]}={s.get(m)}" for m in METRICS)
              + (f"  ERR {len(s['errors'])}" if s.get("errors") else ""), file=sys.stderr, flush=True)

    summary = {"date": date.today().isoformat(), "source": path.name, "n": len(scored)}
    for m in METRICS:
        values = [s[m] for s in scored if s.get(m) is not None]
        summary[m] = round(statistics.mean(values), 3) if values else None
        summary[f"{m}_failed"] = sum(1 for s in scored if s.get(m) is None and any(m in e for e in s.get("errors", [])))
    print(json.dumps(summary, indent=1))
    for s in scored:
        for e in s.get("errors", [])[:1]:
            print("  judge failure:", s["id"], e)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"testcase_ragas_{summary['date']}.json").write_text(json.dumps({"summary": summary, "rows": scored}, indent=1))
    history = RESULTS / "testcase_ragas_history.csv"
    new = not history.exists()
    with open(history, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary))
        if new:
            writer.writeheader()
        writer.writerow(summary)


if __name__ == "__main__":
    asyncio.run(main())
    from rag_assistant.eval_advisor import record_run  # the eval advisor compares future changes with this run
    record_run("testcase_ragas")
