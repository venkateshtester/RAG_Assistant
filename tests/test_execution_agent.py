"""Agent 3 (functional execution) without a model and without a real browser."""

import json
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from execution_agent import pipeline
from execution_agent.cases import read_marked
from execution_agent.excel import BY_AGENT, write_results
from execution_agent.execute import Executor
from execution_agent.pipeline import run_cases
from execution_agent.results import save, steps_hash
from execution_agent.setup import recipe_for, set_up
from execution_agent.verdict import FAIL, NOT_RUN, PASS, PENDING, not_set_up
from rag_assistant.llm import LLMError, RunStopped
from script_agent.learn import add_line
from script_agent.mcp import BrowserError
from testcase_agent.export import REVIEW_CHOICES
from test_script_agent import CLICK, DATA, ENTER, FILLS, SITE, FakeBrowser, Model, case

FILL_WRONG = "FILL | e2 | {{VALID_EMAIL}}\nFILL | e3 | {{WRONG_PASSWORD}}"
WRONG = ("Enter the valid email and a wrong password", "The fields hold the values")


class Camera(FakeBrowser):
    """The fake shop, which also takes screenshots."""

    broken = False

    def press(self, key): pass

    def open(self, path):
        if path == "/cart.php":
            self.path, self.lines = path, ['- heading "Cart" [ref=c1]']

    def screenshot(self, to: Path):
        if self.broken:
            raise BrowserError("no picture")
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(b"png")


def excel(path, *rows, column="Functional_Execution"):
    """rows: (case ID or None, step, expected, mark[, preconditions[, source]])"""
    wb = Workbook()
    ws = wb.active
    ws.append(["Test Case No", "Test case Description", "Test Condition Description", "Module", "Test Condition No.", "Test Steps",
               "Expected Result", "Requirement ID", "Type", "Status", "Basis", "Automation", column,
               "Prerequisite Activity/Condition For This Test", "Step source"])
    for tc, action, expected, mark, *more in rows:
        pre, source = (more + [None, None])[:2]
        ws.append([tc, "title" if tc else None, None, "Sign-in and session", 1, action, expected, "FR-01", None, None, None, None, mark, pre, source])
    wb.save(path)
    return path


@pytest.fixture
def execute(tmp_path, monkeypatch):
    """Runs cases given as Excel rows; returns (results, warnings, folder)."""
    monkeypatch.setattr(pipeline, "TRACES", tmp_path / "traces")
    monkeypatch.setattr(pipeline, "HISTORY", tmp_path / "runs.jsonl")
    monkeypatch.setattr(pipeline.Site, "load", classmethod(lambda cls, root: SITE))
    monkeypatch.setattr(pipeline.TestData, "load", classmethod(lambda cls, root: DATA))

    def go(replies, *rows, browser=Camera, only=None):
        llm = replies if hasattr(replies, "chat") else Model(replies)
        return run_cases(excel(tmp_path / "t.xlsx", *rows), llm, only, output=tmp_path / "out", say=lambda _: None, browser_factory=browser)
    return go


def rows(*steps, mark="Yes", pre=None, source=None):
    return [("TC-1" if n == 0 else None, *s, mark, pre, source) for n, s in enumerate(steps)]


# ---- which cases run -----------------------------------------------------------------------------

def test_a_case_runs_only_when_every_step_is_marked(tmp_path):
    """R-E01"""
    x = excel(tmp_path / "t.xlsx", ("TC-1", "Open", "Shown", "Yes"), (None, "Click", "Saved", "yes"),
              ("TC-2", "Open", "Shown", "Yes"), (None, "Click", "Saved", None), ("TC-3", "Open", "Shown", "No"))
    marked = read_marked(x)
    assert [(m.case.id, bool(m.problem)) for m in marked] == [("TC-1", False), ("TC-2", True)]
    assert "not Yes on step 2" in marked[1].problem


