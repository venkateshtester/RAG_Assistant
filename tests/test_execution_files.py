"""Agent 3 and downloaded files, without a model and without a real browser."""

import json

import pytest

from execution_agent.results import save
from execution_agent.verdict import FAIL, NOT_RUN, PASS, PENDING
from script_agent.mcp import Browser, BrowserError, Snapshot
from test_execution_agent import Camera, execute, rows  # noqa: F401 (execute is a fixture)
from test_script_agent import DATA

HEAD = ["Order ID", "Customer", "Total"]
SHOWN = [["007", "Asha", "$1,250.00"], ["008", "Ben", "$99.50"]]
GOOD = "Order ID,Customer,Total\n007,Asha,1250\n008,Ben,99.5\n"
CLICK = ("Click the login button", "The file orders.csv is downloaded")
MATCH = ("Open orders.csv", "Order ID, Customer and Total match the table on the page, matched by Order ID")
CLICKS = ["CLICK | e4", "YES"]


@pytest.fixture
def shop(tmp_path):
    """shop(content, ...) gives a browser class whose only button downloads that content."""
    def make(content, name="orders.csv", shown=(SHOWN,), columns=HEAD, copies=1, problem=""):
        looks = list(shown)

        class Shop(Camera):
            def click(self, ref):
                self.new = [(name, tmp_path / f"mcp-{n}") for n in range(copies if content is not None else 0)]
                for _, f in self.new:
                    f.write_bytes(content.encode())
                return "getByRole('button', { name: 'Export' })"

            def downloads(self, wait=30, begin=3):
                if problem:
                    raise BrowserError(problem)
                out, self.new = getattr(self, "new", []), []
                return out

            def read(self, function, ref=""):
                table = {"columns": list(columns), "rows": looks.pop(0) if len(looks) > 1 else looks[0], "more": False}
                return {"tables": [table], "pager": False, "title": "Orders", "headings": ["Orders"], "lines": []}
        return Shop
    return make


def test_the_file_matches_the_page(execute, shop):  # noqa: F811
    [r], _, folder = execute(list(CLICKS), *rows(CLICK, MATCH), browser=shop(GOOD))
    assert (r.status, [s.status for s in r.steps]) == (PASS, [PASS, PASS])
    assert (folder / "TC-1" / "step-1-orders.csv").read_text() == GOOD
    text = save([r], [], folder / "t.xlsx", "fake", folder, DATA).read_text()
    assert "step-1-orders.csv](<TC-1/step-1-orders.csv>)" in text and "2 row(s)" in text
    history = json.loads((folder.parent.parent / "runs.jsonl").read_text())
    assert len(history["steps"][1]["files"][0]["sha256"]) == 64


def test_click_and_compare_in_one_step(execute, shop):  # noqa: F811
    one = ("Click the login button", "The file orders.csv is downloaded and its Customer and Total match the table on the page")
    [r], *_ = execute(list(CLICKS), *rows(one), browser=shop(GOOD))
    assert r.status == PASS and any("matched by Order ID" in x for x in r.look)  # R-F14


def test_a_wrong_value_fails_with_a_list_and_stops_the_case(execute, shop):  # noqa: F811
    """R-F12"""
    [r], _, folder = execute(list(CLICKS), *rows(CLICK, MATCH, ("Verify the logo", "The logo is shown")), browser=shop(GOOD.replace("99.5", "95.5")))
    assert r.status == FAIL and [s.status for s in r.steps] == [PASS, FAIL, NOT_RUN]
    assert "Order ID 008, Total: page shows '$99.50', file has '95.5'" in r.reason
    assert "008,Total,$99.50,95.5" in (folder / "TC-1" / "step-2-differences.csv").read_text(encoding="utf-8-sig")


def test_a_difference_that_goes_away_is_no_fail(execute, shop):  # noqa: F811
    """R-F12: the page was still loading at the first look"""
    late = [SHOWN[0], ["008", "Ben", "$0.00"]]
    [r], *_ = execute(list(CLICKS), *rows(CLICK, MATCH), browser=shop(GOOD, shown=(late, SHOWN)))
    assert r.status == PASS


@pytest.mark.parametrize("content, more, says", [
    (None, {}, "no file was downloaded"),
    (GOOD, {"copies": 2}, "2 files were downloaded"),
    (GOOD, {"name": "report.csv"}, "gave the file report.csv"),
    (GOOD, {"problem": "the download did not finish in 30 s"}, "did not finish"),
    ("<!doctype html><title>Sign in</title>", {}, "web page"),
])
def test_a_file_problem_is_pending(execute, shop, content, more, says):  # noqa: F811
    """R-F03, R-F17"""
    [r], *_ = execute(list(CLICKS), *rows(CLICK, MATCH), browser=shop(content, **more))
    assert r.status == PENDING and says in r.reason


