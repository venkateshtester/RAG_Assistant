"""HTTP service for the assistant. Flagship #2 and #4 call this.

  uv run uvicorn rag_assistant.api:app --port 8000
  open http://localhost:8000/docs for the interactive API page

Endpoints
  POST /ask       question -> AnswerResult (the JSON contract, docs/scope.md A4)
  POST /retrieve  question -> ranked chunks with metadata; no LLM call, fast and repeatable
                  (Flagship #2 grounds its test cases on these)
  POST /analyze   requirement ID or section -> per requirement: facts (code), test conditions
                  with criterion and why (LLM), strict rule checks (code) and open items.
                  Requirement Analysis Agent, docs/scope_testcase_agent.md; rules in rules/.
                  facts_only=true skips the LLM (fast, exact).
  POST /context   add a context note (answer, change request, clarification) for requirement IDs
  POST /review/analyze  Agent 1 into the review file (new or changed requirements only; a
                  reviewed analysis is carried forward, R-A32) -> one line per requirement
  GET  /review/status   what is approved, what waits (R-A17)
  POST /generate  Agent 2 on approved requirements -> test cases, open items, coverage; writes the
                  Excel, JSON and coverage files like the CLI (same gate, same register)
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
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from rag_assistant.answer import TRACE_DIR, AnswerResult, Assistant, Citation, citation_from
from rag_assistant.feedback import FEEDBACK_FILE, find_trace, record_feedback
from rag_assistant.analysis import Analyzer, RequirementAnalysis
from rag_assistant.llm import RunStopped
from rag_assistant.notes import NOTES_FILE, ContextNote, NoteType, Role, add_note
from rag_assistant.requirements import FactsLookup, UnknownTarget
from rag_assistant.rules import RULES_DIR, load_rules
from rag_assistant.testdata import open_testdata


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class RetrieveRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    k: int = Field(default=5, ge=1, le=20)


class RetrievedChunk(Citation):
    score: float


class AnalyzeRequest(BaseModel):
    target: str = Field(min_length=1, max_length=200)  # "FR-24", "FR-24 FR-25", "3.5 Cart"
    facts_only: bool = False


class AnalyzeResponse(BaseModel):
    target: str
    requirements: list[RequirementAnalysis]


class TargetRequest(BaseModel):
    target: str = Field(min_length=1, max_length=200)


class GenerateRequest(TargetRequest):
    domain: str | None = None  # default: config DOMAIN; "none" switches the domain view off


class GenerateResponse(BaseModel):
    target: str
    test_cases: list[dict]
    open_items: list[dict]
    coverage: list[list[str]]  # the Summary sheet as label/value pairs
    files: list[str]


class ContextRequest(BaseModel):
    requirement_ids: list[str] = Field(min_length=1, max_length=20)
    author: str = Field(min_length=1, max_length=100)
    role: Role
    type: NoteType
    answers: str = ""
    text: str = Field(min_length=1, max_length=1000)


class FeedbackRequest(BaseModel):
    request_id: str = Field(min_length=1, max_length=64)
    rating: Literal["up", "down"]
    comment: str = Field(default="", max_length=500)


def create_app(make_assistant: Callable[[], Assistant] | None = None,
               trace_dir: Path = TRACE_DIR, feedback_file: Path = FEEDBACK_FILE,
               oq_links: dict[str, list[str]] | None = None, rules_dir: Path = RULES_DIR,
               notes_file: Path = NOTES_FILE, review_file: Path | None = None,
               output_dir: Path = Path("output"), register_file: Path | None = None,
               decisions_file: Path | None = None) -> FastAPI:
    """Build the app. Tests pass a fake assistant, temp paths and fixed open question links;
    production uses the defaults, and the agent links open questions at start-up (R-A39)."""
    state: dict = {}
    lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if make_assistant is None:
            from rag_assistant.answer import load_assistant

            state["assistant"] = load_assistant(trace_dir=trace_dir)
        else:
            state["assistant"] = make_assistant()
        assistant = state["assistant"]
        if oq_links is None:
            from rag_assistant.oq_links import build_lookup
            facts = build_lookup(assistant.retriever, assistant.llm, notes_file=notes_file)
        else:
            facts = FactsLookup(assistant.retriever, oq_links, notes_file=notes_file)
        state["data"] = open_testdata(trace_dir=trace_dir)
        state["analyzer"] = Analyzer(facts, assistant.llm, load_rules(rules_dir), trace_dir=trace_dir, data=state["data"])
        yield
        state.clear()

    app = FastAPI(title="RAG Knowledge Assistant", version="0.1.0", lifespan=lifespan)

    @app.exception_handler(RunStopped)
    def stopped(request, e: RunStopped) -> JSONResponse:
        """The budget counts from the start of the server; a restart begins a new one."""
        return JSONResponse(status_code=503, content={"detail": str(e)})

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

    @app.post("/analyze", response_model=AnalyzeResponse)
    def analyze(body: AnalyzeRequest) -> AnalyzeResponse:
        analyzer: Analyzer = state["analyzer"]
        try:
            if body.facts_only:
                found = [RequirementAnalysis(facts=f) for f in analyzer.facts.lookup(body.target)]
            else:
                with lock:  # model calls one at a time
                    found = analyzer.analyze(body.target)
        except UnknownTarget as e:
            raise HTTPException(status_code=404, detail=str(e))
        return AnalyzeResponse(target=body.target, requirements=found)

    def _review():
        from rag_assistant.review import REVIEW_FILE, ReviewFile
        return ReviewFile(review_file or REVIEW_FILE)

    @app.post("/review/analyze")
    def review_analyze(body: TargetRequest) -> dict:
        from rag_assistant.review import run_analysis
        try:
            with lock:
                lines = run_analysis(state["analyzer"], body.target, _review())
        except UnknownTarget as e:
            raise HTTPException(status_code=404, detail=str(e))
        return {"target": body.target, "lines": lines}

    @app.get("/review/status")
    def review_status() -> dict:
        from rag_assistant.review import gate
        review = _review()
        approved, waiting = gate([state["analyzer"].facts.facts(i) for i in review.sections], review)
        return {"approved": [a.analysis.facts.id for a in approved], "waiting": [w.text for w in waiting]}

    @app.post("/generate", response_model=GenerateResponse)
    def generate(body: GenerateRequest) -> GenerateResponse:
        from datetime import datetime

        from rag_assistant.config import DOMAIN
        from rag_assistant.review import gate
        from testcase_agent import coverage, register
        from testcase_agent.domain import load_domain
        from testcase_agent.export import write_excel, write_json
        from testcase_agent.generate import (DECISIONS_FILE, TestCaseAgent, number_open_items,
                                         one_entry_per_question)

        facts: FactsLookup = state["analyzer"].facts
        review = _review()
        try:
            approved, waiting = gate(facts.lookup(body.target), review)
            domain = load_domain(body.domain or DOMAIN)
        except UnknownTarget as e:
            raise HTTPException(status_code=404, detail=str(e))
        except (FileNotFoundError, ValueError) as e:
            raise HTTPException(status_code=422, detail=str(e))
        with lock:
            result = TestCaseAgent(state["assistant"].llm, load_rules(rules_dir), trace_dir=trace_dir, domain=domain,
                                   decisions_file=decisions_file or DECISIONS_FILE, data=state["data"]).generate(approved)
        result.open_items = one_entry_per_question(result.open_items + waiting, facts)  # R-T19
        number_open_items(result.open_items)
        register.sync_run(result.open_items, register_file or register.REGISTER_FILE)
        stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
        xlsx, js = output_dir / f"testcases-{stamp}.xlsx", output_dir / f"testcases-{stamp}.json"
        cov = output_dir / f"coverage-{stamp}.xlsx"
        write_excel(result, xlsx)
        write_json(result, js)
        rows = coverage.build(coverage.requirement_metadata(facts), review.sections, approved, result)
        run = {"Run": stamp, "Target": body.target, "Test cases file": xlsx.name,
               "Domain view": domain.title if domain else "off"}
        coverage.write(cov, *rows, result, run)
        return GenerateResponse(target=body.target, test_cases=[t.model_dump() for t in result.test_cases],
                                open_items=[i.model_dump() for i in result.open_items],
                                coverage=[[k, v] for k, v in coverage.summary(*rows, result, run) if k],
                                files=[str(xlsx), str(js), str(cov)])

    @app.post("/context", response_model=ContextNote)
    def context(body: ContextRequest) -> ContextNote:
        facts: FactsLookup = state["analyzer"].facts
        try:
            return add_note([i.strip().upper() for i in body.requirement_ids], body.author, body.role,
                            body.type, body.text, body.answers, path=notes_file,
                            known_ids=set(facts.r.by_req), known_questions=set(facts.questions))
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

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