def test_a_backup_and_a_file_without_the_column_are_refused(tmp_path):
    """R-E02"""
    (tmp_path / "history").mkdir()
    with pytest.raises(ValueError, match="backup"):
        read_marked(excel(tmp_path / "history" / "t.xlsx", ("TC-1", "Open", "Shown", "Yes")))
    with pytest.raises(ValueError, match="no Functional_Execution column"):
        read_marked(excel(tmp_path / "t.xlsx", ("TC-1", "Open", "Shown", "Yes"), column="Other"))


def test_a_marked_case_without_steps_is_not_run(tmp_path):
    [m] = read_marked(excel(tmp_path / "t.xlsx", ("TC-1", None, None, "Yes")))
    assert "no steps" in m.problem


# ---- the result ------------------------------------------------------------------------------------

def test_pass_with_a_screenshot_of_every_step_and_the_excel_untouched(execute, tmp_path):
    """R-E03, R-E07, R-E09"""
    [r], warnings, folder = execute([FILLS, "YES", "CLICK | e4", "YES", "URL | /shop.php"], *rows(ENTER, CLICK))
    assert (r.status, r.reason, warnings) == (PASS, "", []) and [s.status for s in r.steps] == [PASS, PASS]
    assert (folder / "TC-1" / "step-1.png").exists() and (folder / "TC-1" / "step-2.png").exists()
    before = (tmp_path / "t.xlsx").read_bytes()
    text = save([r], [], tmp_path / "t.xlsx", "fake", folder, DATA).read_text()
    assert "[step-2](TC-1/step-2.png)" in text and "user@shop.test" not in text
    assert (tmp_path / "t.xlsx").read_bytes() == before
    [line] = [json.loads(x) for x in (tmp_path / "runs.jsonl").read_text().splitlines()]
    assert line["status"] == PASS and line["steps"][1]["shots"] == ["TC-1/step-2.png"] and "user@shop.test" not in json.dumps(line)


def test_another_page_is_a_fail_and_later_steps_are_not_run(execute):
    """R-E04, R-E08"""
    [r], _, folder = execute([FILL_WRONG, "YES", "CLICK | e4", "YES"], *rows(WRONG, CLICK, ("Verify the logo", "The logo is shown")))
    assert r.status == FAIL and "another page" in r.reason
    assert [s.status for s in r.steps] == [PASS, FAIL, NOT_RUN]
    assert (folder / "TC-1" / "step-2-end.png").exists() and not (folder / "TC-1" / "step-3.png").exists()


def test_a_missing_message_is_a_fail(execute):
    """R-E04"""
    [r], *_ = execute([FILL_WRONG, "YES", "CLICK | e4", "YES"], *rows(WRONG, ("Click the sign in button", 'The message "Account locked" is shown')))
    assert r.status == FAIL and "Account locked" in r.reason


def test_a_difference_only_the_model_sees_is_pending(execute):
    """R-E04"""
    [r], *_ = execute([FILL_WRONG, "YES", "CLICK | e4", "YES", "MISMATCH | there is no fingerprint window"],
                      *rows(WRONG, ("Click the sign in button", "A fingerprint window opens")))
    assert r.status == PENDING and r.steps[1].status == PENDING and "fingerprint" in r.reason


def test_a_page_that_arrives_late_is_not_a_fail(tmp_path):
    """R-E04: the second look"""
    class Slow(Camera):
        looks = 0
        def snapshot(self):
            self.looks += 1
            if self.looks > 3:
                self.path = "/shop.php"
            return super().snapshot()
    ex = Executor(Model([]), Slow(), SITE, DATA, lambda _: None, tmp_path)
    assert ex.lasting_difference(case(CLICK).steps[0]) == ""


def test_a_difference_after_a_missing_precondition_is_pending(execute):
    """R-E05"""
    [r], *_ = execute([FILL_WRONG, "YES", "CLICK | e4", "YES"], *rows(WRONG, CLICK, pre="1. The user is signed out\n2. A product is in the cart"))
    assert r.status == PENDING and "A product is in the cart" in r.reason


