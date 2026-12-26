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
