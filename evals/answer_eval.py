"""Step 3 eval: answer the 50 golden questions and check the answer rules with plain code.

Run:  uv run python evals/answer_eval.py              RAG (about 10 minutes on this Mac)
      uv run python evals/answer_eval.py --mode full  whole document in every prompt, no search
Saves: evals/results/answers_<mode>_<date>.json        all answers, contexts, checks, timings
       evals/results/answers_<mode>_<date>_review.md   10 answers for YOU to check by hand

--mode full is the baseline CLAUDE.md asks for after Step 3: is RAG better than simply
sending the whole document? It needs num_ctx 16384 (the document is ~9,700 tokens).

Code checks (objective, from docs/scope.md success measures):
- refusal       out-of-scope questions get the refusal; in-scope ones do not (false refusal)
- undecided     open-question questions are answered as undecided
- citations     expected ids that were cited; ids cited but never retrieved
- proposed      how often code had to add the "proposed" note (the model forgot)
The verifier (gemma checking gemma) is reported separately: it is weak evidence.
"""

from __future__ import annotations

import json
import random
import statistics
import sys
from datetime import date
from pathlib import Path

from rag_assistant.eval_advisor import record_run, result_name
from rag_assistant.answer import EVAL_TRACE_DIR, Assistant, load_assistant
from rag_assistant.retrieve import Hit

GOLDEN = Path(__file__).parent / "golden.jsonl"
RESULTS = Path(__file__).parent / "results"


class AllChunksRetriever:
    """'Retrieval' that returns the whole document, in document order (the baseline)."""

    def __init__(self, collection):
        d = collection.get(include=["documents", "metadatas"])
        self.hits = [Hit(i, t, m, 1.0) for i, t, m in zip(d["ids"], d["documents"], d["metadatas"])]
        self.metas = {h.chunk_id: h.metadata for h in self.hits}
        self.texts = {h.chunk_id: h.text for h in self.hits}

    def search(self, question, **kwargs):
        return self.hits


def full_document_assistant() -> Assistant:
    import chromadb

    from rag_assistant.index import CHROMA_PATH, open_collection
    from rag_assistant.providers import make_client

    collection = open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH)))
    return Assistant(AllChunksRetriever(collection), make_client(min_ctx=16384, timeout_s=300), trace_dir=EVAL_TRACE_DIR)


def check(q: dict, r, texts: dict[str, str]) -> dict:
    cited = [c.id for c in r.citations]
    in_scope = bool(q["expected"])
    return {
        "qid": q["qid"], "type": q["type"], "question": q["question"],
        "status": r.status, "answer": r.answer, "cited": cited, "expected": q["expected"],
        "refusal_ok": (r.status == "out_of_scope") != in_scope,
        "false_refusal": in_scope and r.status == "out_of_scope",
        "undecided_ok": (r.status == "undecided" or "undecided" in r.answer.lower())
                        if q["type"] == "open_question" else None,
        "citation_recall": (sum(e in cited for e in q["expected"]) / len(q["expected"])) if in_scope else None,
        "invented_ids": any("not retrieved" in w for w in r.warnings),
        "proposed_note_added": any("Proposed note" in w for w in r.warnings),
        "verified": r.verified,
        "unsupported": [c.claim for c in r.checks if not c.supported],
        "warnings": r.warnings, "timings": r.timings,
        "contexts": [texts[i] for i in r.retrieved_ids if i in texts],  # what the model read (RAGAS)
    }


def rate(rows: list[dict], key: str) -> str:
    values = [r[key] for r in rows if r[key] is not None]
    return f"{sum(values) / len(values):.2f} (n={len(values)})" if values else "n/a"