def test_which_preconditions_need_work():
    """R-E05"""
    text = "1. A user account exists with a valid email\n2. The sign-in page is available\n3. A user is logged in and has added one item to the cart\n4. A filter has been applied"
    assert not_set_up(case(CLICK, preconditions=text)) == ["A user is logged in and has added one item to the cart", "A filter has been applied"]


def test_a_step_nobody_can_confirm_is_pending(execute):
    """R-E06"""
    [r], *_ = execute([FILLS, "YES", "CLICK | e4", "YES", "UNCLEAR | what is something?"], *rows(ENTER, ("Click the sign in button", "Something happens")))
    assert r.status == PENDING and "What exactly should the page show?" in r.reason


def test_a_step_that_cannot_be_done_is_pending_with_a_picture(execute):
    """R-E06, R-E08"""
    [r], _, folder = execute(["STUCK | no such button"], *rows(("Click the fingerprint button", "It opens"), CLICK))
    assert r.status == PENDING and [s.status for s in r.steps] == [PENDING, NOT_RUN] and r.steps[0].did == "nothing"
    assert (folder / "TC-1" / "step-1-stuck.png").exists()


def test_a_broken_model_or_browser_says_nothing_about_the_application(execute):
    """R-E06"""
    class NoModel(Model):
        def chat(self, *a, **k): raise LLMError("Ollama unreachable")
    class NoSite(Camera):
        def open(self, path): raise BrowserError("net::ERR_INTERNET_DISCONNECTED")
    assert execute(NoModel([]), *rows(ENTER))[0][0].status == NOT_RUN
    assert execute([], *rows(ENTER), browser=NoSite)[0][0].status == NOT_RUN


def test_the_spending_limit_stops_the_run_and_names_what_is_left(execute):
    class Limit(Model):
        def chat(self, *a, **k): raise RunStopped("limit reached")
    results, warnings, _ = execute(Limit([]), *rows(ENTER), ("TC-2", *ENTER, "Yes"))
    assert [r.status for r in results] == [NOT_RUN] and "Not started: TC-2" in warnings[0]


def test_what_the_model_judged_or_assumed_is_pointed_out(execute):
    [r], *_ = execute([FILL_WRONG, "YES", "CLICK | e4", "YES", "TEXT | e9 | Invalid email or password!"],
                      *rows(WRONG, ("Click the sign in button", "An error is shown")))
    assert r.status == PASS and len(r.look) == 1 and "Step 2: the model judged" in r.look[0]
    [r], *_ = execute([FILL_WRONG, "YES", "CLICK | e4", "YES"], *rows(WRONG, CLICK, source="ASSUMED"))
    assert r.status == FAIL and any("not in the requirement" in x for x in r.look)


def test_a_missing_picture_is_reported_and_does_not_stop_the_test(execute):
    class NoCamera(Camera):
        broken = True
    [r], *_ = execute([FILLS, "YES", "CLICK | e4", "YES", "URL | /shop.php"], *rows(ENTER, CLICK), browser=NoCamera)
    assert r.status == PASS and "Step 1 has no screenshot" in r.look


def test_a_known_page_is_opened_without_the_model(execute, tmp_path):
    """R-E10"""
    [r], *_ = execute(["URL | /cart.php"], *rows(("Navigate to the cart page", "The cart page is displayed")))
    assert r.status == PASS and r.steps[0].did == "open  /cart.php"
    ex = Executor(Model([]), Camera(), SITE, DATA, lambda _: None, tmp_path)
    assert ex.named_page("Open the cart page with two items") == "" and ex.named_page("Open the wishlist page") == ""


def test_only_marked_cases_can_be_chosen(execute):
    results, warnings, _ = execute([], *rows(ENTER, mark=None), only={"TC-1"})
    assert results == [] and "not marked" in warnings[0]


def test_changed_steps_make_an_old_result_out_of_date():
    assert steps_hash(case(ENTER)) == steps_hash(case(ENTER, status="x")) != steps_hash(case(CLICK))


# ---- the results in the Excel -----------------------------------------------------------------------

