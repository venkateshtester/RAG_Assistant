"""The eval advisor says which evals to run and why (no model). Fake index, temp feedback file."""

import json

from rag_assistant import eval_advisor as ea
from rag_assistant.requirements import FactsLookup
from rag_assistant.retrieve import Retriever
from test_change_requests import CR_02, CRCollection
from test_requirements import FakeCollection


def lookup(*changes):
    return FactsLookup(Retriever(CRCollection(list(changes)), embedder=None), {})


def current_stamps(lk):
    return {name: ea.snapshot(name, lk) for name in ea.EVALS}


def by_name(advice):
    return {a.name: a for a in advice}


def test_no_recorded_run_suggests_each_eval_once():
    advice = ea.advise(lookup(), stamps={})
    assert all(any("no recorded run" in r for r in a.reasons) for a in advice)


def test_nothing_changed_nothing_to_run(tmp_path, monkeypatch):
    monkeypatch.setattr(ea, "FEEDBACK", tmp_path / "none.jsonl")
    lk = lookup()
    advice = by_name(ea.advise(lk, current_stamps(lk)))
    assert all(a.reasons == [] for a in advice.values())


def test_agent_change_and_model_change_are_named(tmp_path, monkeypatch):
    monkeypatch.setattr(ea, "FEEDBACK", tmp_path / "none.jsonl")
    lk = lookup()
    stamps = current_stamps(lk)
    stamps["analysis_eval"]["files"]["rules/analysis.md"] = "old"
    stamps["verifier_eval"]["model"] = "llama3:8b"
    advice = by_name(ea.advise(lk, stamps))
    assert advice["analysis_eval"].reasons == ["the agent changed: rules/analysis.md"]
    assert advice["verifier_eval"].reasons[0].startswith("the model changed: llama3:8b ->")
    assert advice["retrieval_eval"].reasons == []  # its files did not change


def test_new_requirements_alone_need_no_eval_but_a_changed_golden_needs_a_fix_first(tmp_path, monkeypatch):
    monkeypatch.setattr(ea, "FEEDBACK", tmp_path / "none.jsonl")
    monkeypatch.setattr(ea, "golden_entries", lambda: {"FR-24": True})  # approved, whatever the real key says today
    before = lookup()
    stamps = current_stamps(before)
    after = lookup(CR_02)  # CR-02 changes FR-24, a golden requirement
    a = by_name(ea.advise(after, stamps))["analysis_eval"]
    assert a.reasons == []  # data changed, the agent did not
    assert any("golden FR-24 changed since the last run (by CR-02)" in f for f in a.fix_first)


def test_many_reviewer_corrections_suggest_agent2_evals(tmp_path, monkeypatch):
    feedback = tmp_path / "fb.jsonl"
    rows = [{"review": r, "date": "2099-01-01"} for r in ["Rejected"] * 3 + ["Edited"] + ["Accepted"] * 2]
    feedback.write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setattr(ea, "FEEDBACK", feedback)
    lk = lookup()
    a = by_name(ea.advise(lk, current_stamps(lk)))["verifier_eval"]
    assert a.reasons == [f"reviewers rejected or edited 4 of 6 test cases since {a.last_run}: the agent may have got worse"]


def test_new_document_is_a_reason_for_the_rag_evals(tmp_path, monkeypatch):
    monkeypatch.setattr(ea, "FEEDBACK", tmp_path / "none.jsonl")
    lk = lookup()
    stamps = current_stamps(lk)
    stamps["retrieval_eval"]["documents"] = []
    a = by_name(ea.advise(lk, stamps))["retrieval_eval"]
    assert any(r.startswith("new document indexed") for r in a.reasons)


def test_summary_line_for_next():
    assert ea.summary_line([]) == "Evals: all up to date."
    line = ea.summary_line([ea.Advice("analysis_eval", "cmd", "m", reasons=["x"])])
    assert "1 need attention (analysis_eval)" in line and "eval_advisor" in line


def test_draft_answers_of_the_script_eval_are_a_fix_first(tmp_path, monkeypatch):
    monkeypatch.setattr(ea, "FEEDBACK", tmp_path / "none.jsonl")
    monkeypatch.setattr(ea, "draft_answers", lambda golden: ["S01", "D02"])
    lk = lookup()
    a = by_name(ea.advise(lk, current_stamps(lk)))["script_eval"]
    assert a.reasons == [] and "2 answers" in a.fix_first[0] and "(S01, D02)" in a.fix_first[0]
