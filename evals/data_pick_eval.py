"""Test data eval (R-Q01): does Agent 1 pick the right query for a condition, and "none" when it needs no record?

Run:  uv run python -W ignore evals/data_pick_eval.py [--runs 3]      (no database needed: only the choice is checked)
Answer key: evals/data_pick_golden.json. A wrong pick and a pick where none is right are counted apart from a
missing pick: the first two put a wrong record in a test case, the last one only leaves the column empty.
"""
import argparse
import json
from datetime import date
from pathlib import Path

from rag_assistant.eval_advisor import record_run, result_name
from rag_assistant.providers import make_client
from rag_assistant.testdata import NONE, Picker, load_queries


class Queries:
    """Only the list of queries: the picker never reads a record."""
    queries = load_queries()


args = argparse.ArgumentParser()
args.add_argument("--runs", type=int, default=1)
runs = args.parse_args().runs

here = Path(__file__).parent
cases = json.loads((here / "data_pick_golden.json").read_text())["cases"]
llm = make_client()
picker = Picker(llm, Queries())
count = {"right": 0, "wrong query": 0, "not needed": 0, "missing": 0}
rows = []
for run in range(runs):
    for c in cases:
        got, problem = picker.pick(c["requirement"], c["condition"])
        if any(got == e or got.startswith(e + " (") for e in c["expect"]):
            verdict = "right"
        else:
            verdict = "missing" if got == NONE else "not needed" if c["expect"] == [NONE] else "wrong query"
        count[verdict] += 1
        rows.append({"run": run + 1, "id": c["id"], "expect": c["expect"], "got": got, "verdict": verdict, "problem": problem})
        if verdict != "right":
            print(f"{c['id']} {verdict:11} | {c['condition']} | expected {' or '.join(c['expect'])} | got {got} {problem}")
total = len(rows)
for group, name in (("P", "tuned on"), ("N", "new")):
    part = [r for r in rows if r["id"].startswith(group)]
    print(f"{name}: {sum(r['verdict'] == 'right' for r in part)}/{len(part)} right")
print(f"RIGHT {count['right']}/{total}  " + "  ".join(f"{k}: {v}" for k, v in count.items() if k != "right"))
print(f"Answer key: {sum(not c['reviewed'] for c in cases)} of {len(cases)} cases are drafts nobody has checked")
out = here / "results" / f"{result_name('data_pick')}.json"
out.write_text(json.dumps({"date": str(date.today()), "model": llm.model, "count": count, "of": total, "rows": rows}, indent=1) + "\n")
record_run("data_pick_eval", {"right": round(count["right"] / total, 2), "wrong record": count["wrong query"] + count["not needed"]})