@pytest.fixture
def book(tmp_path):
    """An Excel as Agent 2 writes it, two cases marked, and what a run would record about them."""
    from test_update import case as tc
    from testcase_agent.export import write_excel
    from testcase_agent.generate import GenerationResult
    x = tmp_path / "testcases-1.xlsx"
    write_excel(GenerationResult(test_cases=[tc("FR-01", 1, "sign in", steps=2), tc("FR-24", 1, "quantity")]), x)
    b = Book(x, tmp_path / "runs.jsonl")
    for r in (2, 3, 4):
        b.set(r, "Functional_Execution", "Yes")
    return b


class Book:
    def __init__(self, path, history):
        self.path, self.history = path, history

    def column(self, ws, name):
        return next(c.column for c in ws[1] if " ".join(str(c.value).split()).startswith(name))

    def set(self, row, name, value):
        wb = load_workbook(self.path)
        wb.worksheets[0].cell(row, self.column(wb.worksheets[0], name)).value = value
        wb.save(self.path)

    def get(self, row, name):
        ws = load_workbook(self.path).worksheets[0]
        return ws.cell(row, self.column(ws, name)).value

    def run(self, run, status, case="TC-FR01-01", reached=99, env=""):
        """One run of the agent: its history line, then the Excel."""
        c = next(m.case for m in read_marked(self.path) if m.case.id == case)
        rec = {"at": "2026-12-27T10:00:00", "run": run, "xlsx": str(self.path), "case": case, "steps_hash": steps_hash(c), "status": status,
               "steps": [{"status": status, "saw": f"saw {s.no}", "reason": ""} for s in c.steps[:reached]], "env": env}
        add_line(self.history, rec)
        return write_results(self.path, [rec], self.history)


STATUS = "Status (Pass"


def test_a_result_goes_into_its_three_columns_and_nowhere_else(book):
    """R-E09"""
    def cells():
        return {(c.row, c.column): c.value for r in load_workbook(book.path).worksheets[0].iter_rows() for c in r if c.value is not None}
    before = cells()
    assert book.run("r1", "Pass") == (1, [])
    assert str(book.get(2, "Execution Date")).startswith("2026-12-27") and book.get(2, STATUS) == "Pass"
    assert book.get(2, "Result") == "Agent run r1. Pass: saw 1" and book.get(3, "Result") == "Pass: saw 2" and book.get(3, STATUS) is None
    after = cells()
    assert {k: after[k] for k in before} == before and len(after) == len(before) + 4
    assert list((book.path.parent / "history").glob("*before-execution*"))


def test_a_result_names_its_environment_and_says_when_it_replaces_another(book):
    """R-E16"""
    assert book.run("r1", "Pass", env="sit") == (1, []) and book.get(2, "Result") == "Agent run r1 on sit. Pass: saw 1"
    book.set(2, "Execution_Review", "Accepted")
    assert book.run("r2", "Fail", env="uat") == (1, ["TC-FR01-01: uat gives Fail. It replaces the Pass from sit, which was reviewed (Accepted)"])
    assert book.run("r3", "Fail", env="uat") == (1, [])
    assert BY_AGENT.match("Agent run r3 on uat.example.com:8443. Pass: seen. Good.").groups() == ("r3", "uat.example.com:8443")
    book.set(2, "Result", "Agent run r3 on uat. Fail: but a person wrote this")
    assert book.run("r4", "Pass", env="uat")[0] == 0


def test_a_new_run_replaces_the_agents_result_and_asks_for_a_new_review(book):
    book.run("r1", "Fail")
    book.set(2, "Execution_Review", "Accepted")
    book.set(2, "Defect ID", "BUG-7")
    assert book.run("r2", "Pass") == (1, [])
    assert (book.get(2, STATUS), book.get(2, "Execution_Review"), book.get(2, "Defect ID")) == ("Pass", None, "BUG-7")


