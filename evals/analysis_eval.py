"""Analysis eval: gemma's RAW analysis (before any reviewer edits) against the golden set.

Run:   uv run python evals/analysis_eval.py
Saves: evals/results/analysis_<date>.json and analysis_<date>_review.md (for a hand check).

The golden file (evals/testcase_golden.md) is the answer key. Only requirements marked
reviewed: yes count. No agent reads it.

Metrics, all plain code:
- criterion recall   share of the golden set's criteria (AC1, GAP-04, ...) the agent covered
- matched            golden conditions the agent also wrote (word-overlap match, same criterion)
- missed             golden conditions the agent did not write
- extra              agent conditions not in the golden set: candidates for "unnecessary"
- status agreement   for matched pairs, same status (Draft / Blocked / Needs clarification)
- blocked recall     golden Blocked conditions the agent also Blocked (no invented results)

Matching by word overlap is approximate. The review file lists every pair so the owner
can check the matches by hand; the README reports both.
"""

from __future__ import annotations

import json
import re
import statistics
from datetime import date
from pathlib import Path

import chromadb

from rag_assistant.analysis import Analyzer, parse_lines
from rag_assistant.index import CHROMA_PATH, open_collection
from rag_assistant.eval_advisor import record_run, result_name
from rag_assistant.providers import make_client
from rag_assistant.notes import NOTES_FILE
from rag_assistant.oq_links import build_lookup
from rag_assistant.retrieve import Retriever
from rag_assistant.review import parse
from rag_assistant.rules import load_rules

GOLDEN = Path(__file__).parent / "testcase_golden.md"
RESULTS = Path(__file__).parent / "results"
MATCH_AT = 0.3  # Jaccard word overlap needed to call two conditions the same
STOP = {"a", "an", "the", "is", "are", "of", "to", "in", "on", "for", "and", "or", "with", "when",
        "be", "it", "its", "that", "this", "as", "at", "by", "one", "user"}


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


def similarity(a: str, b: str) -> float:
    wa, wb = words(a), words(b)
    return len(wa & wb) / len(wa | wb) if wa | wb else 0.0


def golden_status(depends: str, condition: str) -> str:
    if depends not in ("none", "", "clarify"):
        return "Blocked"
    if depends == "clarify" or "UNDEFINED" in condition.upper():
        return "Needs clarification"
    return "Draft"


def match(golden: list[dict], agent: list) -> tuple[list[tuple[dict, object, float]], list[dict], list]:
    """Greedy best-first matching within the same criterion."""
    pairs = sorted(((similarity(g["condition"], a.condition), gi, ai)
                    for gi, g in enumerate(golden) for ai, a in enumerate(agent)
                    if g["covers"].upper() == a.covers.upper()), reverse=True)
    used_g, used_a, matched = set(), set(), []
    for score, gi, ai in pairs:
        if score < MATCH_AT or gi in used_g or ai in used_a:
            continue
        used_g.add(gi)
        used_a.add(ai)
        matched.append((golden[gi], agent[ai], round(score, 2)))
    missed = [g for i, g in enumerate(golden) if i not in used_g]
    extra = [a for i, a in enumerate(agent) if i not in used_a]
    return matched, missed, extra


def main() -> None:
    sections = {k: v for k, v in parse(GOLDEN.read_text()).items() if v.reviewed}
    retriever = Retriever(open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH))), embedder=None)
    lookup = build_lookup(retriever, None, NOTES_FILE)
    analyzer = Analyzer(lookup, make_client(), load_rules(), trace_dir=Path("data/eval_traces"))

    rows, review = [], [f"# Analysis eval {date.today()}: {analyzer.llm.model} (raw) vs golden\n",
                        "Check each match by hand: is it really the same condition?\n"]
    for req_id, section in sections.items():
        parsed, _, _ = parse_lines("\n".join(section.lines))
        golden = [dict(p, status=golden_status(p["depends"], p["condition"])) for p in parsed]
        result = analyzer.analyze_one(lookup.facts(req_id))
        matched, missed, extra = match(golden, result.conditions)
        g_cov = {g["covers"].upper() for g in golden}
        a_cov = {c.covers.upper() for c in result.conditions}
        g_blocked = [g for g in golden if g["status"] == "Blocked"]
        blocked_hit = sum(1 for g, a, _ in matched if g["status"] == "Blocked" and a.status == "Blocked")
        row = {
            "id": req_id, "golden": len(golden), "agent": len(result.conditions),
            "criterion_recall": round(len(g_cov & a_cov) / len(g_cov), 2) if g_cov else 1.0,
            "matched": len(matched), "missed": len(missed), "extra": len(extra),
            "status_agree": round(sum(g["status"] == a.status for g, a, _ in matched) / len(matched), 2) if matched else None,
            "blocked_recall": round(blocked_hit / len(g_blocked), 2) if g_blocked else None,
            "seconds": result.timings.get("total_s"),
        }
        rows.append(row)
        review.append(f"\n## {req_id}  (golden {row['golden']}, agent {row['agent']})")
        for g, a, score in matched:
            flag = "" if g["status"] == a.status else f"   ⚠ status golden {g['status']} / agent {a.status}"
            review.append(f"- MATCH {score}: golden «{g['condition']}» = agent «{a.condition}»{flag}")
        review += [f"- MISSED: «{g['condition']}» ({g['status']})" for g in missed]
        review += [f"- EXTRA: «{a.condition}» ({a.status}; why: {a.why})" for a in extra]

    def avg(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return round(statistics.mean(vals), 2) if vals else None

    total = {k: sum(r[k] for r in rows) for k in ("golden", "agent", "matched", "missed", "extra")}
    summary = {"date": str(date.today()), "model": analyzer.llm.model, "requirements": len(rows),
               **total, "criterion_recall": avg("criterion_recall"), "status_agree": avg("status_agree"),
               "blocked_recall": avg("blocked_recall"),
               "extra_share": round(total["extra"] / total["agent"], 2) if total["agent"] else None,
               "median_s": statistics.median(r["seconds"] for r in rows)}

    print(f"{'id':8} {'gold':>4} {'agent':>5} {'cov':>5} {'match':>5} {'miss':>4} {'extra':>5} {'status':>6} {'block':>5}")
    for r in rows:
        print(f"{r['id']:8} {r['golden']:4} {r['agent']:5} {r['criterion_recall']:5} {r['matched']:5} "
              f"{r['missed']:4} {r['extra']:5} {str(r['status_agree']):>6} {str(r['blocked_recall']):>5}")
    print(json.dumps(summary, indent=1))
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{result_name('analysis')}.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    (RESULTS / f"{result_name('analysis')}_review.md").write_text("\n".join(review) + "\n")
    record_run("analysis_eval", {"criterion recall": summary["criterion_recall"], "status agreement": summary["status_agree"],
                                 "blocked recall": summary["blocked_recall"], "extra conditions": summary["extra_share"]})


if __name__ == "__main__":
    main()
