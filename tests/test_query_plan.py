"""Tests for the list-question planner. FakeLLMClient stands in for gemma."""

from rag_assistant.llm import FakeLLMClient
from rag_assistant.query_plan import plan_query

SECTIONS = ["3.5 Cart", "6. Observed gaps and open questions"]
NULLS = {"section": None, "id_type": None, "basis_status": None, "priority": None, "severity": None}


def reply(**fields) -> str:
    import json
    return json.dumps({**NULLS, **fields})


def test_ordinary_question_makes_no_llm_call():
    fake = FakeLLMClient([])
    assert not plan_query("What is FR-24?", fake, SECTIONS).is_list
    assert fake.calls == []


def test_one_property_becomes_a_simple_filter():
    plan = plan_query("List all high severity gaps", FakeLLMClient([reply(severity="High")]), SECTIONS)
    assert plan.where == {"severity": "High"}


def test_several_properties_are_combined_with_and():
    fake = FakeLLMClient([reply(section="3.5 Cart", basis_status="Proposed")])
    plan = plan_query("Which cart requirements are proposed?", fake, SECTIONS)
    assert plan.where == {"$and": [{"section": "3.5 Cart"}, {"basis_status": "Proposed"}]}


def test_unknown_section_is_ignored():
    fake = FakeLLMClient([reply(section="9. Payments")])
    assert not plan_query("List all payment requirements", fake, SECTIONS).is_list


def test_all_nulls_or_bad_reply_means_normal_search():
    assert not plan_query("List all risky things", FakeLLMClient([reply()]), SECTIONS).is_list
    assert not plan_query("List all risky things", FakeLLMClient(["not json"]), SECTIONS).is_list