def test_a_persons_result_is_never_replaced_and_a_new_fail_is_said_aloud(book):
    """R-E11"""
    book.run("r1", PENDING)
    book.set(2, STATUS, "Pass")  # decided from the screenshots
    book.set(2, "Execution_Review", "Changed")
    written, [note] = book.run("r2", "Fail")
    assert written == 0 and book.get(2, STATUS) == "Pass" and "THE AGENT NOW SAYS FAIL" in note
    book.set(2, "Execution_Review", None)  # changed the status, forgot the review
    assert book.run("r3", PENDING)[0] == 0
    book.set(4, STATUS, "Pass")  # tested by hand, no agent run before
    assert book.run("r4", "Pass", "TC-FR24-01")[0] == 0
    for name in (STATUS, "Result", "Execution_Review"):
        book.set(2, name, None)
    assert book.run("r5", "Fail")[0] == 1


def test_a_result_whose_run_is_not_in_the_history_is_kept(book):
    """R-E11: nobody can tell any more whether a person changed it."""
    book.run("r1", "Pass")
    book.set(2, STATUS, "Fail")
    book.history.unlink()
    written, [note] = book.run("r2", "Pass")
    assert written == 0 and book.get(2, STATUS) == "Fail" and "run r1 is not in the run history" in note


@pytest.mark.parametrize("row, value", [(2, "Agent run r1. Pass: but the logo is wrong"), (3, "Fail: wrong colour")])
def test_the_result_of_one_step_changed_by_a_person_is_kept(book, row, value):
    """R-E11"""
    book.run("r1", "Pass")
    book.set(row, "Result", value)
    assert book.run("r2", "Pass")[0] == 0 and book.get(row, "Result") == value


def test_a_step_the_new_run_did_not_reach_keeps_no_older_pass(book):
    book.run("r1", "Pass")
    assert book.run("r2", "Fail", reached=1) == (1, [])
    assert book.get(2, "Result") == "Agent run r2. Fail: saw 1" and book.get(3, "Result") is None
    assert book.run("r3", "Pass") == (1, [])


def test_a_note_row_between_two_steps_moves_no_result(book):
    wb = load_workbook(book.path)
    wb.worksheets[0].insert_rows(3)
    wb.worksheets[0].cell(3, book.column(wb.worksheets[0], "Notes")).value = "a note"
    wb.save(book.path)
    for run in ("r1", "r2"):  # the second run knows the first one's results
        assert book.run(run, "Pass") == (1, [])
        assert [book.get(r, "Result") for r in (2, 3, 4, 5)] == [f"Agent run {run}. Pass: saw 1", None, "Pass: saw 2", None]


def test_a_result_of_older_steps_and_a_case_that_did_not_run_are_not_written(book):
    """R-E12, R-E06"""
    [m] = [m for m in read_marked(book.path) if m.case.id == "TC-FR24-01"]
    old = {"at": "2026-12-27T10:00:00", "run": "r1", "case": "TC-FR24-01", "steps_hash": steps_hash(m.case), "status": "Pass", "steps": []}
    book.set(4, "Test Steps", "do something else")
    assert "changed after this run" in write_results(book.path, [old], book.history)[1][0]
    assert "not run" in write_results(book.path, [{**old, "status": NOT_RUN}], book.history)[1][0] and book.get(4, STATUS) is None


def test_an_open_excel_is_refused(book):
    (book.path.parent / f"~${book.path.name}").touch()
    with pytest.raises(ValueError, match="open in Excel"):
        write_results(book.path, [], book.history)


