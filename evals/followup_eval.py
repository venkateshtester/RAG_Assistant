"""Follow-up eval: does completing a follow-up question help the search find the right rows? Plain code, no LLM judge.

Run:  uv run python -W ignore evals/followup_eval.py
Answer key: evals/followup_golden.json. Every question is searched twice, as the chat does it: with the user's own
words, and with the completed question. Questions that need no conversation are there to show that it does no harm.
"""
import json
import statistics
from datetime import date
from pathlib import Path

import chromadb

from rag_assistant.eval_advisor import record_run, result_name
from rag_assistant.followup import complete_question
from rag_assistant.index import CHROMA_PATH, Embedder, open_collection
from rag_assistant.providers import make_client, spent
from rag_assistant.query_plan import plan_query
from rag_assistant.retrieve import Reranker, Retriever
from rag_assistant.rewrite import rewrite_query

here = Path(__file__).parent
cases = json.loads((here / "followup_golden.json").read_text())["cases"]
retriever = Retriever(open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH))), Embedder(), Reranker())
sections = sorted({m["section"] for m in retriever.metas.values()})
llm = make_client()


def found(question: str) -> list[str]:
    """The same search as Assistant.ask."""
    return [h.local_id for h in retriever.search(question, k=5, max_links=3, where=plan_query(question, llm, sections).where,
                                                 extra_queries=rewrite_query(question, llm).queries)]


def recall(ids: list[str], expected: list[str]) -> float:
    return sum(e in ids for e in expected) / len(expected)


rows = []
for c in cases:
    turns = [tuple(t) for t in c["turns"]]
    new, warning = complete_question(c["question"], turns, llm)
    before, after = found(c["question"]), None
    after = before if new == c["question"] else found(new)
    rows.append({"id": c["id"], "kind": c["kind"], "question": c["question"], "completed": new, "warning": warning,
                 "expected": c["expected"], "own_words": recall(before, c["expected"]), "recall": recall(after, c["expected"]),
                 "found": after})
    r = rows[-1]
    print(f"{r['id']} {r['kind']:9} {r['own_words']:.2f} -> {r['recall']:.2f} | {r['question']} -> {new}" + (f"  ! {warning}" if warning else ""))

scores = {}
for name, part in {"follow-ups": [r for r in rows if r["kind"] == "follow-up"],
                   "follow-ups, new cases": [r for r in rows if r["kind"] == "follow-up" and r["id"][0] == "N"],
                   "other questions": [r for r in rows if r["kind"] != "follow-up"]}.items():
    scores[name] = round(statistics.mean(r["recall"] for r in part), 2)
    scores[f"{name}, own words"] = round(statistics.mean(r["own_words"] for r in part), 2)
    print(f"{name:22} (n={len(part)}): rows found {scores[f'{name}, own words']:.2f} with the user's words -> {scores[name]:.2f} completed")
print(f"Answer key: {sum(not c['reviewed'] for c in cases)} of {len(cases)} cases are drafts nobody has checked\n{spent()}")
out = here / "results" / f"{result_name('followup')}.json"
out.write_text(json.dumps({"date": str(date.today()), "model": llm.model, "scores": scores, "rows": rows}, indent=1) + "\n")
record_run("followup_eval", scores)