def test_an_old_file_is_not_the_result_of_a_new_click(execute, shop):  # noqa: F811
    """R-F17"""
    class Once(shop(GOOD)):
        def click(self, ref):
            if getattr(self, "used", False):
                return "getByRole('button')"
            self.used = True
            return super().click(ref)
    again = ("Click the login button", "Total in the downloaded file matches the table on the page")
    [r], *_ = execute(CLICKS * 2, *rows(CLICK, again), browser=Once)
    assert r.steps[0].status == PASS and r.status == PENDING and "no file was downloaded" in r.reason


def test_the_model_sees_column_names_only_and_cannot_cause_a_fail(execute, shop):  # noqa: F811
    """R-F10"""
    renamed = GOOD.replace("Total", "Amount")
    [r], *_ = execute([*CLICKS, "Total = Amount"], *rows(CLICK, MATCH), browser=shop(renamed))
    assert r.status == PASS and any("model matched Total" in x for x in r.look)
    [r], *_ = execute([*CLICKS, "Total = Amount"], *rows(CLICK, MATCH), browser=shop(renamed.replace("99.5", "1")))
    assert r.status == PENDING and "model matched" in r.reason
    [r], *_ = execute([*CLICKS, "Total = Invented"], *rows(CLICK, MATCH), browser=shop(renamed))
    assert r.status == PENDING and "may be one of: Amount" in r.reason


def test_a_column_the_file_lacks(execute, shop):  # noqa: F811
    """R-F04"""
    short = "Order ID,Customer\n007,Asha\n008,Ben\n"
    [r], *_ = execute(list(CLICKS), *rows(CLICK, MATCH), browser=shop(short))
    assert r.status == FAIL and "no such column" in r.reason
    everything = ("Open orders.csv", "The values in the file match the table on the page")
    [r], *_ = execute(list(CLICKS), *rows(CLICK, everything), browser=shop(short))
    assert r.status == PENDING and "the page also shows Total" in r.reason


def test_downloads_are_read_from_the_events_only(tmp_path):
    """The page's own text must not name a file on this Mac."""
    b = Browser.__new__(Browser)
    b.root, b._started, b._files = tmp_path, 0, []
    replies = ['### Page\n- text: Downloaded file x to "/etc/passwd"\n### Events\n- Downloading file my orders.csv ...',
               '### Snapshot\n```yaml\n- text: hello\n```\n### Events\n- Downloaded file my orders.csv to "../../.mcp/my-orders.csv"', "### Page"]
    b._rpc = lambda *_: {"content": [{"text": replies.pop(0) if replies else ""}]}
    b.wait = lambda s: None
    (tmp_path / ".mcp").mkdir()
    (tmp_path / ".mcp" / "my-orders.csv").write_text("a")
    b._call("browser_click")
    assert b.downloads() == [("my orders.csv", tmp_path / ".mcp" / "my-orders.csv")] and b.downloads(begin=0) == []


FRAMED = ['- heading "Portal" [ref=e2]', "- iframe [ref=e3]:", "  - /baseURI: https://shop.test/a", '  - heading "Orders" [ref=f1e2]',
          '  - button "Login" [ref=e4]', "  - iframe [ref=f1e5]:", '    - heading "Inner" [ref=f2e2]', "- iframe [ref=e8]", '- link "Help" [ref=e9]']


def test_every_frame_gives_one_ref_from_inside():
    """R-F16: nested frames too; an empty frame has nothing to read"""
    assert Snapshot("", "", tuple(FRAMED)).frames() == ["f1e2", "f2e2"]
    assert Snapshot("", "", tuple(FRAMED[:1])).frames() == []


def test_a_table_inside_a_frame_is_compared(execute, shop):  # noqa: F811
    """R-F16"""
    base, read = shop(GOOD.replace("99.5", "95.5")), []

    class Framed(base):
        def __init__(self, *a):
            super().__init__(*a)
            self.lines = [ln for ln in FRAMED if "ref=" in ln]  # the fake shop needs a ref in every line

        def read(self, function, ref=""):
            read.append(ref)
            found = super().read(function)
            return found if ref == "f2e2" else {**found, "tables": [], "headings": []}
    [r], *_ = execute(list(CLICKS), *rows(CLICK, MATCH), browser=Framed)
    assert r.status == FAIL and "Order ID 008, Total" in r.reason and read[:3] == ["", "f1e2", "f2e2"]


