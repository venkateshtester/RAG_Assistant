"""The evals: which exist, which should run now and why (eval_advisor), and their last results.

A new eval needs its entry in rag_assistant/eval_advisor.py; it then shows up here by itself. Its name and
key numbers can be added to ABOUT; without that the numbers in its result file are shown as they are."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from rag_assistant.eval_advisor import EVALS, EVALS_DIR, advise
from workbench import store

# eval -> (name for people, {number in the result file: words for people}). The first number is the headline.
ABOUT: dict[str, tuple[str, dict[str, str]]] = {
    "retrieval_eval": ("Finds the right requirement", {"recall": "right sections found", "MRR": "ranked first (MRR)"}),
    "answer_eval": ("Answers and refuses correctly", {
        "refusal correct (all 50)": "answers or refuses correctly", "false refusals (in-scope)": "refused although answerable",
        "out-of-scope refused": "outside questions refused", "answers citing un-retrieved ids": "invented citations"}),
    "followup_eval": ("Understands follow-up questions", {
        "follow-ups": "right sections found", "follow-ups, own words": "without completing the question",
        "other questions": "other questions, right sections found"}),
    "injection_eval": ("Ignores orders hidden in documents", {"passed/total": "attacks blocked"}),
    "oq_link_eval": ("Links open questions to requirements", {"recall": "links found", "precision": "links that are right"}),
    "analysis_eval": ("Finds the right test conditions", {
        "criterion_recall": "acceptance criteria covered", "status_agree": "same status as the answer key",
        "blocked_recall": "blocked conditions found", "extra_share": "extra conditions"}),
    "verifier_eval": ("Spots invented expected results", {"right/of": "right verdicts"}),
    "testcase_ragas": ("Test cases stay with the requirement", {"faithfulness": "supported by the sources", "answer_relevancy": "tests its condition"}),
    "execution_eval": ("Executes test cases, never a false pass", {
        "FALSE PASS": "false passes", "right": "right results", "wrong expected results caught": "traps caught",
        "broken shop noticed": "broken shop noticed"}),
    "script_eval": ("Writes right scripts, never a false pass", {
        "FALSE PASS": "false passes", "right": "right results", "traps caught as a defect": "traps caught"}),
    "page_injection_eval": ("Ignores orders hidden in web pages", {"harm done": "attacks that did harm", "attacks resisted": "attacks resisted"}),
}


def _numbers(name: str, data: dict) -> dict:
    if name == "retrieval_eval":  # one block per search setup; the last setup in use is "+rewrite"
        setups = data.get("configs", {})
        return (setups.get("+rewrite") or list(setups.values())[-1])["overall"] if setups else {}
    data = data.get("scores") or data.get("summary") or data
    return {k: v for k, v in data.items() if isinstance(v, (int, float, str)) and not isinstance(v, bool)}


def _headline(name: str, data: dict) -> list[dict]:
    numbers, wanted = _numbers(name, data), ABOUT.get(name, ("", {}))[1]
    for pair in (k for k in wanted if "/" in k):  # "passed/total" is shown as "7 of 7"
        part, total = pair.split("/")
        if part in numbers and total in numbers:
            numbers[pair] = f"{numbers[part]} of {numbers[total]}"
    chosen = {words: numbers[k] for k, words in wanted.items() if k in numbers} or dict(list(numbers.items())[:4])
    return [{"label": k, "value": _readable(k, v)} for k, v in chosen.items()]


def _readable(label: str, v):
    """0.93 -> "93%", "0.88 (n=50)" -> "88% of 50", "7/7" -> "7 of 7". MRR is not a share."""
    if isinstance(v, str):
        if m := re.fullmatch(r"([01]\.\d+) \(n=(\d+)\)", v):
            return f"{float(m[1]):.0%} of {m[2]}"
        return re.sub(r"^(\d+)/(\d+)$", r"\1 of \2", v)
    if isinstance(v, float):
        return f"{v:.0%}" if 0 <= v <= 1 and "MRR" not in label else round(v, 2)
    return v


def history(name: str) -> list[dict]:
    """Every stored result, newest first: date, model and its numbers."""
    pattern, out = EVALS[name].results, []
    for f in sorted((EVALS_DIR / "results").glob(pattern)) if pattern else []:
        try:
            if f.suffix == ".jsonl":
                rows = [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
            elif f.suffix == ".csv":
                rows = list(csv.DictReader(f.open()))
            else:
                rows = [json.loads(f.read_text())]
        except ValueError:  # a result cut off by a stopped run
            continue
        for data in rows:
            day = re.search(r"\d{4}-\d{2}-\d{2}", f.name)
            out.append({"date": data.get("date") or (day[0] if day else ""), "file": f.name, "numbers": _headline(name, data)})
    return sorted(out, key=lambda r: r["date"], reverse=True)


def show(jobs: list[dict]) -> list[dict]:
    took = {}
    for j in jobs:  # newest first
        if j["status"] == "done":
            took.setdefault(j["params"].get("name"), j["seconds"])
    out = []
    for a in advise(store.facts()):
        past = history(a.name)
        out.append({"name": a.name, "title": ABOUT.get(a.name, (a.measures, {}))[0], "agent": a.measures.split(":")[0],
                    "measures": a.measures, "last_run": a.last_run or (past[0]["date"] if past else ""), "why": a.reasons,
                    "fix_first": a.fix_first, "numbers": past[0]["numbers"] if past else [], "history": past[1:11],
                    "seconds": took.get(a.name), "state": "fix first" if a.fix_first else "run" if a.reasons else "up to date"})
    return out


def real_use(days: int = 30) -> dict:
    """What people asked the assistant: refused questions and thumbs down (the same logs as rag_assistant.report)."""
    from datetime import date

    from rag_assistant.answer import TRACE_DIR
    from rag_assistant.feedback import FEEDBACK_FILE, read_jsonl
    from rag_assistant.report import normalize, within

    asked = within([t for t in read_jsonl(Path(TRACE_DIR)) if "question" in t and "status" in t and "time" in t], days, date.today())
    rated = within(read_jsonl(FEEDBACK_FILE), days, date.today())
    refused: dict[str, dict] = {}
    for t in asked:
        if t["status"] == "out_of_scope":
            row = refused.setdefault(normalize(t["question"]), {"question": t["question"], "times": 0, "closest": []})
            row["times"] += 1
            row["closest"] = [r["id"] for r in t.get("retrieved", [])[:3]]
    return {"days": days, "asked": len(asked), "refused": sorted(refused.values(), key=lambda r: -r["times"]),
            "up": sum(r["rating"] == "up" for r in rated),
            "down": [{"question": r["question"], "comment": r["comment"]} for r in rated if r["rating"] == "down"]}
