"""Step 4: score the answers with RAGAS, using gemma (local) as the judge.

Run:  uv run --group eval python -W ignore evals/ragas_eval.py [path/to/answers_rag_<date>.json]
      (default: the newest evals/results/answers_rag_*.json from evals/answer_eval.py)
Saves: evals/results/ragas_<date>.json   per-answer scores and failures
       evals/results/ragas_history.csv   one line per run, to track scores over time

Metrics (RAGAS 0.4 "collections" API; the old evaluate() API is deprecated in 0.4):
- faithfulness         share of the answer's claims supported by the retrieved chunks
- answer_relevancy     does the answer address the question (needs embeddings: bge-small)
- context_utilization  were the useful chunks ranked high ("context use"; no reference answer needed)
Refusals are skipped (nothing to score).

Caveats (CLAUDE.md, Testing rules):
- gemma judging gemma's own answers is WEAK evidence; the owner's hand check counts more.
- Each failed score (timeout, unparseable judge output) is counted and reported, never hidden.
- Ollama's OpenAI-style /v1 endpoint does not take num_ctx, so the server's default context
  applies here. Our RAG prompts are small (about 6 chunks), so they fit; the whole-document
  baseline (~9,700 tokens) would not, which is why it is not scored with RAGAS.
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

RESULTS = Path(__file__).parent / "results"
MODEL = "gemma4:e4b"
OLLAMA_V1 = "http://localhost:11434/v1"
METRICS = ("faithfulness", "answer_relevancy", "context_utilization")


def build_metrics():
    from openai import AsyncOpenAI
    from ragas.embeddings import HuggingFaceEmbeddings
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy, ContextUtilization, Faithfulness

    # Ollama speaks the OpenAI API at /v1; the key is required by the client but unused.
    client = AsyncOpenAI(base_url=OLLAMA_V1, api_key="ollama", timeout=180.0, max_retries=1)
    llm = llm_factory(MODEL, client=client)
    embeddings = HuggingFaceEmbeddings(model="BAAI/bge-small-en-v1.5")
    return {
        "faithfulness": Faithfulness(llm=llm),
        "answer_relevancy": AnswerRelevancy(llm=llm, embeddings=embeddings),
        "context_utilization": ContextUtilization(llm=llm),
    }


async def score_row(metrics: dict, row: dict) -> dict:
    args = {"user_input": row["question"], "response": row["answer"], "retrieved_contexts": row["contexts"]}
    out = {"qid": row["qid"], "type": row["type"]}
    for name, metric in metrics.items():
        started = time.perf_counter()
        try:
            kwargs = {k: v for k, v in args.items() if k != "retrieved_contexts"} if name == "answer_relevancy" else args
            result = await metric.ascore(**kwargs)
            out[name] = round(float(result.value), 3) if result.value is not None else None
        except Exception as e:  # judge failures are data: count them, do not crash the run
            out[name] = None
            out.setdefault("errors", []).append(f"{name}: {type(e).__name__}: {str(e)[:150]}")
        out[f"{name}_s"] = round(time.perf_counter() - started, 1)
    return out


async def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else max(RESULTS.glob("answers_rag_*.json"))
    rows = [r for r in json.loads(path.read_text())["rows"] if r["status"] != "out_of_scope"]
    print(f"Scoring {len(rows)} answers from {path.name} with {MODEL} as judge...", file=sys.stderr)
    metrics = build_metrics()

    scored = []
    for n, row in enumerate(rows, 1):  # one at a time: one local model
        scored.append(await score_row(metrics, row))
        s = scored[-1]
        print(f"{n:2}/{len(rows)} {s['qid']} " + " ".join(f"{m[:5]}={s[m]}" for m in METRICS)
              + (f"  ERR {len(s['errors'])}" if s.get("errors") else ""), file=sys.stderr, flush=True)

    summary = {"date": date.today().isoformat(), "source": path.name, "judge": MODEL, "n": len(scored)}
    for m in METRICS:
        values = [s[m] for s in scored if s[m] is not None]
        summary[m] = round(statistics.mean(values), 3) if values else None
        summary[f"{m}_failed"] = len(scored) - len(values)
    print()
    for m in METRICS:
        print(f"{m:<20} {summary[m]}   (failed: {summary[f'{m}_failed']} of {len(scored)})")
    print("\nLowest faithfulness:")
    for s in sorted((s for s in scored if s["faithfulness"] is not None), key=lambda s: s["faithfulness"])[:5]:
        print(f"  {s['qid']} [{s['type']}] {s['faithfulness']}")
    errors = [e for s in scored for e in s.get("errors", [])]
    if errors:
        print(f"\nJudge failures ({len(errors)}), first 3:")
        for e in errors[:3]:
            print("  ", e)

    out = RESULTS / f"ragas_{summary['date']}.json"
    out.write_text(json.dumps({"summary": summary, "rows": scored}, indent=2) + "\n")
    history = RESULTS / "ragas_history.csv"
    new = not history.exists()
    with open(history, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary))
        if new:
            writer.writeheader()
        writer.writerow(summary)
    print(f"\nSaved {out} and appended to {history.name}")


if __name__ == "__main__":
    asyncio.run(main())