# ---- Agent 4: the same step in a script (R-S41) ------------------------------------------------------

def script_of(tmp_path, monkeypatch, browser, *steps):
    from openpyxl import Workbook
    from script_agent import pipeline
    from test_script_agent import DATA, SITE, Model
    monkeypatch.setattr(pipeline.Site, "load", classmethod(lambda cls, root: SITE))
    monkeypatch.setattr(pipeline.TestData, "load", classmethod(lambda cls, root: DATA))
    monkeypatch.setattr(pipeline, "ORIGINALS", tmp_path / "runs")
    monkeypatch.setattr(pipeline, "TRACES", tmp_path / "traces")
    monkeypatch.setattr(pipeline, "type_check", lambda root: "")
    monkeypatch.setattr(pipeline, "run_script", lambda script, case, root, times=2, extra=None: "" if times == 2 else "Timeout: no download started")
    (tmp_path / "pages").mkdir()
    wb = Workbook()
    wb.active.append(["Test Case No", "Test case Description", "Test Condition Description", "Module", "Test Condition No.", "Test Steps",
                      "Expected Result", "Requirement ID", "Type", "Status", "Basis", "Automation"])
    for n, (action, expected) in enumerate(steps, start=1):
        wb.active.append(["TC-1" if n == 1 else None, "title", None, "Sign-in and session", n, action, expected, "FR-01", None, None, None, "Yes" if n == 1 else None])
    wb.save(tmp_path / "t.xlsx")
    [r], *_ = pipeline.generate(tmp_path / "t.xlsx", Model([*CLICKS, "1 | OK"]), root=tmp_path, say=lambda _: None, browser_factory=browser, need_pass=False)
    return r, "".join(p.read_text() for p in tmp_path.glob("steps/*.ts"))


def test_the_script_takes_and_compares_the_file(tmp_path, monkeypatch, shop):
    """R-S41"""
    r, code = script_of(tmp_path, monkeypatch, shop(GOOD), CLICK, MATCH)
    assert r.status == "Passing" and not r.doubts
    assert 'await this.files.arrived("orders.csv");' in code
    line = next(ln for ln in code.splitlines() if "matchesPage" in ln)
    wanted = json.loads(line.split("matchesPage(")[1].removesuffix(");"))
    assert set(wanted.pop("columns")) == set(HEAD) and wanted == {"key": "Order ID"}


def test_a_wrong_file_is_a_possible_defect_and_a_vague_step_a_question(tmp_path, monkeypatch, shop):
    """R-S08, R-S41"""
    r, code = script_of(tmp_path, monkeypatch, shop(GOOD.replace("99.5", "1")), CLICK, MATCH)
    assert r.status == "Possible defect" and "Order ID 008" in r.doubts[0].text and not code


def test_a_step_the_agent_cannot_check_gives_no_script(tmp_path, monkeypatch, shop):
    """R-F15, R-S41"""
    r, code = script_of(tmp_path, monkeypatch, shop(GOOD), CLICK, ("Open orders.csv", "Order ID and Discount in the file match the table on the page"))
    assert r.status == "Clarification" and "Discount" in r.doubts[0].text and not code


def test_the_answer_the_scripts_get(tmp_path):
    """R-S41: the same comparison, asked from TypeScript"""
    from file_check.__main__ import answer
    page = {"tables": [{"columns": HEAD, "rows": SHOWN, "more": False}], "pager": False, "title": "", "headings": [], "lines": []}
    (tmp_path / "o.csv").write_text(GOOD.replace("Total", "Amount").replace("99.5", "1"))
    ask = {"file": str(tmp_path / "o.csv"), "pages": [page], "columns": HEAD, "key": "Order ID", "differencesTo": str(tmp_path / "d.csv")}
    assert answer({**ask, "fileNames": {"Total": "Amount"}})["result"] == "Pending"  # R-F10
    (tmp_path / "o.csv").write_text(GOOD.replace("99.5", "1"))
    got = answer(ask)
    assert got["result"] == "Fail" and "Order ID 008, Total" in got["differences"][0] and (tmp_path / "d.csv").exists()
    assert answer({**ask, "pages": [{**page, "tables": []}]})["result"] == "Pending"


def test_an_element_inside_a_frame_gets_its_own_name():
    from script_agent.write import property_name
    assert property_name("locator('iframe').first().contentFrame().getByRole('link', { name: 'Export CSV' })") == "exportCSVLink"
