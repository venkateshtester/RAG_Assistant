"""Tests for feedback logging, the CLI rating prompt and the report. No model, temp files only."""

import json
from datetime import date

import pytest

from rag_assistant.answer import AnswerResult
from rag_assistant.cli import ask_for_feedback
from rag_assistant.feedback import read_jsonl, record_feedback
from rag_assistant.report import build_report, normalize

TODAY = date(2026, 12, 24)


def result(question="q", status="answered", request_id="abc123", verified=True):
    return AnswerResult(request_id=request_id, question=question, status=status, answer="a",
                        citations=[], verified=verified)


def test_feedback_is_appended_with_request_id(tmp_path):
    path = tmp_path / "fb.jsonl"
    record_feedback(result(), "up", path=path)
    record_feedback(result(request_id="def456"), "down", "  wrong section  ", path=path)
    records = read_jsonl(path)
    assert [(r["request_id"], r["rating"], r["comment"]) for r in records] == [
        ("abc123", "up", ""), ("def456", "down", "wrong section")]


def test_invalid_rating_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        record_feedback(result(), "meh", path=tmp_path / "fb.jsonl")


def test_read_jsonl_skips_broken_lines_and_reads_folders(tmp_path):
    (tmp_path / "a.jsonl").write_text('{"x": 1}\nnot json\n')
    (tmp_path / "b.jsonl").write_text('{"x": 2}\n')
    assert [r["x"] for r in read_jsonl(tmp_path)] == [1, 2]
    assert read_jsonl(tmp_path / "missing.jsonl") == []


@pytest.mark.parametrize("answers, rating", [(["y"], "up"), (["n", "missed GAP-04"], "down"), ([""], None)])
def test_cli_prompt(monkeypatch, tmp_path, answers, rating):
    import rag_assistant.cli as cli
    # store in a temp file, never in the real data/feedback.jsonl
    monkeypatch.setattr(cli, "record_feedback",
                        lambda r, rt, c="": record_feedback(r, rt, c, path=tmp_path / "fb.jsonl"))
    replies = iter(answers)
    stored = ask_for_feedback(result(), read=lambda prompt: next(replies))
    assert (stored["rating"] if stored else None) == rating
    if rating == "down":
        assert stored["comment"] == "missed GAP-04"


def trace(question, status, time="2026-12-24T10:00:00", verified=None, retrieved=("FR-03",), warnings=()):
    return {"time": time, "question": question, "status": status, "verified": verified,
            "request_id": "r1", "retrieved": [{"id": i} for i in retrieved], "warnings": list(warnings)}


def test_report_groups_unanswered_and_lists_feedback():
    traces = [
        trace("How do I reset my password?", "out_of_scope"),
        trace("how do I reset my password", "out_of_scope", time="2026-12-24T11:00:00"),
        trace("What is the refund policy?", "out_of_scope", retrieved=("BR-06",)),
        trace("What is FR-24?", "answered", verified=False, warnings=["unsupported claim: 'X' (reason)"]),
        trace("Old question", "out_of_scope", time="2026-10-01T10:00:00"),  # outside 30 days
    ]
    feedback = [{"time": "2026-12-24T10:05:00", "rating": "down", "question": "What is FR-24?",
                 "status": "answered", "cited_ids": ["FR-24"], "request_id": "r1", "comment": "too vague"},
                {"time": "2026-12-24T10:06:00", "rating": "up", "question": "q", "status": "answered",
                 "cited_ids": [], "request_id": "r2", "comment": ""}]
    text = build_report(traces, feedback, days=30, today=TODAY)
    assert "- Questions asked: 4" in text
    assert "refused: 3" in text
    assert "1 up, 1 down" in text
    assert "| 2 | how do I reset my password | 2026-12-24 | FR-03 |" in text
    assert "| 1 | What is the refund policy? | 2026-12-24 | BR-06 |" in text
    assert "Old question" not in text
    assert "too vague" in text
    assert "'X' (reason)" in text


def test_report_with_no_data_says_none():
    text = build_report([], [], days=30, today=TODAY)
    assert "- Questions asked: 0" in text and text.count("None.") == 3


def test_normalize_groups_variants():
    assert normalize("How do I reset my password?") == normalize("how do i  reset my password")
