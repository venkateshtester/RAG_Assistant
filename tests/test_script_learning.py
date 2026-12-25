"""Agent 3 after the script: pull request, reviews, example library, weekly report. No GitHub, no model."""

from datetime import datetime
from types import SimpleNamespace

import pytest

from rag_assistant.llm import FakeLLMClient
from script_agent import learn, pr
from script_agent.config import HASH, digest
from script_agent.explore import Explorer
from script_agent.learn import Library, as_line, compare, prompt_text, read_lines, refresh, tag
from script_agent.pr import blob_sha, make_plan, open_pr
from script_agent.weekly import weekly
from test_script_agent import CLICK, DATA, ENTER, FILLS, SITE, FakeBrowser, case, excel

SCRIPT = '''test("TC-1 Sign in", async ({ signInPage, page }) => {
    await test.step("1. Enter the valid email and password", async () => {
      await signInPage.emailInput.fill(testData.VALID_EMAIL);
      await expect(signInPage.emailInput).toHaveValue(testData.VALID_EMAIL);
    });
    await test.step("2. Click the sign in button", async () => {
      await signInPage.loginButton.click();
      await expect(signInPage.logo).toBeVisible();
    });
});
'''
WEAK, STRONG = "await expect(signInPage.logo).toBeVisible();", 'await expect(page).toHaveURL((url) => url.pathname + url.search === "/shop.php");'


@pytest.fixture
def shop(tmp_path):
    """One marked case with a passing script on record, one case that is not marked, one without steps."""
    root, runs = tmp_path / "automation", tmp_path / "runs" / "runs.jsonl"
    path = root / "tests" / "sign-in" / "tc-1.spec.ts"
    path.parent.mkdir(parents=True)
    path.write_text(f"{HASH}{digest(SCRIPT)}\n{SCRIPT}")
    (root / "pages").mkdir()
    (root / "pages" / "SignInPage.ts").write_text("export class SignInPage {}\n")
    x = excel(tmp_path / "t.xlsx", [("TC-1", 1, *ENTER, "Yes"), (None, 2, *CLICK, None), ("TC-2", 1, *CLICK, None),
                                    ("TC-3", 1, None, None, None)])
    record = {"at": "2026-12-25T10:00:00", "run": "r1", "xlsx": str(x), "case": "TC-1", "type": "positive", "status": "Passing",
              "confidence": 80, "script": "tests/sign-in/tc-1.spec.ts", "script_hash": digest(SCRIPT), "reasons": ["step 2: a | b"],
              "doubts": [], "steps": [{"no": 1, "action": ENTER[0], "expected": ENTER[1]}, {"no": 2, "action": CLICK[0], "expected": CLICK[1]}]}
    learn.add_line(runs, record)
    (runs.parent / "tc-1.spec-1.ts").write_text(SCRIPT)
    return SimpleNamespace(root=root, runs=runs, path=path, xlsx=x, record=record, feedback=tmp_path / "f.jsonl", library=tmp_path / "e.json")


def plan(s, on_github=None):
    return make_plan(s.xlsx, on_github or {}, DATA, s.root, s.runs)


def review(s, value, reason="", error=""):
    return tag("TC-1", value, reason, DATA, lambda _: error, s.root, s.runs, s.feedback)


def correct(s, old=WEAK, new=STRONG):
    s.path.write_text(s.path.read_text().replace(old, new))


# ---- the pull request --------------------------------------------------------------------------------

def test_the_pull_request_says_what_is_covered_and_what_is_not(shop):
    p = plan(shop)
    assert [m.split(":")[0] for m, _ in p.commits] == ["Update page objects and fixtures for new scripts", "Add script TC-1"]
    assert list(p.commits[1][1]) == ["automation/tests/sign-in/tc-1.spec.ts"]
    assert "| 80 | step 2: a \\| b |" in p.body
    assert "2 of 3 test cases have no script: 1 not marked for automation, 1 no steps yet." in p.body


def test_open_questions_and_failures_are_listed_but_not_included(shop):
    """R-S23"""
    learn.add_line(shop.runs, {**shop.record, "case": "TC-2", "status": "Clarification", "script": "", "script_hash": "", "doubts": ["Which button?"]})
    learn.add_line(shop.runs, {**shop.record, "case": "TC-3", "status": "Failing"})
    p = plan(shop)
    assert "- **TC-2**: Which button?" in p.body and "- **TC-3**: Failing" in p.body
    assert len(p.commits) == 2