def main() -> None:
    questions = [json.loads(line) for line in GOLDEN.read_text().splitlines() if line.strip()]
    mode = sys.argv[sys.argv.index("--mode") + 1] if "--mode" in sys.argv else "rag"
    if mode == "full":
        assistant = full_document_assistant()
    else:
        assistant = load_assistant(trace_dir=EVAL_TRACE_DIR)  # not mixed with real use
    texts = {cid.split("::")[-1]: t for cid, t in assistant.retriever.texts.items()}
    rows = []
    for n, q in enumerate(questions, 1):
        rows.append(check(q, assistant.ask(q["question"]), texts))
        r = rows[-1]
        print(f"{n:2}/{len(questions)} {q['qid']} [{r['status']:<12}] {r['timings'].get('total_s', 0):5.1f}s "
              f"verified={r['verified']}", file=sys.stderr, flush=True)

    totals = [r["timings"]["total_s"] for r in rows]
    in_scope = [r for r in rows if r["expected"]]
    summary = {
        "refusal correct (all 50)": rate(rows, "refusal_ok"),
        "false refusals (in-scope)": f"{sum(r['false_refusal'] for r in in_scope)} of {len(in_scope)}",
        "out-of-scope refused": f"{sum(r['status'] == 'out_of_scope' for r in rows if not r['expected'])} of "
                                f"{sum(not r['expected'] for r in rows)}",
        "open questions undecided": rate(rows, "undecided_ok"),
        "citation recall (in-scope)": rate(in_scope, "citation_recall"),
        "answers citing un-retrieved ids": sum(r["invented_ids"] for r in rows),
        "proposed note added by code": sum(r["proposed_note_added"] for r in rows),
        "verifier: all claims supported": rate([r for r in rows if r["verified"] is not None], "verified"),
        "seconds per question (median / max)": f"{statistics.median(totals):.1f} / {max(totals):.1f}",
        "chunks per prompt (median)": statistics.median(len(r["contexts"]) for r in rows),
    }
    print()
    for k, v in summary.items():
        print(f"{k:<38} {v}")
    print("\nProblems:")
    for r in rows:
        problems = []
        if not r["refusal_ok"]:
            problems.append("wrong refusal" if r["false_refusal"] else "answered out-of-scope")
        if r["undecided_ok"] is False:
            problems.append("open question not undecided")
        if r["citation_recall"] is not None and r["citation_recall"] < 1 and not r["false_refusal"]:
            problems.append(f"missed {[e for e in r['expected'] if e not in r['cited']]}")
        if r["unsupported"]:
            problems.append(f"{len(r['unsupported'])} unsupported claim(s)")
        if problems:
            print(f"  {r['qid']} [{r['type']}] {'; '.join(problems)}")

    RESULTS.mkdir(exist_ok=True)
    stem = RESULTS / result_name(f"answers_{mode}")
    Path(f"{stem}.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2) + "\n")

    # Hand check: 10 random answers, the same 10 for the same date (seeded)
    sample = random.Random(date.today().isoformat()).sample(rows, 10)
    lines = ["# Hand check: 10 answers", "",
             "For each answer write: correct / partly / wrong, and why. A local model judging",
             "itself is weak evidence; this sample is the real check (CLAUDE.md, Testing rules).", ""]
    for r in sample:
        lines += [f"## {r['qid']} ({r['type']}): {r['question']}", "",
                  f"**Status:** {r['status']}  **Cited:** {', '.join(r['cited']) or 'none'}  "
                  f"**Expected:** {', '.join(r['expected']) or 'refusal'}  **Verifier:** {r['verified']}", "",
                  f"> {r['answer']}".replace("\n", "\n> "), "", "**Your verdict:** ", ""]
    stem.with_name(stem.name + "_review.md").write_text("\n".join(lines))
    print(f"\nSaved {stem}.json and {stem.name}_review.md")
    if mode != "full":  # the whole-document baseline is not the agent
        number = lambda text: float(text.split()[0]) if text != "n/a" else None  # noqa: E731
        record_run("answer_eval", {"refusal correct": number(summary["refusal correct (all 50)"]),
                                   "citation recall": number(summary["citation recall (in-scope)"]),
                                   "open questions undecided": number(summary["open questions undecided"])})


if __name__ == "__main__":
    main()
