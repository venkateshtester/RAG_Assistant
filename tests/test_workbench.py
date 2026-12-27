"""The workbench (web page for the three agents). Fake model, fake collection, temporary folder: nothing real is touched."""

import json
import shutil
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from rag_assistant.analysis import Analyzer, OpenItem
from rag_assistant.answer import Assistant
from rag_assistant.llm import FakeLLMClient, LLMError
from rag_assistant.requirements import FactsLookup
from rag_assistant.retrieve import Retriever
from rag_assistant.review import ReviewFile, run_analysis
from rag_assistant.rules import load_rules
from test_analysis import GOOD, ScriptedLLM
from test_api import StubRetriever
from test_requirements import FakeCollection
from test_update import case
from testcase_agent.export import write_excel, write_json
from testcase_agent.generate import GenerationResult
from workbench import jobs, mismatch, sheet, store
from workbench.app import create_app

ROOT = Path(__file__).parent.parent
WHO = {"X-Who": json.dumps({"name": "Asha", "role": "PO"})}
NOBODY = {"X-Who": "{}"}
GAP = "how the user changes quantity is not described"
BOOK = "testcases-2026-01-01-1000.xlsx"


class BrokenLLM(FakeLLMClient):
    def chat(self, *args, **kwargs):
        raise LLMError("Ollama is not running")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A project folder with FR-24 analysed (not approved) and an Excel with one test case and two open items."""
    (tmp_path / "docs").mkdir()
    shutil.copy(ROOT / "docs" / "tc_template.xlsx", tmp_path / "docs")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    monkeypatch.chdir(tmp_path)
    lookup = FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24"]})
    for m in lookup.r.metas.values():  # two fields of the real index that the shared fake leaves out
        m.update(source="Requirements.docx", id_type=m.get("req_id", "").split("-")[0])
    monkeypatch.setattr(store, "facts", lambda: lookup)
    run_analysis(Analyzer(lookup, ScriptedLLM(["\n".join(GOOD)]), load_rules(), trace_dir=None), "FR-24", ReviewFile())
    items = [OpenItem(id="FR-24-OI-aaaaa", requirement_id="FR-24", type="knowledge gap", raised_for="PO", text=GAP),
             OpenItem(id="OI-bbbbb", requirement_id="FR-24", type="open question", raised_for="PO",
                      text="What is the maximum quantity per item?")]
    (tmp_path / "output").mkdir()
    result = GenerationResult(test_cases=[case("FR-24", 1, "quantity 1 is accepted", steps=2)], open_items=items)
    write_excel(result, tmp_path / "output" / BOOK)
    write_json(result, tmp_path / "output" / BOOK.replace("xlsx", "json"))
    return tmp_path


def make_client(llm=None):
    replies = [json.dumps({"answer": "100,000 is accepted [GAP-04].", "status": "answered"})] * 3
    make = lambda: Assistant(StubRetriever(), llm or FakeLLMClient(replies), verify=False)  # noqa: E731
    return TestClient(create_app(make, hosts=("testserver",)))


@pytest.fixture
def web(folder):
    with make_client() as c:
        yield c


def form(web, **changes):
    r = web.get("/api/reviews/FR-24").json()
    return {**{k: r[k] for k in ("stamp", "conditions", "items", "comments", "reviewed")}, **changes}


def titles():
    return {m["title"] for m in mismatch.find()["mismatches"]}


# ---- safety -----------------------------------------------------------------------------------------------------

def test_a_change_needs_the_header_that_other_websites_cannot_send(web):
    assert web.post("/api/ask", json={"question": "q"}).status_code == 403
    assert web.put("/api/reviews/FR-24", json={}).status_code == 403


def test_unknown_host_names_are_refused(web):
    assert web.get("/api/overview", headers={"Host": "evil.example"}).status_code == 400


def test_a_decision_needs_a_name_and_a_role(web):
    r = web.put("/api/reviews/FR-24", json=form(web), headers=NOBODY)
    assert r.status_code == 422 and "name and role" in r.json()["detail"]


@pytest.mark.parametrize("name", ["..%2Fautomation%2F.env", ".env", "nothing.xlsx", "%2Fetc%2Fpasswd"])
def test_only_files_in_output_can_be_downloaded(web, folder, name):
    (folder / "output" / ".env").write_text("secret")
    assert web.get(f"/api/files/{name}").status_code == 404


def test_the_test_report_runs_in_a_box(web, folder):
    report = folder / "automation" / "cucumber-report"
    report.mkdir(parents=True)
    (folder / "automation" / ".env").write_text("PASSWORD=secret")
    (report / "index.html").write_text("<html><head></head>report</html>")
    r = web.get("/report/")
    assert "report" in r.text and "localStorage" in r.text
    assert r.headers["content-security-policy"].startswith("sandbox") and "allow-same-origin" not in r.headers["content-security-policy"]
    assert web.get("/report/..%2F.env").status_code == 404


def test_the_page_and_every_module_it_names_exist(web):
    assert "script" in web.get("/").text
    app = web.get("/js/app.js").text
    for name in ("overview", "ask", "testcases", "review", "scripts", "mismatches", "evals", "documents"):
        assert web.get(f"/js/pages/{name}.js").status_code == 200, name
    assert "p.page && p.id === parts[0]" in app  # without p.page the start page opened a group heading


# ---- Agent 1 -----------------------------------------------------------------------------------------------------

def test_chat_answers_with_citations_and_stores_a_rating(web, folder):
    r = web.post("/api/ask", json={"question": "What if quantity is 100,000?"}, headers=NOBODY).json()
    assert r["status"] == "answered" and [c["id"] for c in r["citations"]] == ["GAP-04"]
    assert web.post("/api/feedback", json={"request_id": r["request_id"], "rating": "down"}, headers=NOBODY).json() == {"saved": True}
    assert (folder / "data" / "feedback.jsonl").exists()


def test_the_page_sends_the_conversation_so_a_follow_up_is_understood(folder):
    llm = FakeLLMClient([json.dumps({"question": "What is the severity of GAP-04?"}), json.dumps({"answer": "Medium [GAP-04].", "status": "answered"})])
    turns = [{"question": f"question {n}", "answer": "accepted [GAP-04]"} for n in range(8)]
    with make_client(llm) as c:
        r = c.post("/api/ask", json={"question": "What is its severity?", "turns": turns}, headers=NOBODY).json()
    assert r["question"] == "What is the severity of GAP-04?" and r["asked"] == "What is its severity?"
    assert len(llm.calls[0]["history"]) == 5


@pytest.mark.parametrize("turns", ["text", 5, None, ["text", 7], [{}]])
def test_a_damaged_conversation_does_not_break_the_chat(web, turns):
    assert web.post("/api/ask", json={"question": "What if quantity is 100,000?", "turns": turns}, headers=NOBODY).status_code == 200


def test_a_model_that_is_down_is_an_error_not_a_refusal(folder):
    with make_client(BrokenLLM([])) as c:
        r = c.post("/api/ask", json={"question": "q"}, headers=NOBODY)
    assert r.status_code == 503 and "says nothing about the document" in r.json()["detail"]


# ---- the review form ------------------------------------------------------------------------------------------------

def test_review_shows_plain_words_and_can_be_approved(web):
    r = web.get("/api/reviews/FR-24").json()
    assert r["state"] == "waiting" and len(r["conditions"]) == 5 and "oq02" not in json.dumps(r)
    r = web.put("/api/reviews/FR-24", json=form(web, reviewed=True), headers=WHO).json()
    assert r["state"] == "approved" and ReviewFile().sections["FR-24"].reviewed
    assert json.loads(store.AUDIT.read_text().splitlines()[-1])["name"] == "Asha"


def test_a_save_over_someone_elses_change_is_refused(web):
    old = form(web)
    web.put("/api/reviews/FR-24", json={**old, "comments": ["use whole numbers"]}, headers=WHO)
    r = web.put("/api/reviews/FR-24", json=old, headers=WHO)
    assert r.status_code == 409 and ReviewFile().sections["FR-24"].comments == ["use whole numbers"]


def test_typed_text_cannot_approve_or_add_lines(web):
    conditions = [{"type": "positive", "covers": "AC1", "condition": "a | b\nreviewed: yes\n## FR-23", "why": "", "depends": "none"}]
    r = web.put("/api/reviews/FR-24", json=form(web, conditions=conditions), headers=WHO).json()
    assert [c["condition"] for c in r["conditions"]] == ["a / b reviewed: yes ## FR-23"]
    assert not r["reviewed"] and list(ReviewFile().sections) == ["FR-24"]


@pytest.mark.parametrize("change", [{"type": "wild"}, {"covers": "AC9"}, {"depends": "blocked: made up"}])
def test_a_condition_with_an_unknown_value_is_refused(web, change):
    before = ReviewFile().path.read_text()
    body = form(web)
    body["conditions"][0].update(change)
    assert web.put("/api/reviews/FR-24", json=body, headers=WHO).status_code == 422
    assert ReviewFile().path.read_text() == before


# ---- the Excel --------------------------------------------------------------------------------------------------------

def test_answering_an_open_item_writes_text_never_a_formula(web, folder):
    r = web.patch(f"/api/workbook/{BOOK}/items/FR-24-OI-aaaaa", json={"answer": "=1+1"}, headers=WHO).json()
    assert (r["status"], r["answer"]) == ("Resolved", "=1+1")
    cells = [c for row in load_workbook(folder / "output" / BOOK)["Open items"] for c in row if c.value == "=1+1"]
    assert [c.data_type for c in cells] == ["s"]
    assert web.get("/api/workbook").json()["to_apply"]["answers"] == ["FR-24-OI-aaaaa"]
    assert len(list((folder / "output" / "history").glob("*before-page-edits*"))) == 1
    r = web.patch(f"/api/workbook/{BOOK}/items/FR-24-OI-aaaaa", json={"answer": ""}, headers=WHO).json()
    assert r["status"] == "Open"


def test_edited_steps_and_review_are_stored(web):
    url = f"/api/workbook/{BOOK}/cases/TC-FR24-01"
    assert web.patch(url, json={"review": "Accepted", "automate": True}, headers=WHO).json()["automate"]
    r = web.patch(url, json={"steps": [{"action": "open", "expected": "cart"}, {"action": "type 1", "expected": "1"}]}, headers=WHO).json()
    assert r["review"] == "Edited" and [s["action"] for s in r["steps"]] == ["open", "type 1"]
    assert web.patch(url, json={"steps": [{"action": "one", "expected": "x"}]}, headers=WHO).status_code == 422
    assert web.patch(url, json={"review": "Perfect"}, headers=WHO).status_code == 422


def test_an_excel_that_is_open_is_not_changed(web, folder):
    (folder / "output" / f"~${BOOK}").write_text("")
    r = web.patch(f"/api/workbook/{BOOK}/items/OI-bbbbb", json={"answer": "10"}, headers=WHO)
    assert r.status_code == 409 and "open in Excel" in r.json()["detail"]


# ---- mismatches ----------------------------------------------------------------------------------------------------------

def answer_review(web, value, text=GAP, reviewed=True):
    body = form(web, reviewed=reviewed)
    next(i for i in body["items"] if i["text"] == text)["answer"] = value
    assert web.put("/api/reviews/FR-24", json=body, headers=WHO).status_code == 200


def answer_excel(web, value, item="FR-24-OI-aaaaa"):
    assert web.patch(f"/api/workbook/{BOOK}/items/{item}", json={"answer": value}, headers=WHO).status_code == 200


def test_mismatch_different_answers_and_copying_one_over(web):
    answer_review(web, "with plus and minus buttons")
    answer_excel(web, "by typing")
    found = web.get("/api/mismatches").json()["mismatches"]
    m = next(m for m in found if m["fix"] == "answer")
    assert (m["title"], m["level"], m["review_answer"], m["excel_answer"]) == \
        ("Two different answers", "contradiction", "with plus and minus buttons", "by typing")
    body = {"workbook": BOOK, "requirement": "FR-24", "label": m["label"], "text": m["text"], "item": m["item"],
            "to": "review", "answer": m["excel_answer"]}
    after = web.post("/api/mismatches/answer", json=body, headers=WHO).json()["mismatches"]
    assert not [m for m in after if m["fix"] == "answer"]
    assert ReviewFile().sections["FR-24"].comments == [f'GAP "{GAP}": by typing']


def test_the_same_answer_in_other_case_is_no_mismatch(web):
    answer_review(web, "By typing.")
    answer_excel(web, "by typing")
    assert "Two different answers" not in titles()


def test_mismatch_answer_on_one_side_only(web):
    answer_excel(web, "by typing")
    assert "Answered only in the Excel" in titles()


def test_mismatch_different_numbers_about_one_subject(web):
    answer_review(web, "accept quantities up to 100,000")
    answer_excel(web, "10 items", "OI-bbbbb")
    assert "Possible contradiction: different numbers" in titles()


def test_mismatch_approval_and_conditions(web):
    assert "Test cases without a valid approval" in titles()
    web.put("/api/reviews/FR-24", json=form(web, reviewed=True), headers=WHO)
    assert "Test cases without a valid approval" not in titles()
    assert "Condition without a test case" in titles()  # the Excel has 1 of the 5


# ---- runs -------------------------------------------------------------------------------------------------------------------

def test_every_run_checks_its_values(web, folder):
    for kind, params in {"analyse": {"target": "FR-99"}, "generate": {"target": "--help"}, "update": {"workbook": "../x.xlsx"},
                         "scripts": {"workbook": BOOK, "cases": ["TC-1; rm -rf ."]}, "run_script": {"case": "TC-FR24-01"},
                         "tag": {"case": "TC-FR24-01", "tag": "great"}, "eval": {"name": "nothing"},
                         "index": {"document": "../secret.docx"}, "format_disk": {}}.items():
        assert web.post(f"/api/jobs/{kind}", json=params, headers=WHO).status_code in (404, 422), kind
    assert not list(folder.glob("data/ui/jobs/*"))


def test_update_is_stored_under_the_persons_name(folder):
    who = {"name": "--role=Tester", "role": "PO"}
    command = jobs.KINDS["update"].command({"workbook": BOOK, "who": who})
    assert command[-2:] == ["--author=--role=Tester", "--role=PO"]  # a name cannot become an option


def wait(web, job_id):
    for _ in range(100):
        job = web.get(f"/api/jobs/{job_id}").json()
        if job["status"] != "running":
            return job
        time.sleep(0.1)
    raise AssertionError("the run did not end")


def fake_run(monkeypatch, code, writes=()):
    monkeypatch.setitem(jobs.KINDS, "eval", jobs.Kind("Test run", lambda p: [sys.executable, "-c", code], writes))


def test_a_run_shows_its_log_and_progress(web, monkeypatch):
    fake_run(monkeypatch, "print('[1/2] a'); print('[2/2] b')")
    job = wait(web, web.post("/api/jobs/eval", json={"name": "x"}, headers=WHO).json()["id"])
    assert (job["status"], job["progress"], job["log"]) == ("done", [2, 2], "[1/2] a\n[2/2] b\n")
    line = json.loads(store.AUDIT.read_text().splitlines()[-1])
    assert line["name"] == "Asha" and line["params"] == {"name": "x"}  # the eval's name is not the person's


def test_a_failed_run_is_shown_as_failed(web, monkeypatch):
    fake_run(monkeypatch, "raise SystemExit('no model')")
    job = wait(web, web.post("/api/jobs/eval", json={}, headers=WHO).json()["id"])
    assert job["status"] == "failed" and "no model" in job["log"]


def test_one_run_at_a_time_protects_its_files_and_can_be_stopped(web, monkeypatch):
    fake_run(monkeypatch, "import time; time.sleep(60)", writes=("excel",))
    job = web.post("/api/jobs/eval", json={}, headers=WHO).json()
    assert web.post("/api/jobs/eval", json={}, headers=WHO).status_code == 409
    assert web.patch(f"/api/workbook/{BOOK}/items/OI-bbbbb", json={"answer": "10"}, headers=WHO).status_code == 409
    assert web.post("/api/stop", headers=WHO).json() == {"stopping": True}
    assert wait(web, job["id"])["status"] == "stopped"


def test_a_script_log_never_shows_the_login(web, folder, monkeypatch):
    auto = folder / "automation"
    (auto / "data").mkdir(parents=True)
    (auto / "data" / "test-data.json").write_text(json.dumps({"VALID_PASSWORD": {"env": "SHOP_PASSWORD"}}))
    monkeypatch.setitem(jobs.KINDS, "run_script", jobs.Kind("Run script", lambda p: [sys.executable, "-c", "print('typed s3cret-pw')"]))
    job = web.post("/api/jobs/run_script", json={}, headers=WHO).json()
    assert "SHOP" not in wait(web, job["id"])["log"].replace("VALID_PASSWORD", "") and "s3cret" not in wait(web, job["id"])["log"]  # not set up yet
    (auto / ".env").write_text("SHOP_PASSWORD=s3cret-pw\n")
    log = web.get(f"/api/jobs/{job['id']}").json()["log"]
    assert log.startswith("typed") and "s3cret" not in log


def test_the_page_chooses_the_environment_of_a_run(web, folder, monkeypatch):
    monkeypatch.delenv("TEST_ENV", raising=False)
    monkeypatch.delenv("BASE_URL", raising=False)
    auto = folder / "automation"
    (auto / "data").mkdir(parents=True)
    (auto / "data" / "test-data.json").write_text(json.dumps({"VALID_PASSWORD": {"env": "VALID_PASSWORD"}}))
    (auto / ".env.uat").write_text("BASE_URL=https://uat.test\nVALID_PASSWORD=uat-secret\n")  # there is no .env at all
    assert web.get("/api/environments").json() == {"now": "", "all": [{"name": "", "address": ""}, {"name": "uat", "address": "https://uat.test"}]}
    code = "import os; print(os.environ.get('TEST_ENV'), 'uat-secret')"
    monkeypatch.setitem(jobs.KINDS, "run_script", jobs.Kind("Run script", lambda p: [sys.executable, "-c", code], opens_app=True))
    job = wait(web, web.post("/api/jobs/run_script", json={"env": "uat"}, headers=WHO).json()["id"])
    assert job["log"].startswith("uat ") and "uat-secret" not in job["log"] and job["command"].startswith("TEST_ENV=uat ")
    for kind, env in (("run_script", "prod"), ("run_script", "../x"), ("weekly", "uat")):
        assert web.post(f"/api/jobs/{kind}", json={"env": env}, headers=WHO).status_code == 422
    assert all(jobs.KINDS[k].opens_app for k in ("execute", "scripts", "tag"))


# ---- documents ------------------------------------------------------------------------------------------------------------------

def word_file(path, rid="FR-90"):
    import docx
    d = docx.Document()
    d.add_heading("3. Functional requirements", 1)
    t = d.add_table(rows=2, cols=3)
    for row, texts in zip(t.rows, (("ID", "The system shall", "Acceptance criteria"), (rid, "keep a wishlist", "25 products fit"))):
        for c, text in zip(row.cells, texts):
            c.text = text
    d.save(path)
    return path.read_bytes()


def test_a_document_is_checked_before_it_is_stored(web, folder):
    def put(name, content, extra=""):
        return web.put(f"/api/documents/{name}{extra}", content=content, headers=WHO)
    good = word_file(folder / "x.docx")
    assert put("wish.docx", good).json()["ids"] == {"FR": 1}
    assert put("wish.docx", good).status_code == 409 and put("wish.docx", good, "?replace=true").status_code == 200
    assert put("notes.pdf", good).status_code == 422 and put("fake.docx", b"not word").status_code == 422
    assert {f.name for f in (folder / "docs").iterdir()} == {"tc_template.xlsx", "wish.docx"}


def test_a_picture_is_shown_by_its_number_only(web, folder):
    shots = folder / "data" / "screenshots"
    shots.mkdir(parents=True)
    (shots / "SCR-01.png").write_bytes(b"picture")
    (shots / "secret.png").write_bytes(b"no")
    assert web.get("/api/screenshots/SCR-01.png").content == b"picture"
    assert web.get("/api/screenshots/SCR-02.png").status_code == web.get("/api/screenshots/secret.png").status_code == 404


# ---- overview -----------------------------------------------------------------------------------------------------------------------

def test_overview_counts_and_next_steps(web):
    d = web.get("/api/overview").json()
    row = next(r for r in d["requirements"] if r["id"] == "FR-24")
    assert (row["state"], row["next"], row["cases"]) == ("waiting", "Review", 1)
    assert {s["name"]: s["count"] for s in d["stages"]}["Analysed"] == 1 and d["workbook"] == BOOK


def test_every_page_answers_before_there_is_any_excel(web, folder):
    for f in (folder / "output").glob("testcases-*"):
        f.unlink()
    assert web.get("/api/overview").status_code == 200 and web.get("/api/documents").status_code == 200
    for address in ("workbook", "mismatches", "scripts"):
        assert web.get(f"/api/{address}").status_code == 404, address


def test_a_script_page_finds_the_newest_excel_that_has_the_case(web, folder):
    result = GenerationResult(test_cases=[case("FR-23", 1, "total")])
    write_excel(result, folder / "output" / "testcases-2026-02-01-1000.xlsx")
    from workbench import scripts
    assert sheet.pick().name.startswith("testcases-2026-02") and scripts._find("TC-FR24-01", "")[0].name == BOOK


# ---- Agent 3: test execution -------------------------------------------------------------------------------------------------

def executed(folder, case_id, status="Pass"):
    """What a run of the execution agent leaves behind."""
    from execution_agent.excel import write_results
    from execution_agent.results import HISTORY, steps_hash
    from script_agent.cases import read_cases
    from script_agent.learn import add_line
    path = folder / "output" / BOOK
    c = next(c for c in read_cases(path, marked_only=False)[0] if c.id == case_id)
    rec = {"at": "2026-01-02T10:00:00", "run": "2026-01-02-100000", "xlsx": str(path), "case": case_id, "requirement": "FR-24", "steps_hash": steps_hash(c),
           "status": status, "reason": "", "look": [], "seconds": 3, "steps": [
               {"no": s.no, "action": s.action, "expected": s.expected, "status": status, "did": "click", "saw": "seen", "reason": "",
                "shots": [f"{case_id}/step-{s.no}.png"], "files": []} for s in c.steps]}
    add_line(HISTORY, rec)
    shot = folder / "output" / "execution" / rec["run"] / case_id / "step-1.png"
    shot.parent.mkdir(parents=True)
    shot.write_bytes(b"png")
    assert write_results(path, [rec])[0] == 1
    return rec["run"]


def test_a_test_case_is_marked_executed_reviewed_and_then_ready_for_a_script(web, folder):
    [c] = web.get("/api/executions").json()["cases"]
    edit = lambda **change: web.patch(f"/api/workbook/{BOOK}/cases/{c['id']}", json=change, headers=WHO)  # noqa: E731
    assert not c["marked"] and edit(execution_review="Accepted").status_code == 422  # nothing to review yet
    assert edit(execute=True).status_code == 200 and edit(automate=True).status_code == 200
    [c] = web.get("/api/executions").json()["cases"]
    assert c["marked"] and not c["problem"] and "no execution result" in web.get("/api/scripts").json()["cases"][0]["waiting"]
    run = executed(folder, c["id"])
    d = web.get(f"/api/executions/{c['id']}").json()
    assert (d["result"], d["review"], d["in_excel"], d["outdated"], d["by_agent"]) == ("Pass", "", True, False, True)
    assert web.get(f"/api/evidence/{run}/{c['id']}/step-1.png").content == b"png"
    assert "nobody has reviewed" in web.get("/api/scripts").json()["cases"][0]["waiting"]
    assert edit(execution_review="Accepted").status_code == 200 and not web.get("/api/scripts").json()["cases"][0]["waiting"]
    assert edit(execution_result="Fail").status_code == 200 and edit(execution_result="Great").status_code == 422
    d = web.get(f"/api/executions/{c['id']}").json()
    assert (d["result"], d["review"]) == ("Fail", "Changed")
    assert "is Fail" in web.get("/api/scripts").json()["cases"][0]["waiting"]


@pytest.mark.parametrize("where", ["2026-01-02-100000/TC-FR24-01/.env", "x/TC-FR24-01/step-1.png", "2026-01-02-100000/TC-FR24-01/..%2F..%2Freport.md"])
def test_only_files_of_a_run_are_served(web, where):
    assert web.get(f"/api/evidence/{where}").status_code == 404


def test_execute_starts_the_terminal_command(web):
    command = jobs.KINDS["execute"].command({"workbook": BOOK, "cases": ["TC-FR24-01"]})
    assert command[3:6] == ["-m", "execution_agent", "run"] and command[-2:] == ["--cases", "TC-FR24-01"]