def test_only_new_or_changed_scripts_that_still_match_the_tested_one_are_sent(shop):
    """R-S23"""
    with pytest.raises(ValueError, match="nothing to open"):
        plan(shop, {"automation/tests/sign-in/tc-1.spec.ts": blob_sha(shop.path.read_text())})
    correct(shop)
    with pytest.raises(ValueError, match="Changed since the agent tested it"):
        plan(shop)


def test_blob_sha_is_the_one_git_uses():
    assert blob_sha("hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"


def test_a_login_detail_stops_the_pull_request(shop):
    """R-S25"""
    (shop.root / "pages" / "SignInPage.ts").write_text("const p = `demo`;")
    with pytest.raises(ValueError, match="login detail"):
        plan(shop)


class FakeRepo:
    default_branch = "main"

    def __init__(self, open_branches=()):
        self.calls, self.pulls = [], [SimpleNamespace(head=SimpleNamespace(ref=b), html_url="url") for b in open_branches]

    def get_pulls(self, state): return self.pulls
    def get_branch(self, name): return SimpleNamespace(commit=SimpleNamespace(sha="base"))
    def get_git_commit(self, sha): return SimpleNamespace(sha=sha, tree="tree0")
    def create_git_tree(self, elements, base): self.calls.append("tree"); return f"tree{len(self.calls)}"

    def create_git_commit(self, message, tree, parents):
        self.calls.append(("commit", parents[0].sha))
        return SimpleNamespace(sha=f"c{len(self.calls)}", tree=tree)

    def create_git_ref(self, ref, sha): self.calls.append(("ref", ref, sha))

    def create_pull(self, base, head, **kw):
        self.calls.append(("pull", base, head, kw["draft"]))
        return SimpleNamespace(html_url="https://github.test/pull/1")


def test_the_pull_request_is_a_draft_on_its_own_branch(shop):
    """R-S24"""
    repo = FakeRepo()
    url, branch = open_pr(repo, plan(shop))
    assert url.endswith("/pull/1") and branch.startswith("agent3/scripts-")
    assert repo.calls == ["tree", ("commit", "base"), "tree", ("commit", "c2"), ("ref", f"refs/heads/{branch}", "c4"), ("pull", "main", branch, True)]


def test_one_open_pull_request_at_a_time(shop):
    """R-S24"""
    repo = FakeRepo(["agent3/scripts-old"])
    with pytest.raises(ValueError, match="still open"):
        open_pr(repo, plan(shop))
    assert repo.calls == []


def test_opening_needs_a_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(ValueError, match="GITHUB_TOKEN"):
        pr.connect(write=True)


# ---- the tag and what is learned from it ----------------------------------------------------------------

def test_a_correction_becomes_an_example_in_the_models_own_words(shop):
    correct(shop)
    e = review(shop, "minor-edit", "the logo is on every page")
    assert e["examples"] == [{"step": 2, "kind": "check", "not": ["VISIBLE | <ref of logo>"], "better": ["URL | /shop.php"],
                              "action": CLICK[0], "expected": CLICK[1]}]
    assert e["original"] == SCRIPT and STRONG in e["corrected"]


def test_the_tag_must_match_the_file(shop):
    """R-S26"""
    with pytest.raises(ValueError, match="unchanged"):
        review(shop, "minor-edit")
    with pytest.raises(ValueError, match="needs --reason"):
        review(shop, "rewrite")
    assert review(shop, "accepted")["examples"] == []
    with pytest.raises(ValueError, match="already stored"):
        review(shop, "accepted")
    correct(shop)
    with pytest.raises(ValueError, match="was edited"):
        review(shop, "accepted")
    with pytest.raises(ValueError, match="does not pass"):
        review(shop, "minor-edit", error="expect failed")
    correct(shop, STRONG, 'await expect(signInPage.name).toHaveText("user@shop.test");')
    with pytest.raises(ValueError, match="login detail"):  # R-S25
        review(shop, "minor-edit")
    assert len(read_lines(shop.feedback)) == 1


def test_a_change_the_agent_has_no_line_for_is_reported_not_learned():
    found, untaught = compare(SCRIPT, SCRIPT.replace(WEAK, "await expect(signInPage.items).toHaveCount(3);"))
    assert found == [] and untaught == ["step 2: await expect(signInPage.items).toHaveCount(3)"]


@pytest.mark.parametrize("code, line", [
    ('await expect(page).toHaveURL("/cart.php")', "URL | /cart.php"),
    ("await expect(page.getByTestId('total')).toHaveText('$0')", "TEXT | <ref of getByTestId('total')> | $0"),
    ("await shopPage.sizeSelect.selectOption(\"M\")", "SELECT | <ref of sizeSelect> | M"),
    ("await expect(shopPage.logo).not.toBeVisible()", ""),
    ("await signInPage.open()", "")])
def test_code_is_translated_back_or_refused(code, line):
    assert as_line(code) == line


def test_the_library_is_rebuilt_every_50_tags(shop):
    """R-S27"""
    correct(shop)
    e = review(shop, "minor-edit")
    for n in range(48):
        learn.add_line(shop.feedback, {**e, "case": f"X-{n}", "examples": []})
    assert refresh(feedback=shop.feedback, library=shop.library) == (Library(), False)
    learn.add_line(shop.feedback, {**e, "examples": [{**e["examples"][0], "better": ["URL | /new.php"]}]})
    library, rebuilt = refresh(feedback=shop.feedback, library=shop.library)
    assert rebuilt and library.events == 50 and [x["better"] for x in library.examples] == [["URL | /new.php"]]
    assert refresh(feedback=shop.feedback, library=shop.library)[1] is False


def example(n, action, expected, kind="check"):
    return {"case": f"TC-{n}", "type": "positive", "reason": "", "step": 1, "kind": kind, "not": ["a"], "better": [f"b{n}"],
            "action": action, "expected": expected}


def test_only_a_few_similar_examples_reach_the_model():
    """R-S27"""
    library = Library([example(n, *CLICK) for n in range(5)] + [example(9, "Sort by price", "Cheapest first")])
    assert len(library.pick("check", *CLICK, "positive")) == 3 and library.pick("act", *CLICK, "positive") == []
    assert prompt_text([]) == ""
    llm = FakeLLMClient([FILLS, "YES", "CLICK | e4", "YES", "URL | /shop.php", "1 | OK"])
    Explorer(llm, FakeBrowser(), SITE, DATA, library=library).run(case(ENTER, CLICK))
    taught = ["CORRECTIONS" in c["user"] for c in llm.calls]
    assert taught == [False, False, False, False, True, False]  # only the check of the similar step
    assert not any("CORRECTIONS" in c["system"] for c in llm.calls)  # the fixed part stays fixed, or it is not cached


# ---- the weekly report --------------------------------------------------------------------------------

NOW = datetime(2026, 12, 26)


def tagged(case_id, type_, value, at="2026-12-25T10:00:00", **kw):
    return {"at": at, "case": case_id, "type": type_, "tag": value, "reason": "", "examples": [], "untaught": [], **kw}


def test_the_report_counts_first_reviews_and_drops_invented_suggestions(shop):
    """R-S28"""
    for e in (tagged("TC-1", "negative", "minor-edit"), tagged("TC-1", "negative", "accepted", at="2026-12-25T11:00:00"),
              tagged("TC-2", "positive", "accepted"), tagged("TC-0", "positive", "rewrite", at="2026-12-01T10:00:00")):
        learn.add_line(shop.feedback, e)
    llm = FakeLLMClient(["ADD | negative | TC-1 | an error message step\nADD | boundary | TC-1 | no\nCAUSE | negative | TC-99 | no"])
    text = weekly(llm, runs=shop.runs, feedback=shop.feedback, library=Library(), now=NOW)
    assert "Accepted at first review: 1 of 2 (50%)" in text and "Test cases with a script: 1" in text
    assert "| negative | 1 | 0 | 1 | 0 | 100% (too few to judge) |" in text
    assert "**Example to add** (negative, TC-1): an error message step" in text
    assert "boundary" not in text and "TC-99" not in text and "after 46 more tag(s)" in text


def test_the_report_works_without_reviews_and_without_a_model(shop):
    llm = FakeLLMClient([])
    assert "nothing to suggest" in weekly(llm, runs=shop.runs, feedback=shop.feedback, library=Library(), now=NOW)
    assert llm.calls == []
    learn.add_line(shop.feedback, tagged("TC-1", "negative", "rewrite"))
    assert "The model did not answer" in weekly(llm, runs=shop.runs, feedback=shop.feedback, library=Library(), now=NOW)
