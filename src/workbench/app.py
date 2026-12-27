"""The web server of the workbench: one short function per address, the work is in the other modules.

Start it with: uv run python -m workbench

Safety (docs/scope_ui.md, U10): there is no login, so it answers this computer only by default. Requests that
change something need the X-Who header, which another website cannot send, and only known host names are served.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import unquote

from fastapi import Body, Depends, FastAPI, Header, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from rag_assistant.followup import MAX_TURNS
from rag_assistant.llm import LLMError, RunStopped
from workbench import board, documents, evals, executions, mismatch, reviews, scripts, sheet, store
from workbench.jobs import ROLES, Runner
from workbench.store import Problem, one_line, output_file

STATIC = Path(__file__).parent / "static"
REPORT = Path("automation/cucumber-report")
# In its box the report has no browser storage, which it needs to start. This gives it an empty one.
STORAGE = ("<script>try { localStorage } catch { Object.defineProperty(window, 'localStorage', "
           "{ value: { getItem: () => null, setItem() {}, removeItem() {} } }) }</script>")
CSP = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"


def who(x_who: str = Header(default="")) -> dict:
    """Name and role as set in the page. A label for notes and the audit log, not a login."""
    try:
        data = json.loads(unquote(x_who))
        return {"name": one_line(data.get("name"), 60), "role": data["role"] if data.get("role") in ROLES else ""}
    except (ValueError, AttributeError):
        raise Problem("The page is out of date. Reload it.", 400)


def named(person: dict = Depends(who)) -> dict:
    if not person["name"] or not person["role"]:
        raise Problem("Set your name and role first (top right). They are stored with what you decide.")
    return person


def create_app(make_assistant: Callable | None = None, hosts: tuple[str, ...] = ("localhost", "127.0.0.1")) -> FastAPI:
    """Tests pass a fake assistant and run in a temporary folder."""
    chat: dict = {"assistant": None}
    chat_lock = threading.Lock()  # one question at a time: one local model

    def job_done(job: dict) -> None:
        if job["kind"] == "index":  # the chat and the facts must see the new document
            store.forget_index()
            chat["assistant"] = None

    runner = Runner(job_done)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        runner.tidy()
        yield
        if runner.current:
            runner.stop({"name": "server stop", "role": ""})

    app = FastAPI(title="Workbench", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts))
    app.state.runner = runner

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method not in ("GET", "HEAD") and "x-who" not in request.headers:
            return JSONResponse({"detail": "This request did not come from the workbench page."}, 403)
        response = await call_next(request)
        # The test report holds text from the tested site: it runs in a box without access to this page.
        response.headers["Content-Security-Policy"] = ("sandbox allow-scripts allow-popups" if request.url.path.startswith("/report")
                                                       else CSP)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(Problem)
    def problem(request, e: Problem) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, e.status)

    # ---- overview -----------------------------------------------------------------------------------

    @app.get("/api/status")
    def status() -> dict:
        from rag_assistant.eval_advisor import model_name
        from rag_assistant.providers import choice
        provider = choice()[0]
        ok = True
        if provider == "ollama":
            import httpx

            from rag_assistant.config import LLMSettings
            try:
                ok = httpx.get(f"{LLMSettings.from_env().base_url}/api/version", timeout=2).status_code == 200
            except httpx.HTTPError:
                ok = False
        job = runner.current
        return {"provider": provider, "model": model_name(), "model_ok": ok, "job": runner.get(job["id"], 10**12) if job else None}

    @app.get("/api/environments")
    def environments() -> dict:
        from rag_assistant.environment import available
        now, found = available()
        return {"now": now, "all": [{"name": n, "address": a} for n, a in found.items()]}

    @app.get("/api/overview")
    def overview() -> dict:
        return board.show()

    # ---- Agent 1: chat --------------------------------------------------------------------------------

    @app.post("/api/ask")
    def ask(body: dict = Body(), person: dict = Depends(who)) -> dict:
        question = one_line(body.get("question"), 1001)
        if not 1 <= len(question) <= 1000:
            raise Problem("Ask a question of at most 1,000 characters.")
        # The page sends the conversation along, so the server keeps none. It is only used to complete a follow-up.
        earlier = body.get("turns") if isinstance(body.get("turns"), list) else []
        turns = [(one_line(t.get("question")), one_line(t.get("answer"), 5000)) for t in earlier[-MAX_TURNS:] if isinstance(t, dict)]
        with chat_lock:
            try:
                if chat["assistant"] is None:
                    from rag_assistant.answer import load_assistant
                    chat["assistant"] = (make_assistant or load_assistant)()
                result = chat["assistant"].ask(question, turns)
            except (LLMError, RunStopped, ValueError) as e:
                raise Problem(str(e), 503)
        if failed := next((w for w in result.warnings if w.startswith("answer call failed")), None):
            # otherwise a model that is down looks like "not in the document"
            raise Problem(f"The model gave no answer, so this says nothing about the document. {failed.partition(': ')[2]}", 503)
        return result.model_dump()

    @app.post("/api/feedback")
    def feedback(body: dict = Body(), person: dict = Depends(who)) -> dict:
        from rag_assistant.answer import TRACE_DIR
        from rag_assistant.feedback import find_trace, record_feedback
        trace = find_trace(str(body.get("request_id")), TRACE_DIR)
        if trace is None or body.get("rating") not in ("up", "down"):
            raise Problem("This answer is not on record any more.", 404)
        record_feedback(trace, body["rating"], one_line(body.get("comment"), 500))
        return {"saved": True}

    # ---- Agent 2: review, test cases, open items ----------------------------------------------------------

    @app.get("/api/reviews/{rid}")
    def review(rid: str) -> dict:
        return reviews.show(rid)

    @app.put("/api/reviews/{rid}")
    def save_review(rid: str, form: dict = Body(), person: dict = Depends(named)) -> dict:
        runner.busy_with("review")
        return reviews.save(rid, form, person)

    @app.get("/api/screenshots/{number}.png")
    def screenshot(number: str) -> FileResponse:
        return FileResponse(documents.picture(number), media_type="image/png")

    @app.get("/api/workbook")
    def workbook(name: str = "") -> dict:
        return sheet.show(name)

    @app.patch("/api/workbook/{name}/cases/{case_id}")
    def edit_case(name: str, case_id: str, change: dict = Body(), person: dict = Depends(named)) -> dict:
        runner.busy_with("excel")
        return sheet.edit_case(name, case_id, change, person)

    @app.patch("/api/workbook/{name}/items/{item_id}")
    def answer_item(name: str, item_id: str, body: dict = Body(), person: dict = Depends(named)) -> dict:
        runner.busy_with("excel")
        return sheet.answer_item(name, item_id, body.get("answer", ""), person)

    @app.get("/api/files/{name}")
    def download(name: str) -> FileResponse:
        return FileResponse(output_file(name), filename=name)

    # ---- mismatches ----------------------------------------------------------------------------------------

    @app.get("/api/mismatches")
    def mismatches(name: str = "") -> dict:
        return mismatch.find(name)

    @app.post("/api/mismatches/answer")
    def settle(body: dict = Body(), person: dict = Depends(named)) -> dict:
        """Write the answer a person chose to the side that does not have it."""
        runner.busy_with("review")
        runner.busy_with("excel")
        text = one_line(body.get("answer"), 600)
        if body.get("to") == "excel":
            sheet.answer_item(str(body.get("workbook")), str(body.get("item")), text, person)
        elif body.get("to") == "review":
            reviews.answer(str(body.get("requirement")), str(body.get("label")), str(body.get("text")), text, person)
        else:
            raise Problem("Choose which side to change.")
        return mismatch.find(str(body.get("workbook")))

    # ---- Agent 3 ---------------------------------------------------------------------------------------------

    @app.get("/api/executions")
    def execution_list(name: str = "") -> dict:
        return executions.overview(name)

    @app.get("/api/executions/{case_id}")
    def execution(case_id: str, name: str = "") -> dict:
        return executions.show(case_id, name)

    @app.get("/api/evidence/{run}/{case_id}/{file}")
    def evidence(run: str, case_id: str, file: str) -> FileResponse:
        path = executions.evidence(run, case_id, file)
        # only our own pictures open in the browser; a file from the tested application is downloaded
        return FileResponse(path) if path.suffix == ".png" else FileResponse(path, filename=path.name, media_type="application/octet-stream")

    # ---- Agent 4 ---------------------------------------------------------------------------------------------

    @app.get("/api/scripts")
    def script_list(name: str = "") -> dict:
        return scripts.overview(name)

    @app.get("/api/scripts/{case_id}")
    def script(case_id: str, name: str = "") -> dict:
        return scripts.show(case_id, name)

    @app.get("/api/automation.zip")
    def project() -> Response:
        return Response(scripts.project_zip(), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="automation.zip"'})

    # ---- evals and documents -------------------------------------------------------------------------------------

    @app.get("/api/evals")
    def eval_list() -> dict:
        return {"evals": evals.show(runner.recent(200, "eval")), "real_use": evals.real_use()}

    @app.get("/api/documents")
    def document_list() -> list[dict]:
        return documents.show()

    @app.put("/api/documents/{name}")
    async def add_document(name: str, request: Request, replace: bool = False, person: dict = Depends(named)) -> dict:
        from starlette.concurrency import run_in_threadpool
        content = bytearray()
        async for part in request.stream():
            content += part
            if len(content) > documents.MAX_BYTES:
                raise Problem("The file is larger than 10 MB.")
        return await run_in_threadpool(documents.add, name, bytes(content), replace, person)

    # ---- runs -----------------------------------------------------------------------------------------------------

    @app.get("/api/jobs")
    def jobs(kind: str = "") -> list[dict]:
        return runner.recent(kind=kind)

    @app.post("/api/jobs/{kind}")
    def start(kind: str, params: dict = Body(default={}), person: dict = Depends(who)) -> dict:
        return runner.start(kind, params, person)

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str, offset: int = 0) -> dict:
        return runner.get(job_id, offset)

    @app.post("/api/stop")
    def stop(person: dict = Depends(who)) -> dict:
        runner.stop(person)
        return {"stopping": True}

    # ---- the page itself ---------------------------------------------------------------------------------------------

    @app.get("/report/{path:path}")
    def report(path: str) -> Response:
        """The newest test report. Made again by every run, so it is looked up each time."""
        file = (REPORT / (path or "index.html")).resolve()
        if not file.is_relative_to(REPORT.resolve()) or not file.is_file():
            raise Problem("There is no test report yet. Run a script first.", 404)
        if file.suffix == ".html":
            return HTMLResponse(file.read_text().replace("<head>", "<head>" + STORAGE, 1))
        return FileResponse(file)

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="page")
    return app
