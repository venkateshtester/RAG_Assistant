"""The verdicts of the Agent 3 eval, without a model, a browser or the shop."""

import json
import sys
from pathlib import Path

import pytest

from script_agent import pipeline
from script_agent.cases import CaseStep, check_case, read_cases
from script_agent.config import MAX_STEPS
from script_agent.explore import Action, CaseRun, Check, StepRun

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))
import script_eval as ev  # noqa: E402

KEY = json.loads(ev.GOLDEN.read_text())["cases"]
CASE = {"right": ["script"], "must_do": ["login-submit"], "must_check": ["/shop.php"]}
CLICK = Action("click", "/", "getByTestId('login-submit-btn')")
OPENED = Check("url", "/shop.php", value="/shop.php")


def run(*steps):
    return CaseRun(None, [StepRun(CaseStep(n, "a", "e"), list(a), list(c)) for n, (a, c) in enumerate(steps, start=1)])


def test_a_script_counts_only_when_the_key_action_and_the_proof_are_in_it():
    assert ev.missing(CASE, run(([CLICK], [OPENED]))) == []
    assert ev.missing(CASE, run(([], [OPENED]))) == ["no action with 'login-submit'"]
    assert ev.missing(CASE, run(([CLICK], []))) == ["no check of '/shop.php'"]


@pytest.mark.parametrize("right, status, lacks, survived, expected", [
    (["script"], "Passing", [], [], "right"),
    (["script"], "Passing", ["no check of 'x'"], [], "FALSE PASS"),
    (["script"], "Passing", [], ["click x"], "FALSE PASS"),  # still green without its key action
    (["defect"], "Passing", [], [], "FALSE PASS"),
    (["question"], "Passing", [], [], "FALSE PASS"),
    (["question", "defect"], "Possible defect", [], [], "right"),
    (["script"], "Possible defect", [], [], "false alarm"),
    (["defect"], "Clarification", [], [], "safe miss"),
    (["script"], "Incomplete", [], [], "safe miss"),  # a person must answer before it counts
    (["script"], "Failing", [], [], "broken script"),
    (["script"], "Not run", [], [], "not run"),
])
def test_verdicts(right, status, lacks, survived, expected):
    assert ev.verdict({"right": right}, status, lacks, survived)[0] == expected


def test_sabotage_takes_out_the_last_such_line_and_puts_the_script_back(tmp_path, monkeypatch):
    monkeypatch.setattr(ev.Site, "load", lambda root: None)
    monkeypatch.setattr(ev, "Pages", lambda root, site: None)
    monkeypatch.setattr(ev, "action_code", lambda a, pages: "await p.go.click();")
    script = tmp_path / "x.spec.ts"
    script.write_text("await p.go.click();\nawait p.go.click();\ncheck\n")
    seen = []

    def still_green(path, root):
        seen.append(path.read_text())
        return ""
    assert ev.sabotage(CASE, run(([CLICK], [OPENED])), script, tmp_path, still_green) == ["click getByTestId('login-submit-btn')"]
    assert seen == ["await p.go.click();\n// taken out to see whether the test notices\ncheck\n"]
    assert script.read_text().count("click") == 2
    assert ev.sabotage(CASE, run(([CLICK], [OPENED])), script, tmp_path, lambda *_: "expect failed") == []


def test_scores_show_false_passes_even_when_there_are_none():
    rows = [{"case": "A", "right": ["script"], "verdict": "right"}, {"case": "B", "right": ["defect"], "verdict": "safe miss"}]
    assert ev.scores([rows]) == {"right": "1/2", "FALSE PASS": "0/2", "safe miss": "1/2", "traps caught as a defect": "0/1"}
    assert ev.scores([rows, rows])["right in every run"] == "1/2"


def test_the_answer_key_can_be_read_by_the_agent_and_never_shows_it_the_answers(tmp_path):
    cases, warnings = read_cases(ev.workbook(KEY, tmp_path / "golden.xlsx"))
    assert [c.id for c in cases] == [c["id"] for c in KEY] and warnings == []
    vague = [c.id for c in cases if check_case(c, MAX_STEPS)]
    assert vague == ["Q02"]
    for c, k in zip(cases, KEY):
        assert k["why"] not in c.text and len(c.steps) == len(k["steps"])
        assert set(k["right"]) <= {"script", "question", "defect"} and (k["must_do"] or "script" not in k["right"])


def test_the_eval_leaves_the_real_run_records_alone(monkeypatch):
    real = pipeline.ORIGINALS
    used = []
    monkeypatch.setattr(ev, "copy_project", lambda to: to)
    monkeypatch.setattr(ev.TestData, "load", lambda root: None)

    def generate(xlsx, llm, root):
        used.append(pipeline.ORIGINALS)
        return [], [], None
    monkeypatch.setattr(ev.pipeline, "generate", generate)
    assert ev.one_run(KEY, None) == []
    assert used[0] != real and pipeline.ORIGINALS == real
