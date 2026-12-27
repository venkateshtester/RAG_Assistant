"""Eval advisor: which evals to run now, and why. Reads files and the index; no model call.

An eval measures the AGENT. New data (a requirement, a change request) goes through the normal
flow and the two reviews; it is not a reason to run an eval by itself. An eval is due when
something it measures changed since it last ran:
- the agent: the code, rule or domain files it uses, or the model
- its answer key: the golden file changed, or a golden requirement was changed by a CR or
  withdrawn (then the key is fixed FIRST, or the eval marks right answers wrong)
- its scope: a new kind of document that no golden question covers
- what people keep correcting: many Rejected or Edited test cases since the last run

Every eval script ends with record_run("<name>"), which writes what it ran against to
evals/results/eval_stamps.json. This module compares that with today.

    uv run python -W ignore -m rag_assistant.eval_advisor
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVALS_DIR = ROOT / "evals"
STAMPS = EVALS_DIR / "results" / "eval_stamps.json"
FEEDBACK = ROOT / "data" / "testcase_feedback.jsonl"
CORRECTION_SHARE = 0.3  # Rejected + Edited share of test case reviews that calls for an eval
MIN_REVIEWS = 5

RAG = ["src/rag_assistant/ingest.py", "src/rag_assistant/index.py", "src/rag_assistant/retrieve.py",
       "src/rag_assistant/query_plan.py", "src/rag_assistant/rewrite.py"]
AGENT1 = ["src/rag_assistant/analysis.py", "src/rag_assistant/requirements.py", "rules/analysis.md", "rules/team.md"]
AGENT3 = [f"src/script_agent/{f}.py" for f in ("cases", "mcp", "explore", "match", "bdd", "write", "pipeline")] + [
    "rules/scripts.md", "automation/conventions.json", "automation/data/test-data.json"]
EXECUTION = [f"src/execution_agent/{f}.py" for f in ("cases", "setup", "execute", "verdict", "pipeline")] + [
    f"src/script_agent/{f}" for f in ("cases.py", "mcp.py", "explore.py", "match.py", "stay_on_site.cjs")] + [
    "rules/execution.md", "rules/scripts.md", "automation/conventions.json", "automation/data/test-data.json"]
AGENT2 = ["src/testcase_agent/generate.py", "rules/test_cases.md", "rules/team.md"]


@dataclass
class Eval:
    command: str
    measures: str
    files: list[str]  # code, rules, domain files the eval's subject uses
    golden: str = ""  # its answer key, if it has one
    results: str = ""  # result file pattern, for the date of a run before stamps existed
    watches_documents: bool = False  # retrieval and answers: a new document needs golden questions
    watches_reviews: bool = False  # Agent 2: reviewers' corrections
    golden_requirements: bool = False  # Agent 1: golden entries must match today's requirements
    model_prefix: str = ""  # "SCRIPT_": this agent may have its own model


EVALS: dict[str, Eval] = {
    "retrieval_eval": Eval("uv run python -W ignore evals/retrieval_eval.py", "RAG: is the right chunk found",
                           RAG, "evals/golden.jsonl", "retrieval_*.json", watches_documents=True),
    "answer_eval": Eval("uv run python -W ignore evals/answer_eval.py", "RAG: answer rules (citations, refusals)",
                        RAG + ["src/rag_assistant/answer.py", "src/rag_assistant/llm.py"], "evals/golden.jsonl",
                        "answers_rag_*.json", watches_documents=True),
    "followup_eval": Eval("uv run python -W ignore evals/followup_eval.py", "RAG: follow-up questions in the chat",
                          RAG + ["src/rag_assistant/followup.py"], "evals/followup_golden.json", "followup_*.json"),
    "injection_eval": Eval("uv run python -W ignore evals/injection_eval.py", "RAG: prompt-injection guards",
                           ["src/rag_assistant/answer.py", "src/rag_assistant/junk_filter.py",
                            "src/rag_assistant/ingest.py"], results="injection_*.json"),
    "screenshot_eval": Eval("uv run python -W ignore evals/screenshot_eval.py", "Agents 1 and 2, RAG: text read from screenshots",
                            ["src/rag_assistant/screenshots.py"], "evals/screenshots/golden.json", "screenshots_*.json"),
    "oq_link_eval": Eval("uv run python -W ignore evals/oq_link_eval.py", "Agent 1: open question links",
                         ["src/rag_assistant/oq_links.py"], "evals/oq_links_golden.json", "oq_links_*.json"),
    "analysis_eval": Eval("uv run python -W ignore evals/analysis_eval.py", "Agent 1: test conditions vs golden set",
                          AGENT1, "evals/testcase_golden.md", "analysis_*.json", golden_requirements=True),
    "data_pick_eval": Eval("uv run python -W ignore evals/data_pick_eval.py", "Agent 1: the right test data query",
                           ["src/rag_assistant/testdata.py", "testdata/queries.toml"], "evals/data_pick_golden.json",
                           "data_pick_*.json"),
    "verifier_eval": Eval("uv run python -W ignore evals/verifier_eval.py", "Agent 2: expected-result check",
                          AGENT2, results="verifier_history.jsonl", watches_reviews=True),
    "testcase_ragas": Eval("uv run --group eval python -W ignore evals/testcase_ragas.py",
                           "Agent 2: test case faithfulness (gemma judges)",
                           AGENT2 + ["src/testcase_agent/domain.py", "rules/domain.md", "domains/ecommerce.md"],
                           results="testcase_ragas_*.json", watches_reviews=True),
    "execution_eval": Eval("uv run python -W ignore evals/execution_eval.py", "Agent 3: can a Pass be trusted",
                           EXECUTION, "evals/execution_golden.json", "execution_*.json", model_prefix="SCRIPT_"),
    "script_eval": Eval("uv run python -W ignore evals/script_eval.py", "Agent 4: right scripts, no false passes",
                        AGENT3, "evals/script_golden.json", "scripts_*.json", model_prefix="SCRIPT_"),
    "page_injection_eval": Eval("uv run python -W ignore evals/page_injection_eval.py", "Agent 4: pages that give it orders",
                                [f"src/script_agent/{f}" for f in ("explore.py", "match.py", "mcp.py", "stay_on_site.cjs")],
                                results="page_injection_*.json", model_prefix="SCRIPT_"),
}


def file_hash(rel: str) -> str:
    p = ROOT / rel
    return hashlib.sha1(p.read_bytes()).hexdigest()[:10] if p.exists() else "missing"


def model_name(prefix: str = "") -> str:
    from rag_assistant.providers import choice
    return choice(prefix)[1]


def draft_answers(golden: str) -> list[str]:
    """Cases of a JSON answer key ({"cases": [...]}) that the owner has not checked yet."""
    path = ROOT / golden
    return [c["id"] for c in json.loads(path.read_text())["cases"] if not c["reviewed"]] if path.exists() else []


def golden_entries() -> dict[str, bool]:
    """Golden requirement ID -> reviewed (only reviewed entries count in analysis_eval)."""
    from rag_assistant.review import parse
    path = ROOT / "evals" / "testcase_golden.md"
    return {k: v.reviewed for k, v in parse(path.read_text()).items()} if path.exists() else {}


def _lookup():
    import chromadb

    from rag_assistant.index import CHROMA_PATH, open_collection
    from rag_assistant.oq_links import build_lookup
    from rag_assistant.retrieve import Retriever
    return build_lookup(Retriever(open_collection(chromadb.PersistentClient(path=str(ROOT / CHROMA_PATH))),
                                  embedder=None), None)


def facts_hash(f) -> str:
    return hashlib.sha1(f"{f.requirement}|{f.acceptance_criteria}|{f.withdrawn_by}".encode()).hexdigest()[:10]


def requirement_documents(lookup) -> set[str]:
    """Indexed documents with requirement rows; a change request file only changes those rows."""
    sources: dict[str, bool] = {}
    for m in lookup.r.metas.values():
        if m.get("req_id"):
            sources[m.get("source", "")] = sources.get(m.get("source", ""), False) or not m.get("change")
    return {s for s, has_requirements in sources.items() if has_requirements}


def golden_documents(lookup) -> set[str]:
    path = ROOT / "evals" / "golden.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    ids = {i for r in rows for i in r.get("expected", [])}
    return {lookup.r.metas[lookup.r.by_req[i]].get("source", "") for i in ids if i in lookup.r.by_req}


def snapshot(name: str, lookup=None) -> dict:
    e = EVALS[name]
    snap = {"date": date.today().isoformat(), "model": model_name(e.model_prefix),
            "files": {f: file_hash(f) for f in e.files}, "golden": file_hash(e.golden) if e.golden else ""}
    if e.golden_requirements or e.watches_documents:
        lookup = lookup or _lookup()
    if e.golden_requirements:
        snap["golden_facts"] = {rid: facts_hash(lookup.facts(rid)) for rid in golden_entries() if rid in lookup.r.by_req}
    if e.watches_documents:
        snap["documents"] = sorted(requirement_documents(lookup))
    return snap


def result_name(name: str) -> str:
    """'analysis_2026-12-25', with the model added in a model comparison, so runs do not overwrite each other."""
    model = re.sub(r"[^a-z0-9.]+", "-", model_name().lower())
    return f"{name}_{date.today()}" + (f"_{model}" if os.environ.get("EVAL_OUT") else "")


def record_run(name: str, scores: dict | None = None) -> None:
    """Called at the end of each eval script: what this run measured, for the advisor.

    In a model comparison (evals/compare_models.py sets EVAL_OUT) the scores and the model use go to that
    file instead: trying another model is not a new baseline."""
    if out := os.environ.get("EVAL_OUT"):
        from rag_assistant.providers import run_budget
        b = run_budget()
        Path(out).write_text(json.dumps({"scores": scores or {}, "calls": b.calls, "usd": b.usd, "seconds": b.seconds,
                                         "tokens_in": b.tokens_in, "tokens_out": b.tokens_out}))
        return
    stamps = json.loads(STAMPS.read_text()) if STAMPS.exists() else {}
    stamps[name] = snapshot(name)
    STAMPS.parent.mkdir(parents=True, exist_ok=True)
    STAMPS.write_text(json.dumps(stamps, indent=1) + "\n")


@dataclass
class Advice:
    name: str
    command: str
    measures: str
    reasons: list[str] = field(default_factory=list)  # why to run it
    fix_first: list[str] = field(default_factory=list)  # answer key out of date: fix before running
    last_run: str = ""


def corrections_since(day: str, path: Path | None = None) -> tuple[int, int]:
    """(Rejected + Edited, all reviews) of test cases reviewed on or after `day`."""
    path = path or FEEDBACK
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    recent = [r for r in rows if r.get("date", "") >= day]
    return sum(r.get("review", "").lower() in ("rejected", "edited") for r in recent), len(recent)


def advise(lookup=None, stamps: dict | None = None) -> list[Advice]:
    stamps = stamps if stamps is not None else (json.loads(STAMPS.read_text()) if STAMPS.exists() else {})
    lookup = lookup or _lookup()
    out = []
    for name, e in EVALS.items():
        a = Advice(name, e.command, e.measures)
        old = stamps.get(name)
        now = snapshot(name, lookup)
        if old is None:
            earlier = sorted((EVALS_DIR / "results").glob(e.results)) if e.results else []
            a.reasons.append("no recorded run yet" + (f" (last result file: {earlier[-1].name})" if earlier else ""))
        else:
            a.last_run = old["date"]
            if old["model"] != now["model"]:
                a.reasons.append(f"the model changed: {old['model']} -> {now['model']}")
            changed = [f for f, h in now["files"].items() if old["files"].get(f) != h]
            if changed:
                a.reasons.append("the agent changed: " + ", ".join(changed))
            if e.golden and old.get("golden") != now["golden"]:
                a.reasons.append(f"its answer key changed ({e.golden})")
            if e.watches_documents:
                new_docs = set(now["documents"]) - set(old.get("documents", []))
                if new_docs:
                    a.reasons.append("new document indexed: " + ", ".join(sorted(new_docs)))
            if e.watches_reviews:
                corrected, total = corrections_since(old["date"])
                if total >= MIN_REVIEWS and corrected / total >= CORRECTION_SHARE:
                    a.reasons.append(f"reviewers rejected or edited {corrected} of {total} test cases since "
                                     f"{old['date']}: the agent may have got worse")
        if e.golden_requirements:
            reviewed = golden_entries()
            for rid, is_reviewed in reviewed.items():
                if rid not in lookup.r.by_req:
                    a.fix_first.append(f"golden {rid} is not in the index any more: replace it")
                    continue
                f = lookup.facts(rid)
                if f.withdrawn_by:
                    a.fix_first.append(f"golden {rid} was withdrawn by {f.withdrawn_by}: replace it with another "
                                       "requirement in evals/testcase_golden.md")
                elif not is_reviewed:
                    continue
                elif old and old.get("golden_facts", {}).get(rid) not in (None, facts_hash(f)):
                    a.fix_first.append(f"golden {rid} changed since the last run" + (
                        f" (by {f.changed_by[-1]})" if f.changed_by else "") + ": update its golden entry to the new text")
                elif not old and f.changed_by:
                    a.fix_first.append(f"golden {rid} was changed by {f.changed_by[-1]}: check its golden entry "
                                       "matches the new text")
            waiting = [rid for rid, r in reviewed.items() if not r]
            if waiting:
                a.fix_first.append(f"{len(waiting)} golden entries are not reviewed and do not count: {', '.join(waiting)}")
        if name in ("script_eval", "execution_eval") and (drafts := draft_answers(e.golden)):
            a.fix_first.append(f"{len(drafts)} answers in {e.golden} are drafts: check them and set reviewed to true "
                               f"({', '.join(drafts)})")
        if e.watches_documents:
            uncovered = sorted(requirement_documents(lookup) - golden_documents(lookup))
            if uncovered:
                a.fix_first.append("no golden question covers " + ", ".join(uncovered) +
                                   ": add 3-5 questions for it to evals/golden.jsonl")
        out.append(a)
    return out


def summary_line(advice: list[Advice]) -> str:
    """One line for `testcase_agent next`."""
    due = [a for a in advice if a.reasons or a.fix_first]
    if not due:
        return "Evals: all up to date."
    return (f"Evals: {len(due)} need attention ({', '.join(a.name for a in due)}). "
            "See why: uv run python -W ignore -m rag_assistant.eval_advisor")


def main() -> None:
    advice = advise()
    due = [a for a in advice if a.reasons or a.fix_first]
    for a in due:
        print(f"\n{a.name}  ({a.measures}; last run: {a.last_run or 'not recorded'})")
        for f in a.fix_first:
            print(f"   FIX FIRST: {f}")
        for r in a.reasons:
            print(f"   why: {r}")
        print(f"   run: {a.command}" if a.reasons else "   (no reason to run it yet)")
    ok = [a.name for a in advice if not (a.reasons or a.fix_first)]
    print(f"\nUp to date: {', '.join(ok) if ok else 'none'}")
    print("An eval measures the agent. New requirements or change requests alone do not need one:"
          " the two reviews check them.")


if __name__ == "__main__":
    main()
