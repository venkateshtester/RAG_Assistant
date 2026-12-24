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

    def search(self, question, k=5, **kwargs):
        return self.hits[:k]


@pytest.fixture
def client(tmp_path):
    replies = [json.dumps({"answer": "100,000 is accepted [GAP-04].", "status": "answered"})] * 5
    app = create_app(lambda: Assistant(StubRetriever(), FakeLLMClient(replies), verify=False,
                                       trace_dir=tmp_path / "traces"),
                     trace_dir=tmp_path / "traces", feedback_file=tmp_path / "feedback.jsonl")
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
