"""Tests for query rewriting. FakeLLMClient stands in for gemma."""

import json

from rag_assistant.llm import FakeLLMClient
from rag_assistant.rewrite import rewrite_query


def test_rewrite_returns_both_queries():
    fake = FakeLLMClient([json.dumps({"rewrite": "PIN code validation rules",
                                      "hypothetical": "ID: BR-05 | Rule: PIN code must be 6 digits"})])
    assert rewrite_query("postal code checks?", fake).queries == [
        "PIN code validation rules", "ID: BR-05 | Rule: PIN code must be 6 digits"]


def test_question_with_an_id_is_not_rewritten():
    fake = FakeLLMClient([])
    assert rewrite_query("What is FR-24?", fake).queries == []
    assert fake.calls == []


def test_bad_reply_means_no_extra_queries():
    assert rewrite_query("postal code?", FakeLLMClient(["not json"])).queries == []
