"""The LangGraph graphs: which path a run takes, and that every loop ends. What each node does is
tested in the tests of its agent."""

import pytest
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, StateGraph

from rag_assistant.analysis import MAX_ATTEMPTS, Analyzer
from rag_assistant.answer import Assistant, AskState
from rag_assistant.config import GRAPH_LIMITS
from rag_assistant.llm import FakeLLMClient, LLMError
from rag_assistant.rules import load_rules
from script_agent.pipeline import build_graph
from testcase_agent.generate import TestCaseAgent, after_writing
from test_answer import StubRetriever, answer


class DownLLM:
    """A model that never answers."""
    calls = 0

    def chat(self, *_, **__):
        self.calls += 1
        raise LLMError("down")


def path(graph, start) -> list[str]:
    return [name for update in graph.stream(start, GRAPH_LIMITS, stream_mode="updates") for name in update]


def ask_start(question="q") -> AskState:
    return {"question": question, "started": 0.0, "timings": {}, "extra": []}


def test_a_refusal_skips_the_verifier():
    a = Assistant(StubRetriever(), FakeLLMClient([answer("out_of_scope")]), verify=True, trace_dir=None)
    assert path(a.graph, ask_start()) == ["plan", "retrieve", "answer", "check", "finish"]


def test_after_writing_asks_twice_then_hands_over():
    good, no_title, empty = {"title": "t", "steps": [1]}, {"title": "", "steps": [1]}, {"title": "", "steps": []}
    assert after_writing({"parsed": good, "attempts": 1}) == "build_steps"
    assert after_writing({"parsed": {}, "attempts": 1}) == "write"
    assert after_writing({"parsed": no_title, "attempts": 1}) == "write"
    assert after_writing({"parsed": no_title, "attempts": 2}) == "build_steps"
    assert after_writing({"parsed": empty, "attempts": 2}) == "hand_over"


def test_a_model_that_is_down_is_asked_twice_and_no_more():
    from test_testcase_agent import DRAFT, approved
    llm = DownLLM()
    r = TestCaseAgent(llm, load_rules(), trace_dir=None).generate([approved([DRAFT])])
    assert llm.calls == MAX_ATTEMPTS
    assert r.test_cases[0].status == "Needs clarification"


def test_every_graph_has_the_nodes_the_readme_shows():
    llm = FakeLLMClient([])
    graphs = [Assistant(StubRetriever(), llm, trace_dir=None).graph, Analyzer(None, llm, load_rules(), trace_dir=None).graph,
              TestCaseAgent(llm, load_rules(), trace_dir=None).graph, build_graph(*[None] * 9)]
    assert [set(g.get_graph().nodes) - {"__start__", "__end__"} for g in graphs] == [
        {"follow_up", "plan", "rewrite", "retrieve", "answer", "check", "verify", "finish"},
        {"prepare", "check_screenshots", "ask_model", "apply_rules", "check_dependencies", "pick_data", "finish"},
        {"prepare", "fetch_data", "write", "hand_over", "build_steps", "check_steps", "finish"},
        {"check_case", "rerun", "explore", "write", "test", "prove"}]


def test_the_step_limit_stops_a_routing_bug():
    g = StateGraph(AskState)
    g.add_node("loop", lambda s: {"text": "again"})
    g.add_edge(START, "loop")
    g.add_edge("loop", "loop")
    with pytest.raises(GraphRecursionError):
        g.compile().invoke({"question": "q"}, GRAPH_LIMITS)
