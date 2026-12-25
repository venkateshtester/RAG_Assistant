"""Eval for the agent's open question links (R-A39) against the owner's hand-made links.

evals/oq_links_golden.json is the links file the owner wrote on 2026-12-24, before the agent
did the linking: {"oq02": ["FR-24", "GAP-04"], ...}; a question not in it affects nothing.
Linking is meant to be inclusive, so recall (no missed link) matters more than precision: a
missed link lets a condition assume an answer, an extra link costs one dependency check.

    uv run python -W ignore evals/oq_link_eval.py
"""

import json
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import chromadb

from rag_assistant.index import CHROMA_PATH, open_collection
from rag_assistant.llm import LLMClient
from rag_assistant.oq_links import link_open_questions
from rag_assistant.requirements import FactsLookup
from rag_assistant.retrieve import Retriever

GOLDEN = Path(__file__).parent / "oq_links_golden.json"
RESULTS = Path(__file__).parent / "results"


def main() -> None:
    golden = json.loads(GOLDEN.read_text())
    facts = FactsLookup(Retriever(open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH))),
                                  embedder=None), {})
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as d:  # from scratch: never the live links file
        links = link_open_questions(facts, LLMClient(), Path(d) / "links.json")
        why = json.loads((Path(d) / "links.json").read_text())
    seconds = round(time.perf_counter() - t0, 1)
    want = {(oq, r) for oq, ids in golden.items() for r in ids}
    got = {(oq, r) for oq, ids in links.items() for r in ids}
    missed, extra = sorted(want - got), sorted(got - want)
    recall = len(want & got) / len(want) if want else 1.0
    precision = len(want & got) / len(got) if got else 1.0
    print(f"links: golden {len(want)}, agent {len(got)}; recall {recall:.2f}, precision {precision:.2f}, {seconds} s")
    print("missed (a condition could assume an answer):", missed or "none")
    print("extra (costs dependency checks):", extra or "none")
    for oq, s in why.items():
        print(f"\n{oq}: {s['question']}")
        for rid, w in s["links"].items():
            print(f"   {'  ' if (oq, rid) in want else '+ '}{rid}: {w}")
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"oq_links_{date.today().isoformat()}.json"
    out.write_text(json.dumps({"recall": recall, "precision": precision, "seconds": seconds,
                               "missed": missed, "extra": extra, "links": links}, indent=1))
    print(f"\nSaved {out}")
    from rag_assistant.eval_advisor import record_run  # the eval advisor compares future changes with this run
    record_run("oq_link_eval")
    sys.exit(0)


if __name__ == "__main__":
    main()
