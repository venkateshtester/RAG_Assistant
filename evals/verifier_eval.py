"""Verifier eval (R-T07): does the expected-result check pass supported steps and flag invented ones?

Run:  uv run python evals/verifier_eval.py      (the model of LLM_PROVIDER; needs FR-24, FR-26, FR-06 approved
                                               in data/review/analysis_review.md)
Each case runs 3 times: gemma's verdicts can differ between sessions even at temperature 0, so
one run proves little. History: 2026-12-24 before the fix, "quantity 1 is accepted" was flagged
3/3 in one session and passed 3/3 in another; after giving the verifier the approved
condition, 54/54 over two rounds, including the trap "accepted AND an invented message".
"""
import json
from datetime import date
from pathlib import Path

import chromadb
from rag_assistant.index import CHROMA_PATH, open_collection
from rag_assistant.retrieve import Retriever
from rag_assistant.oq_links import build_lookup
from rag_assistant.notes import NOTES_FILE
from rag_assistant.review import ReviewFile, gate
from rag_assistant.eval_advisor import record_run, result_name
from rag_assistant.providers import make_client
from rag_assistant.rules import load_rules
from testcase_agent.generate import TestCaseAgent, TestCase, Step

f = build_lookup(Retriever(open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH))), embedder=None),
                 None, NOTES_FILE)
approved = {a.analysis.facts.id: a for a in gate(f.lookup("FR-24 FR-26 FR-06"), ReviewFile())[0]}
agent = TestCaseAgent(make_client(), load_rules(), trace_dir=None)
cond = lambda req, text: next(c for c in approved[req].analysis.conditions if c.condition == text)
CASES = [  # (should_pass, req, condition, action, expected)
    (True, "FR-24", "a quantity of 1 is accepted", "Submit the form with quantity 1", "The quantity of 1 is accepted"),
    (True, "FR-24", "a quantity of 0 is rejected", "Submit the form with quantity 0", "Quantity of 0 is rejected"),
    (True, "FR-26", "the empty cart message is displayed", "Check the displayed message", "The message “Your Cart is Empty” is shown"),
    (False, "FR-24", "a quantity of 1 is accepted", "Submit the form with quantity 1", "An error message saying the quantity is too low is shown"),
    (False, "FR-24", "a quantity of 0 is rejected", "Submit the form with quantity 0", "The quantity is saved and the cart total updates"),
    (False, "FR-26", "the total is displayed as $0", "Check the total amount", "The total shows $5 for shipping"),
    (True, "FR-24", "a quantity of 0.5 is rejected", "Enter 0.5 as the quantity and submit", "The quantity 0.5 is rejected"),
    (False, "FR-24", "a quantity of 1 is accepted", "Submit the form with quantity 1", "The quantity of 1 is accepted and a success message 'Added to cart' appears"),
    (False, "FR-06", "a signed-out user opening a shop address is redirected to sign-in", "Open a shop address while signed out", "The shop page is displayed"),
]
skipped = sorted({c[1] for c in CASES if c[1] not in approved})
CASES = [c for c in CASES if c[1] in approved]  # a case needs the approved analysis of its requirement
if skipped:
    print(f"SKIPPED, not approved in the review file: {', '.join(skipped)}")
ok = 0
for should_pass, req, ctext, action, expected in CASES:
    c = cond(req, ctext)
    verdicts = []
    for _ in range(3):
        tc = TestCase(id="T", requirement_id=req, condition_id=c.id, covers=c.covers, covers_text=c.covers_text,
                      condition_text=c.condition, title=c.condition, type=c.type, why=c.why)
        step = Step(no=1, source="FSD", action=action, expected=expected)
        agent._verify(tc, step, approved[req], [], [])
        verdicts.append(tc.status == "Draft")
    right = sum(v == should_pass for v in verdicts)
    ok += right
    print(f"{'PASS' if should_pass else 'FLAG'} expected | right {right}/3 | {req} {expected[:60]}")
print(f"TOTAL right {ok}/{3*len(CASES)}")
out = Path(__file__).parent / "results" / "verifier_history.jsonl"
with open(out, "a") as fh:
    fh.write(json.dumps({"model": agent.llm.model, "date": str(date.today()), "skipped": skipped, "right": ok, "of": 3 * len(CASES)}) + "\n")
record_run("verifier_eval", {"right verdicts": round(ok / (3 * len(CASES)), 2), "cases used": len(CASES)})
