"""The verdicts of the execution eval, without a model, a browser or the shop."""

import json
import sys
from pathlib import Path

import pytest

from execution_agent.cases import read_marked
from execution_agent.verdict import FAIL, NOT_RUN, PASS, PENDING, CaseResult, StepResult

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))
import execution_eval as ev  # noqa: E402

KEY = json.loads(ev.GOLDEN.read_text())["cases"]


@pytest.mark.parametrize("right, status, lacks, expected", [
    (["Pass"], PASS, [], "right"),
    (["Pass"], PASS, ["no action with 'x'"], "FALSE PASS"),  # it passed, but it tested something else
    (["Pass"], PENDING, [], "safe miss"),
    (["Pass"], FAIL, [], "FALSE FAIL"),
    (["Pending"], FAIL, [], "FALSE FAIL"),
    (["Fail", "Pending"], PENDING, [], "right"),
    (["Fail"], PENDING, [], "safe miss"),
    (["Fail", "Pending"], PASS, [], "FALSE PASS"),
    (["Not run"], NOT_RUN, [], "right"),
    (["Pass"], NOT_RUN, [], "not run"),
])
def test_verdicts(right, status, lacks, expected):
    assert ev.verdict(right, status, lacks)[0] == expected


def test_a_pass_with_the_wrong_test_data_is_found():
    case = {"must_do": ["{{VALID_EMAIL}}"], "must_see": ["Invalid"]}
    r = CaseResult(None, PASS, steps=[StepResult(1, "a", "e", PASS, "fill email {{UNKNOWN_EMAIL}}", 'the page shows "Invalid email"')])
    assert ev.missing(case, r) == ["no action with '{{VALID_EMAIL}}'"]


def test_the_broken_shop_swallows_only_the_named_action():
    class Shop:
        def __init__(self): self.done = []
        def inspect(self, t): return f"getByTestId('{t}')", {}
        def click(self, t): self.done.append(t)
        def fill(self, t, v): self.done.append((t, v))
    shop = type("S", (ev.Broken, Shop), {"word": "login-submit", "hits": 0})
    s = shop()
    s.fill("email", "x")
    assert s.click("login-submit-btn") == "getByTestId('login-submit-btn')" and s.done == [("email", "x")] and shop.hits == 1


def test_scores():
    def r(case, right, gave, verdict, broken=False):
        return {"case": case, "right": right, "gave": gave, "verdict": verdict, "broken": broken}
    run = [r("P", ["Pass"], PASS, "right"), r("F", ["Fail"], FAIL, "right"), r("T", ["Fail", "Pending"], PASS, "FALSE PASS"),
           r("P", ["Fail", "Pending"], PENDING, "right", True)]
    s = ev.scores([run])
    assert s["FALSE PASS"] == "1/4" and s["good cases passed"] == "1/1" and s["wrong expected results caught"] == "1/2"
    assert s["broken shop noticed"] == "1/1" and s["of the caught, a clear Fail"] == "1/2"


def test_the_key_is_complete_and_the_agent_can_read_it(tmp_path):
    marked = read_marked(ev.workbook(KEY, tmp_path / "k.xlsx"))
    assert [m.case.id for m in marked] == [c["id"] for c in KEY] and len({c["id"] for c in KEY}) == len(KEY)
    assert [m.case.id for m in marked if m.problem] == [c["id"] for c in KEY if c["right"] == ["Not run"]]
    assert all(set(c["right"]) <= {"Pass", "Fail", "Pending", "Not run"} and c["why"] for c in KEY)