def test_an_older_file_gets_the_review_column_beside_the_mark(book):
    """Widths, lists and the filter move with their columns."""
    wb = load_workbook(book.path)
    ws = wb.worksheets[0]
    at = book.column(ws, "Execution_Review")
    ws.delete_cols(at)
    for dv in list(ws.data_validations.dataValidation):  # as in a file written before this column
        if "Accepted,Changed" in dv.formula1:
            ws.data_validations.dataValidation.remove(dv)
    ws.data_validations.dataValidation = [dv for dv in ws.data_validations.dataValidation if "Edited" not in dv.formula1]
    review = DataValidation(type="list", formula1=REVIEW_CHOICES)
    review.add(ws.cell(2, book.column(ws, "Review")))
    ws.add_data_validation(review)
    ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}4"
    ws.column_dimensions[get_column_letter(book.column(ws, "Notes"))].width = 77
    wb.save(book.path)
    book.run("r1", "Pass")
    ws = load_workbook(book.path).worksheets[0]
    assert book.column(ws, "Execution_Review") == book.column(ws, "Functional_Execution") + 1 == at
    assert ws.column_dimensions[get_column_letter(book.column(ws, "Notes"))].width == 77
    lists = {dv.formula1: dv for dv in ws.data_validations.dataValidation}
    assert ws.cell(2, book.column(ws, "Review")).coordinate in lists[REVIEW_CHOICES]
    assert ws.cell(2, at).coordinate in lists['"Accepted,Changed"']
    assert ws.auto_filter.ref.endswith(f"{get_column_letter(ws.max_column)}4")


def test_an_update_keeps_the_result_only_while_the_steps_are_the_same(book):
    from test_update import case as tc
    from testcase_agent.export import update_excel
    from testcase_agent.generate import GenerationResult
    book.run("r1", "Pass")
    book.set(2, "Execution_Review", "Accepted")
    update_excel(GenerationResult(test_cases=[tc("FR-01", 1, "sign in", steps=2, version=2)]), book.path, {"FR-01"})
    assert (book.get(2, STATUS), book.get(2, "Execution_Review"), book.get(3, "Result")) == ("Pass", "Accepted", "Pass: saw 2")
    update_excel(GenerationResult(test_cases=[tc("FR-01", 1, "sign in", steps=3, version=3)]), book.path, {"FR-01"})
    assert (book.get(2, STATUS), book.get(2, "Execution_Review"), book.get(3, "Result"), book.get(2, "Execution Date")) == (None,) * 4


# ---- preconditions that the agent sets up (R-E13, R-E14) ---------------------------------------------------------------

SETUPS = json.loads(Path("automation/conventions.json").read_text())["setups"]


class Shop:
    """Just enough of a shop to put a product into the cart."""

    def __init__(self, works=True):
        self.works, self.path, self.cart = works, "/shop.php", 0

    def open(self, path): self.path = path
    def snapshot(self): return self
    def wait(self, seconds): pass
    def press(self, key): pass
    def fill(self, target, text): pass

    def click(self, target):
        if "proceed-to-checkout" in target:
            self.path = "/checkout.php"
        elif self.works:
            self.cart += 1

    def inspect(self, target):
        if "cart-item-name" in target and not self.cart:
            raise BrowserError("no such element")
        text = {"count": str(self.cart), "name": "Shirt", "table": "" if self.cart else "Your Cart is Empty", "total": "$150"}
        return "x", {"text": next((v for k, v in text.items() if k in target), ""), "value": "1" if "qty" in target else "", "visible": True}


def with_pre(text):
    return case(("Open", "Shown"), area="Cart", preconditions=text)


def test_a_product_is_put_into_the_cart_and_only_the_page_proves_it(monkeypatch):
    """R-E13, R-E14"""
    monkeypatch.setattr("execution_agent.setup.PROOF_SECONDS", 0)
    c = with_pre("1. The user is signed in\n2. A product is in the cart")
    held, failed = set_up(Shop(), c, SETUPS)
    assert held == ["A product is in the cart"] and not failed and not_set_up(c, held) == []
    held, failed = set_up(Shop(works=False), c, SETUPS)
    assert not held and "header-cart-count" in failed["A product is in the cart"] and not_set_up(c, held)


def test_a_recipe_must_fit_the_whole_precondition():
    """R-E13"""
    assert recipe_for("A product is in the cart.", SETUPS) and recipe_for("The user is on the shopping cart page", SETUPS)
    for other in ("A product over $500 is in the cart", "Three products are in the cart", "A product is in the cart and a coupon is applied",
                  "A search or filter has been applied", "A product is not in the cart"):
        assert recipe_for(other, SETUPS) is None, other


