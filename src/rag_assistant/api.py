"""HTTP service for the assistant. Flagship #2 and #4 call this.

  uv run uvicorn rag_assistant.api:app --port 8000
  open http://localhost:8000/docs for the interactive API page

Endpoints
  POST /ask       question -> AnswerResult (the JSON contract, docs/scope.md A4)
  POST /retrieve  question -> ranked chunks with metadata; no LLM call, fast and repeatable
                  (Flagship #2 grounds its test cases on these)
  POST /feedback  request_id + up/down + comment -> stored in data/feedback.jsonl
  GET  /health    model name, chunk count, whether Ollama answers

Limits (docs/scope.md A5): one question at a time (a lock; gemma runs one request anyway),
questions up to 1,000 characters, no authentication (local only, out of scope for v1).
"""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from rag_assistant.answer import TRACE_DIR, AnswerResult, Assistant, Citation, citation_from
from rag_assistant.feedback import FEEDBACK_FILE, find_trace, record_feedback


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class RetrieveRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    k: int = Field(default=5, ge=1, le=20)


class RetrievedChunk(Citation):
    score: float


class FeedbackRequest(BaseModel):
    request_id: str = Field(min_length=1, max_length=64)
    rating: Literal["up", "down"]
    comment: str = Field(default="", max_length=500)


def create_app(make_assistant: Callable[[], Assistant] | None = None,
               trace_dir: Path = TRACE_DIR, feedback_file: Path = FEEDBACK_FILE) -> FastAPI:
    """Build the app. Tests pass a fake assistant and temp paths; production uses the defaults."""
    state: dict = {}
    lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if make_assistant is None:
            from rag_assistant.answer import load_assistant

            state["assistant"] = load_assistant(trace_dir=trace_dir)
        else:
            state["assistant"] = make_assistant()
        yield
        state.clear()

    app = FastAPI(title="RAG Knowledge Assistant", version="0.1.0", lifespan=lifespan)

    # Plain `def` endpoints run in a worker thread, so a slow model call does not block
    # the server; the lock keeps model calls one at a time.
    @app.post("/ask", response_model=AnswerResult)
    def ask(body: AskRequest) -> AnswerResult:
        with lock:
            return state["assistant"].ask(body.question.strip())

    @app.post("/retrieve", response_model=list[RetrievedChunk])
    def retrieve(body: RetrieveRequest) -> list[RetrievedChunk]:
        assistant: Assistant = state["assistant"]
        with lock:
            hits = assistant.retriever.search(body.question.strip(), k=body.k, max_links=assistant.max_links)
        return [RetrievedChunk(**citation_from(h).model_dump(), score=h.score) for h in hits]

    @app.post("/feedback")
    def feedback(body: FeedbackRequest) -> dict:
        trace = find_trace(body.request_id, trace_dir)
        if trace is None:
            raise HTTPException(status_code=404, detail=f"No answer with request_id {body.request_id!r}")
        record_feedback(trace, body.rating, body.comment, path=feedback_file)
        return {"saved": True, "request_id": body.request_id}

    @app.get("/health")
    def health() -> dict:
        assistant: Assistant = state["assistant"]
        settings = getattr(assistant.llm, "settings", None)
        ollama_ok = None
        if settings is not None:
            import httpx

            try:
                ollama_ok = httpx.get(f"{settings.base_url}/api/version", timeout=3).status_code == 200
            except httpx.HTTPError:
                ollama_ok = False
        return {"status": "ok", "model": getattr(settings, "model", "fake"),
                "chunks": len(assistant.retriever.metas), "ollama_reachable": ollama_ok}

    return app


app = create_app()  # what uvicorn serves
