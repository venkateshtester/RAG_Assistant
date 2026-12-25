"""Tests for the HTTP API. A fake LLM and a stub retriever: no model, no network."""

import json

import pytest
from fastapi.testclient import TestClient

from rag_assistant.answer import Assistant
from rag_assistant.api import create_app
from rag_assistant.llm import FakeLLMClient
from rag_assistant.retrieve import Hit

META = {"FR-24": {"section": "3.5 Cart", "kind": "table_row", "basis_status": "Proposed", "req_id": "FR-24"},
        "GAP-04": {"section": "6. Observed gaps", "kind": "table_row", "req_id": "GAP-04", "severity": "Medium"}}


class StubRetriever:
    def __init__(self):
        self.hits = [Hit(f"doc::{i}", f"Document: T\nSection: S\ntext of {i}", m, 0.9) for i, m in META.items()]
        self.metas = {h.chunk_id: h.metadata for h in self.hits}
        self.ids = list(self.metas)

    def search(self, question, k=5, **kwargs):
        return self.hits[:k]


@pytest.fixture
def client(tmp_path):
    replies = [json.dumps({"answer": "100,000 is accepted [GAP-04].", "status": "answered"})] * 5
    app = create_app(lambda: Assistant(StubRetriever(), FakeLLMClient(replies), verify=False,
                                       trace_dir=tmp_path / "traces"),
                     trace_dir=tmp_path / "traces", feedback_file=tmp_path / "feedback.jsonl",
                     oq_links={}, notes_file=tmp_path / "notes.jsonl")
    with TestClient(app) as c:  # `with` runs the startup that loads the assistant
        c.tmp = tmp_path
        yield c


def test_ask_returns_the_contract(client):
    body = client.post("/ask", json={"question": "What if quantity is 100,000?"}).json()
    assert body["status"] == "answered"
    assert [c["id"] for c in body["citations"]] == ["GAP-04"]
    assert body["citations"][0]["severity"] == "Medium" and body["request_id"]


def test_question_length_is_limited(client):
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "x" * 1001}).status_code == 422


def test_retrieve_returns_chunks_with_metadata_and_no_llm_call(client):
    chunks = client.post("/retrieve", json={"question": "cart limit", "k": 1}).json()
    assert [(c["id"], c["basis_status"], c["score"]) for c in chunks] == [("FR-24", "Proposed", 0.9)]


def test_feedback_is_linked_to_a_real_answer(client):
    request_id = client.post("/ask", json={"question": "q"}).json()["request_id"]
    ok = client.post("/feedback", json={"request_id": request_id, "rating": "down", "comment": "too short"})
    assert ok.json() == {"saved": True, "request_id": request_id}
    stored = json.loads((client.tmp / "feedback.jsonl").read_text())
    assert (stored["rating"], stored["comment"], stored["cited_ids"]) == ("down", "too short", ["GAP-04"])


def test_feedback_for_unknown_answer_is_404(client):
    assert client.post("/feedback", json={"request_id": "nope", "rating": "up"}).status_code == 404


def test_feedback_rating_must_be_up_or_down(client):
    assert client.post("/feedback", json={"request_id": "x", "rating": "meh"}).status_code == 422


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "model": "fake", "chunks": 2, "ollama_reachable": None}


# --- /analyze: Requirement Analysis Agent, step 1a (facts only) ---

@pytest.fixture
def analyze_client(tmp_path):
    from rag_assistant.retrieve import Retriever
    from test_requirements import FakeCollection

    reply = "C | positive | AC1 | quantity 1 is accepted | lower limit | none"
    app = create_app(lambda: Assistant(Retriever(FakeCollection(), embedder=None), FakeLLMClient([reply]),
                                       verify=False, trace_dir=tmp_path / "traces"),
                     trace_dir=tmp_path / "traces", feedback_file=tmp_path / "f.jsonl",
                     oq_links={"oq02": ["FR-24"]}, notes_file=tmp_path / "notes.jsonl")
    with TestClient(app) as c:
        yield c


def test_analyze_returns_facts_for_a_section(analyze_client):
    body = analyze_client.post("/analyze", json={"target": "3.5 Cart", "facts_only": True}).json()
    assert [r["facts"]["id"] for r in body["requirements"]] == ["FR-23", "FR-24"]
    fr24 = body["requirements"][1]["facts"]
    assert fr24["acceptance_criteria"] == "Only whole numbers from 1 to the maximum are accepted"
    assert [c["id"] for c in fr24["linked"]] == ["GAP-04"]
    assert fr24["open_questions"][0]["id"] == "oq02"


def test_analyze_unknown_target_is_404(analyze_client):
    assert analyze_client.post("/analyze", json={"target": "FR-99"}).status_code == 404


def test_analyze_returns_conditions_with_why(analyze_client):
    [fr24] = analyze_client.post("/analyze", json={"target": "FR-24"}).json()["requirements"]
    c = fr24["conditions"][0]
    assert (c["id"], c["covers"], c["why"]) == ("FR-24-C1", "AC1", "lower limit")
    assert any(i["type"] == "open question" for i in fr24["open_items"])


def test_context_note_answers_open_question(analyze_client):
    note = analyze_client.post("/context", json={
        "requirement_ids": ["fr-24"], "author": "Asha", "role": "PO", "type": "answer",
        "answers": "oq02", "text": "Maximum quantity per item is 10."}).json()
    assert note["id"] == "CN-001" and note["requirement_ids"] == ["FR-24"]
    [fr24] = analyze_client.post("/analyze", json={"target": "FR-24", "facts_only": True}).json()["requirements"]
    assert fr24["facts"]["open_questions"] == [] and fr24["facts"]["notes"][0]["id"] == "CN-001"


def test_context_note_with_unknown_id_is_422(analyze_client):
    r = analyze_client.post("/context", json={"requirement_ids": ["FR-99"], "author": "A", "role": "PO",
                                              "type": "clarification", "text": "x"})
    assert r.status_code == 422