def test_two_setups_that_undo_each_other_do_not_both_count(monkeypatch):
    monkeypatch.setattr("execution_agent.setup.PROOF_SECONDS", 0)
    held, failed = set_up(Shop(), with_pre("The shop page is loaded\nA product is in the cart"), SETUPS)
    assert held == ["A product is in the cart"] and "set up after it" in failed["The shop page is loaded"]


def test_every_recipe_is_complete():
    for s in SETUPS:
        assert s["when"] and s["proof"]["path"].startswith("/") and all(step[0] in ("open", "click", "fill", "press") for step in s["do"])


def test_a_difference_is_a_fail_once_the_precondition_is_set_up_and_pending_when_it_is_not(execute, monkeypatch):
    """R-E05, R-E13, R-E14"""
    steps = rows(WRONG, CLICK, pre="A product is in the cart")
    replies = [FILL_WRONG, "YES", "CLICK | e4", "YES"]
    monkeypatch.setattr("script_agent.cases.AutoCase.needs_sign_in", lambda self, areas: True)
    monkeypatch.setattr("script_agent.explore.Explorer.sign_in", lambda self: self.browser.snapshot())
    monkeypatch.setattr("execution_agent.execute.set_up", lambda *_: (["A product is in the cart"], {}))
    [r], *_ = execute(list(replies), *steps)
    assert (r.status, r.prepared) == (FAIL, ["A product is in the cart"])
    monkeypatch.setattr("execution_agent.execute.set_up", lambda *_: ([], {"A product is in the cart": "the count is 0"}))
    [r], *_ = execute(list(replies), *steps)
    assert r.status == PENDING and "tried: the count is 0" in r.reason and any("Could not be set up" in x for x in r.look)


def test_the_field_is_left_after_typing_and_only_then(execute):
    """R-E15"""
    keys = []

    class Keys(Camera):
        def press(self, key): keys.append(key)
    execute([FILLS, "YES", "CLICK | e4", "YES", "URL | /shop.php"], *rows(ENTER, CLICK), browser=Keys)
    assert keys == ["Tab"]


# ---- the stop in the script agent (R-S40) ---------------------------------------------------------------------------------

def test_only_a_reviewed_pass_of_the_same_steps_may_be_automated(tmp_path):
    from script_agent.passed import not_passed
    x = excel(tmp_path / "t.xlsx", *((f"TC-{n}", "Open", "Shown", "Yes") for n in range(1, 9)))
    now = steps_hash(read_marked(x)[0].case)
    history = tmp_path / "runs.jsonl"
    for n in range(1, 9):
        add_line(history, {"run": "r1", "case": f"TC-{n}", "steps_hash": "older" if n == 4 else now, "status": PASS})
    wb = load_workbook(x)
    ws = wb.active
    for c, name in enumerate(("Result", "Status (Pass/Fail/Pending Result Verification)", "Execution_Review"), start=ws.max_column + 1):
        ws.cell(1, c, name)
    agent = "Agent run r1. Pass: seen"
    given = [(agent, PASS, "Accepted"), (agent, PASS, None), (agent, "Fail", "Accepted"), (agent, PASS, "Accepted"),
             ("Tested by hand", PASS, None), (None, None, None), (agent, PASS, "Changed"), ("Agent run r9. Pass: seen", PASS, "Accepted")]
    for r, values in enumerate(given, start=2):
        for c, v in enumerate(values, start=ws.max_column - 2):
            ws.cell(r, c, v)
    wb.save(x)
    why = not_passed(x, history)
    assert set(why) == {"TC-2", "TC-3", "TC-4", "TC-6", "TC-8"}
    for case_id, words in (("TC-2", "nobody has reviewed"), ("TC-3", "is Fail"), ("TC-4", "changed after"), ("TC-6", "no execution result"), ("TC-8", "is not in")):
        assert words in why[case_id]
    assert set(not_passed(excel(tmp_path / "old.xlsx", ("TC-1", "Open", "Shown", "Yes")), history)) == {"TC-1"}  # no such columns
