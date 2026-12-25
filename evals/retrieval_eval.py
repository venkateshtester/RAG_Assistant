"""Step 2 eval: are the expected chunks retrieved? Plain code, no LLM judge.

Run:  uv run python evals/retrieval_eval.py
Saves: evals/results/retrieval_<date>.json, so runs can be compared over time.

Metrics (out-of-scope questions are left out; they are used for the refusal threshold):
- hit@5    at least one expected chunk is in the top 5
- recall   share of expected chunks anywhere in what is returned (top 5 + linked rows,
           or every filtered row for list questions)
- MRR      1 / rank of the first expected chunk (1.0 = always first)
- ctx      average number of chunks returned (what the answer prompt will have to read)
- ms       average search time per question
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from datetime import date
from pathlib import Path

import chromadb

from rag_assistant.index import CHROMA_PATH, Embedder, open_collection
from rag_assistant.llm import LLMClient
from rag_assistant.query_plan import plan_query
from rag_assistant.retrieve import Reranker, Retriever
from rag_assistant.rewrite import rewrite_query

GOLDEN = Path(__file__).parent / "golden.jsonl"
RESULTS = Path(__file__).parent / "results"
K = 5
MINILM = "cross-encoder/ms-marco-MiniLM-L6-v2"
BGE = "BAAI/bge-reranker-base"

# name -> (reranker to use, search arguments, use list filters[, use query rewriting])
CONFIGS = {
    "vector":              (None, {"mode": "vector", "use_id_lookup": False}, False),
    "bm25":                (None, {"mode": "bm25", "use_id_lookup": False}, False),
    "hybrid":              (None, {"use_id_lookup": False}, False),
    "hybrid+id":           (None, {}, False),
    "+links":              (None, {"max_links": 3}, False),
    "+links+minilm":       (MINILM, {"max_links": 3}, False),
    "+links+bge":          (BGE, {"max_links": 3}, False),
    "+links+bge+lists":    (BGE, {"max_links": 3}, True),
    "+rewrite":            (BGE, {"max_links": 3}, True, True),
}


def score_one(found: list[str], expected: list[str]) -> dict:
    first = next((r for r, cid in enumerate(found, 1) if cid in expected), None)
    return {
        "hit": any(e in found[:K] for e in expected),
        "recall": sum(e in found for e in expected) / len(expected),
        "rr": 1 / first if first else 0.0,
        "ctx": len(found),
    }


def summarize(rows: list[dict]) -> dict:
    mean = lambda key: round(statistics.mean(r[key] for r in rows), 3)
    return {"n": len(rows), "hit@5": mean("hit"), "recall": mean("recall"), "MRR": mean("rr"),
            "ctx": mean("ctx"), "ms": round(statistics.mean(r["ms"] for r in rows))}


def main() -> None:
    questions = [json.loads(line) for line in GOLDEN.read_text().splitlines() if line.strip()]
    scored = [q for q in questions if q["expected"]]
    collection = open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH)))
    embedder = Embedder()
    rerankers = {name: Reranker(name) for name in (MINILM, BGE)}
    retrievers = {name: Retriever(collection, embedder, rerankers.get(name)) for name in (None, MINILM, BGE)}
    sections = sorted({m["section"] for m in retrievers[None].metas.values()})
    llm = LLMClient()
    plans = {}  # one planner call per question, shared by configs that use lists
    rewrites = {}  # same for query rewrites

    report: dict = {"date": date.today().isoformat(), "k": K, "configs": {}}
    for name, (rr_name, args, use_lists, *rest) in CONFIGS.items():
        use_rewrite = bool(rest and rest[0])
        retriever = retrievers[rr_name]
        rows = []
        for q in scored:
            started = time.perf_counter()
            plan = None
            if use_lists:
                if q["qid"] not in plans:
                    plans[q["qid"]] = plan_query(q["question"], llm, sections)
                plan = plans[q["qid"]]
            extra = []
            if use_rewrite:
                if q["qid"] not in rewrites:
                    rewrites[q["qid"]] = rewrite_query(q["question"], llm)
                extra = rewrites[q["qid"]].queries
            hits = retriever.search(q["question"], k=K, where=plan.where if plan else None,
                                    extra_queries=extra, **args)
            ms = (time.perf_counter() - started) * 1000 + (plan.seconds * 1000 if plan else 0)
            found = [h.local_id for h in hits]
            rows.append({**score_one(found, q["expected"]), "ms": ms, "qid": q["qid"], "type": q["type"],
                         "expected": q["expected"], "found": found,
                         "plan": plan.where if plan and plan.is_list else None})
        by_type = {t: summarize([r for r in rows if r["type"] == t])
                   for t in dict.fromkeys(q["type"] for q in scored)}
        report["configs"][name] = {"overall": summarize(rows), "by_type": by_type, "rows": rows}

    types = list(next(iter(report["configs"].values()))["by_type"])
    print(f"{'config':<18} {'hit@5':>5} {'recall':>6} {'MRR':>5} {'ctx':>4} {'ms':>5} | recall by type: "
          + " ".join(f"{t:>8.8}" for t in types))
    for name, res in report["configs"].items():
        o = res["overall"]
        per_type = " ".join(f"{res['by_type'][t]['recall']:>8.2f}" for t in types)
        print(f"{name:<18} {o['hit@5']:>5.2f} {o['recall']:>6.2f} {o['MRR']:>5.2f} {o['ctx']:>4.1f} "
              f"{o['ms']:>5} | {' ' * 16}{per_type}")

    last = list(report["configs"])[-1]
    print(f"\nList plans in '{last}':")
    for r in report["configs"][last]["rows"]:
        if r["plan"] or r["type"] == "list":
            print(f"  {r['qid']} [{r['type']}] filter={r['plan']}")
    print(f"\nStill missing in '{last}':")
    for r in report["configs"][last]["rows"]:
        if r["recall"] < 1:
            print(f"  {r['qid']} [{r['type']}] missing {[e for e in r['expected'] if e not in r['found']]}"
                  f"  got={r['found'][:7]}")

    # Refusal signal for Step 3: best reranker score, in-scope vs out-of-scope
    bge = retrievers[BGE]
    top_score = lambda text: max(bge.reranker.score(text, [h.text for h in bge.search(text, k=K, use_id_lookup=False)]))
    inside = sorted(top_score(q["question"]) for q in scored if q["type"] != "list")
    outside = {q["question"]: top_score(q["question"]) for q in questions if not q["expected"]}
    print(f"\nTop bge-reranker score, in-scope questions: min={inside[0]:.3f} "
          f"10th pct={inside[len(inside) // 10]:.3f} median={statistics.median(inside):.3f}")
    for text, s in outside.items():
        print(f"  out-of-scope {s:.3f}  {text}")
    report["refusal_signal"] = {"in_scope_sorted": inside, "out_of_scope": outside}

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"retrieval_{report['date']}.json"
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(f"\nSaved {out}")


if __name__ == "__main__":
    code = main()
    from rag_assistant.eval_advisor import record_run  # the eval advisor compares future changes with this run
    record_run("retrieval_eval")
    sys.exit(code)
