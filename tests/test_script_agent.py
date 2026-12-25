"""Agent 3 without a model and without a browser: FakeLLMClient plus a scripted FakeBrowser."""

import json
from types import SimpleNamespace

import pytest
from openpyxl import Workbook, load_workbook

from rag_assistant.llm import FakeLLMClient, LLMError
from script_agent import pipeline
from script_agent.cases import AutoCase, CaseStep, Doubt, check_case, read_cases, write_doubts
from script_agent.config import Site, TestData
from script_agent.explore import Explorer, parse_lines, same_words
from script_agent.mcp import BrowserError, Snapshot, locator_in
from script_agent.providers import ClaudeClient, OpenAIClient, make_client
from script_agent.write import Pages, code_review, edited_by_person, property_name, spec, write_spec

SITE = Site("https://shop.test", {
    "bot_check_title": "Checking your browser", "page_names": {"/": "SignInPage"},
    "site_map": {"/": "sign-in page", "/cart.php": "cart page"},
    "signed_out_areas": ["Sign-in and session"],
    "sign_in": {"path": "/", "email": "e", "password": "p", "submit": "s", "lands_on": "/shop.php"}})
DATA = TestData({"VALID_EMAIL": "user@shop.test", "VALID_PASSWORD": "demo", "WRONG_PASSWORD": "nope-123"},
                {"VALID_EMAIL": "", "VALID_PASSWORD": "", "WRONG_PASSWORD": "a wrong password"},
                {"VALID_EMAIL", "VALID_PASSWORD"}, {"WRONG_PASSWORD": "incorrect|wrong|invalid"})


def page(path: str, *lines: str) -> str:
    body = "\n".join(lines)
    return f"### Page\n- Page URL: https://shop.test{path}\n- Page Title: T{path}\n### Snapshot\n```yaml\n{body}\n```"


LOGIN = ('- heading "Sign in" [ref=e1]', '- textbox "Email" [ref=e2]', '- textbox "Password" [ref=e3]', '- button "Login" [ref=e4]')


class FakeBrowser:
    """A two-page shop: a right password opens /shop.php, a wrong one shows an alert."""

    def __init__(self, *_):
        self.path, self.lines, self.fields, self.clicks = "/", list(LOGIN), {}, []

    def __enter__(self): return self
    def __exit__(self, *_): pass
    def open(self, path): pass
    def wait(self, seconds): pass

    def snapshot(self):
        shown = [ln + (f": {self.fields[r]}" if (r := ln.split("ref=")[1][:-1]) in self.fields else "") for ln in self.lines]
        return Snapshot.parse(page(self.path, *shown))

    def fill(self, ref, text):
        self.fields[ref] = text
        return f"getByTestId('{ref}-input')"

    def click(self, ref):
        self.clicks.append(ref)
        if self.fields.get("e3") == "demo":
            self.path, self.lines, self.fields = "/shop.php", ['- heading "Shop" [ref=f1]', '- button "Logout" [ref=f2]'], {}
        else:
            self.lines.append('- alert "Invalid email or password!" [ref=e9]')
        return f"getByTestId('{ref}-btn')"

    def inspect(self, ref):
        line = next(ln for ln in self.lines if f"[ref={ref}]" in ln)
        return f"getByTestId('{ref}')", {"text": line.split('"')[1], "value": self.fields.get(ref, ""), "visible": True}


def case(*steps, title="Sign in", **extra) -> AutoCase:
    base = dict(id="TC-FR01-01", title=title, requirement_id="FR-01", area="Sign-in and session", type="positive",
                condition="", status="Draft", basis="Observed", preconditions="", test_data="")
    return AutoCase(**{**base, **extra}, steps=[CaseStep(n, *s) for n, s in enumerate(steps, 1)])


ENTER = ("Enter the valid email and password", "The fields hold the values")
CLICK = ("Click the sign in button", "The shop home page is opened")
FILLS = "FILL | e2 | {{VALID_EMAIL}}\nFILL | e3 | {{VALID_PASSWORD}}"


def explore(c, replies):
    browser, llm = FakeBrowser(), FakeLLMClient(replies)
    return Explorer(llm, browser, SITE, DATA).run(c), browser, llm


# ---- the Excel --------------------------------------------------------------------------------

def excel(path, rows, items=()):
    wb = Workbook()
    ws = wb.active
    ws.append(["Test Case No", "Test case Description", "Test Condition Description", "Module", "Test Condition No.",
               "Test Steps", "Expected Result", "Requirement ID", "Type", "Status", "Basis", "Automation"])
    for tc, no, action, expected, mark in rows:
        ws.append([tc, "title" if tc else None, None, "Cart", no, action, expected, "FR-01", None, None, None, mark])
    oi = wb.create_sheet("Open items")
    oi.append(["Item ID", "Requirement ID", "Test case ID", "Type", "Question / gap", "Raised for", "Status", "Answer", "First seen"])
    for i in items:
        oi.append(i)
    wb.save(path)
    return path


def test_yes_on_the_first_row_marks_every_step_and_only_there(tmp_path):
    """R-S01"""
    x = excel(tmp_path / "t.xlsx", [("TC-1", 1, "Open", "Shown", "Yes"), (None, 2, "Click", "Saved", None),
                                    ("TC-2", 1, "Open", "Shown", None), (None, 2, "Click", "Saved", "Yes"),
                                    ("TC-3", 1, "Open", "Shown", "No")])
    cases, warnings = read_cases(x)
    assert [(c.id, len(c.steps)) for c in cases] == [("TC-1", 2)]
    assert warnings == ["TC-2: Yes is on step 2, not on the first row; not automated"]


def test_a_file_without_the_column_says_what_to_do(tmp_path):
    wb = Workbook()
    wb.active.append(["Test Case No"])
    wb.active.append(["TC-1"])
    wb.save(tmp_path / "old.xlsx")
    with pytest.raises(ValueError, match="no Automation column"):
        read_cases(tmp_path / "old.xlsx")


def test_vague_and_incomplete_steps_are_asked_first_and_an_answer_releases_vague_ones():
    """R-S02"""
    vague = case(("Open the menu", "The menu works as expected"))
    assert "What exactly" in check_case(vague, 15)[0].text
    vague.answers = ["... ANSWER: the menu shows five links"]
    assert check_case(vague, 15) == []
    assert "no expected result" in check_case(case(("Open the menu", "")), 15)[0].text
    assert check_case(case(("Add it", "The item is successfully added to the cart")), 15) == []
    assert check_case(case(), 15) and check_case(case(*[("a", "b shown")] * 16), 15)


def test_open_items_keep_answers_and_drop_settled_ones(tmp_path):
    old = Doubt("TC-1", "FR-01", "step 1 check", "old wording")
    x = excel(tmp_path / "t.xlsx", [("TC-1", 1, "Open", "Shown", "Yes")], [
        (old.id, "FR-01", "TC-1", "automation", "old wording", "Tester", "Open", None, "2026-12-01"),
        ("gone", "FR-01", "TC-1", "automation", "no longer raised", "Tester", "Open", None, None),
        ("answered", "FR-01", "TC-1", "automation", "q", "Tester", "Resolved", "the header", None),
        ("other", "FR-01", "TC-1", "clarification", "agent 2 item", "PO", "Open", None, None)])
    backup = write_doubts(x, {"TC-1"}, [Doubt("TC-1", "FR-01", "step 1 check", "new wording"),
                                        Doubt("TC-1", "FR-01", "proof", "added")], today="2026-12-25")
    rows = {r[0]: r for r in load_workbook(x)["Open items"].iter_rows(min_row=2, values_only=True)}
    assert backup.exists() and "gone" not in rows and {"answered", "other"} <= set(rows)
    assert rows[old.id][4] == "new wording" and rows[old.id][8] == "2026-12-01"  # same ID, first seen kept
    assert len(rows) == 4
    assert read_cases(x)[0][0].answers == ["q ANSWER: the header"]


# ---- secrets ------------------------------------------------------------------------------------

def test_login_details_are_masked_but_ordinary_words_stay():
    """R-S04"""
    text = '- text: user@shop.test\n- textbox "Password" [ref=e3]: demo\n- text: the demo shop\nfill(\'demo\')'
    assert DATA.mask(text) == ('- text: {{VALID_EMAIL}}\n- textbox "Password" [ref=e3]: {{VALID_PASSWORD}}\n'
                               "- text: the demo shop\nfill('{{VALID_PASSWORD}}')")


def test_no_prompt_ever_holds_a_login_detail():
    """R-S04"""
    _, browser, llm = explore(case(ENTER, CLICK), [FILLS, "YES", "VALUE | e2 | {{VALID_EMAIL}}", "CLICK | e4", "YES",
                                                   "URL | /shop.php", "1 | OK"])
    assert browser.clicks == ["e4"]
    sent = json.dumps(llm.calls)
    assert "user@shop.test" not in sent and ": demo" not in sent


# ---- the explorer ---------------------------------------------------------------------------------

def test_a_good_run_is_ready_and_adds_the_address_check():
    """R-S17"""
    run, *_ = explore(case(ENTER, CLICK), [FILLS, "YES", "VALUE | e2 | {{VALID_EMAIL}}\nVALUE | e3 | {{VALID_PASSWORD}}",
                                           "CLICK | e4", "YES", "VISIBLE | f1", "1 | OK\n2 | WEAK | only a headline"])
    assert run.outcome == "ready" and not run.doubts
    assert [c.kind for c in run.steps[0].checks] == ["value", "value"]
    assert [c.kind for c in run.steps[1].checks] == ["url", "visible"]
    assert run.steps[1].weak == "only a headline"


def test_a_check_that_was_already_true_is_rejected():
    """R-S05, R-S06, R-S07: the failed sign-in must not pass on 'Sign in is visible'."""
    wrong = case(("Enter the valid email and a wrong password", "Fields hold the values"), ("Click the sign in button", "An error is shown"))
    run, *_ = explore(wrong, ["FILL | e2 | {{VALID_EMAIL}}\nFILL | e3 | {{WRONG_PASSWORD}}", "YES", "VALUE | e2 | {{VALID_EMAIL}}",
                              "CLICK | e4", "YES", "VISIBLE | e1", "URL | /", "TEXT | e9 | Welcome"])
    assert run.outcome == "doubt" and run.steps[1].checks == [] and run.steps[1].retries == 3
    assert "What exactly should the page show?" in run.doubts[0].text


def test_a_last_step_that_only_looks_does_not_replace_the_missing_proof():
    """R-S07"""
    run, *_ = explore(case(("Click the sign in button", "Something happens"), ("Verify the page", "The sign-in page is shown")),
                      ["CLICK | e4", "YES", "UNCLEAR | what?", "VISIBLE | e1"])
    assert run.outcome == "doubt" and "would pass even" in run.doubts[-1].text


def test_a_different_result_is_a_possible_defect_not_a_script():
    """R-S08"""
    run, *_ = explore(case(("Enter the valid email and a wrong password", "Fields hold the values"), CLICK),
                      ["FILL | e3 | {{WRONG_PASSWORD}}", "YES", "VALUE | e3 | {{WRONG_PASSWORD}}", "CLICK | e4", "YES",
                       "MISMATCH | an error is shown"])
    assert run.outcome == "mismatch" and "Is this a defect" in run.doubts[0].text


def test_not_navigating_is_retried_and_never_called_a_defect():
    run, *_ = explore(case(("Navigate to the cart page", "The cart is displayed")),
                      ["NONE", "MISMATCH | this is the sign-in page", "NONE", "MISMATCH | still the sign-in page"])
    assert run.outcome == "doubt" and "defect" not in run.doubts[0].text


def test_nothing_is_clicked_when_the_second_question_says_no():
    """R-S16"""
    run, browser, _ = explore(case(CLICK), ["CLICK | e4", "NO | Logout is the opposite"] * 3)
    assert browser.clicks == [] and run.outcome == "doubt" and run.steps[0].actions == []


def test_a_wrong_value_needs_a_step_that_asks_for_it():
    """R-S18"""
    run, browser, _ = explore(case(ENTER), ["FILL | e3 | {{WRONG_PASSWORD}}", "YES"] * 3)
    assert browser.fields == {} and run.outcome == "doubt"


def test_a_quoted_name_must_match_the_element():
    """R-S19"""
    same_words("Select the \"One-click autofill\" option", '- button "Autofill demo credentials"')
    same_words("Click the category's link", '- link "x"')  # an apostrophe is not a quote
    with pytest.raises(BrowserError):
        same_words("Select the 'Footwear' filter", '- generic: products across 4 categories')


def test_an_invented_value_is_reported():
    """R-S12"""
    run, *_ = explore(case(("Enter an email", "Shown")), ["FILL | e2 | bob@x.y", "YES", "VALUE | e2 | bob@x.y", "1 | OK"])
    assert "chosen by the agent" in run.notes[0]


def test_pages_are_opened_from_the_site_map_and_only_when_the_step_says_so():
    """R-S21"""
    run, *_ = explore(case(("Navigate to the cart page", "The cart is shown")),
                      ["OPEN | /admin.php", "OPEN | /cart.php", "YES", "UNCLEAR | x"])
    assert [a.kind for a in run.steps[0].actions] == ["open"] and run.steps[0].retries == 1
    run, *_ = explore(case(("Select a quantity of 1", "1 is shown")), ["OPEN | /cart.php"] * 3)
    assert run.steps[0].actions == [] and run.outcome == "doubt"


def test_opening_a_page_again_makes_its_content_checkable():
    run, *_ = explore(case(("Verify the heading", "Shown"), ("Navigate to the sign-in page", "Shown"), ("Verify the button", "Shown")),
                      ["VISIBLE | e1", "OPEN | /", "YES", "VISIBLE | e1", "VISIBLE | e4", "1 | OK"])
    assert run.outcome == "ready" and not run.doubts


def test_a_case_that_only_looks_needs_no_action():
    run, *_ = explore(case(("Verify the heading", "The heading is shown")), ["VISIBLE e1", "1 | OK"])
    assert run.outcome == "ready" and run.steps[0].actions == []  # R-S22: the model is not even asked


def test_start_state_follows_the_precondition_then_the_area():
    """R-S20"""
    out = ["Sign-in and session"]
    assert not case().needs_sign_in(out)
    assert case(area="Cart").needs_sign_in(out)
    assert case(preconditions="1. A user is successfully signed in").needs_sign_in(out)
    assert not case(area="Cart", preconditions="The user is not signed in").needs_sign_in(out)
    assert not case(area="Cart", preconditions="The user is signed out").needs_sign_in(out)


def test_a_model_that_does_not_answer_is_not_a_question_for_the_tester():
    with pytest.raises(LLMError):
        explore(case(CLICK), [])


def test_lines_are_read_the_way_the_model_writes_them():
    allowed = {"URL": 2, "STUCK": 1, "TEXT": 3, "CLICK": 2}
    assert parse_lines("/shop.php", allowed) == [["URL", "/shop.php"]]
    assert parse_lines("OPEN /cart.php", {"OPEN": 2}) == [["OPEN", "/cart.php"]]
    assert parse_lines("STUCK: no such button", allowed) == [["STUCK", "no such button"]]
    assert parse_lines("```\n- click | e4\nblah\nCLICK\n```", allowed) == [["CLICK", "e4"]]
    assert parse_lines("TEXT | e1 | a | b", allowed) == [["TEXT", "e1", "a | b"]]


# ---- the browser's answers ---------------------------------------------------------------------------

def test_locators_come_from_playwright_and_must_be_plain():
    """R-S09"""
    assert locator_in("await page.getByRole('link', { name: 'A;b' }).click();", "click") == "getByRole('link', { name: 'A;b' })"
    for bad in ("await page.getByText('a'); evil(); x.click();", "await page.evaluate(() => 1).click();"):
        with pytest.raises(BrowserError):
            locator_in(bad, "click")


def test_leaving_the_site_stops_the_case():
    """R-S03"""
    from script_agent.mcp import Browser
    b = Browser.__new__(Browser)
    b.site, b._call = SITE, lambda *_, **__: page("/x").replace("shop.test", "evil.test")
    with pytest.raises(BrowserError, match="left the application"):
        b.snapshot()


# ---- the script -----------------------------------------------------------------------------------------

def ready_run():
    return explore(case(ENTER, CLICK, title='Sign "in"'), [FILLS, "YES", "VALUE | e2 | {{VALID_EMAIL}}", "CLICK | e4", "YES",
                                                          "URL | /shop.php", "1 | OK"])[0]


def test_the_script_uses_page_objects_and_names_never_values(tmp_path):
    run = ready_run()
    pages = Pages(tmp_path, SITE)
    text = spec(run, pages, "t.xlsx")
    assert 'await signInPage.e2Input.fill(testData.VALID_EMAIL);' in text
    assert 'url.pathname + url.search === "/shop.php"' in text
    assert "user@shop.test" not in text and '"demo"' not in text
    assert "readonly e2Input = this.page.getByTestId('e2-input');" in pages.sources["SignInPage"]
    assert spec(run, pages, "t.xlsx") == text  # a second run reuses the locators
    assert code_review(text, run, ["demo", "user@shop.test"]) == []
    assert code_review(text + "fill('demo')", run, ["demo"]) == ["a login detail is written in the script"]


def test_property_names():
    assert property_name("getByTestId('login-email-input')") == "loginEmailInput"
    assert property_name("getByRole('link', { name: 'Shop Men Fashion' })") == "shopMenFashionLink"
    assert property_name("getByRole('heading', { name: '$0 total' })") == "n0TotalHeading"


def test_a_script_a_person_edited_is_kept(tmp_path):
    """R-S10"""
    f = tmp_path / "a.spec.ts"
    write_spec(f, "one\n")
    write_spec(f, "two\n")
    assert not edited_by_person(f)
    f.write_text(f.read_text() + "// mine\n")
    with pytest.raises(Exception, match="edited by hand"):
        write_spec(f, "three\n")
    write_spec(f, "three\n", force=True)
    assert f.read_text().endswith("three\n")


@pytest.mark.parametrize("error, status", [("", "Passing"), ("expect failed", "Failing")])
def test_the_whole_run_reports_what_playwright_said(tmp_path, monkeypatch, error, status):
    """R-S11: a failing script is reported as failing."""
    root = tmp_path / "automation"
    (root / "data").mkdir(parents=True)
    (root / "pages").mkdir()
    (root / ".env").write_text("BASE_URL=https://shop.test\nVALID_EMAIL=user@shop.test\nVALID_PASSWORD=demo\n")
    (root / "conventions.json").write_text(json.dumps(SITE.conventions))
    (root / "data" / "test-data.json").write_text(json.dumps({n: {"env": n} for n in ("VALID_EMAIL", "VALID_PASSWORD")}))
    monkeypatch.setattr(pipeline, "TRACES", tmp_path / "traces")
    monkeypatch.setattr(pipeline, "ORIGINALS", tmp_path / "originals")
    monkeypatch.setattr(pipeline, "type_check", lambda root: "")
    monkeypatch.setattr(pipeline, "run_script", lambda script, root: error)
    x = excel(tmp_path / "t.xlsx", [("TC-1", 1, *ENTER, "Yes"), (None, 2, *CLICK, None)])
    wb = load_workbook(x)
    for r in (2, 3):
        wb.active.cell(r, 4, "Sign-in and session")
    wb.save(x)
    llm = FakeLLMClient([FILLS, "YES", "VALUE | e2 | {{VALID_EMAIL}}", "CLICK | e4", "YES", "URL | /shop.php", "1 | OK"])
    results, warnings, trace = pipeline.generate(x, llm, root=root, say=lambda _: None, browser_factory=FakeBrowser)
    out = pipeline.save(results, warnings, x, "fake", tmp_path / "out")
    assert results[0].status == status and results[0].script.exists()
    assert status.lower() in out.read_text() and "user@shop.test" not in trace.read_text()


# ---- the model behind it -----------------------------------------------------------------------------------

def test_claude_and_openai_have_the_same_chat_as_ollama():
    pytest.importorskip("anthropic"), pytest.importorskip("openai")
    seen = {}
    usage = SimpleNamespace(input_tokens=5, output_tokens=2)

    def claude(**kw):
        seen.update(kw)
        return SimpleNamespace(stop_reason="end_turn", model="m", usage=usage, content=[
            SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text="YES")])
    sdk = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=claude)))
    reply = ClaudeClient(sdk=sdk).chat("s", "u")
    assert (reply.text, reply.prompt_tokens) == ("YES", 5)
    assert seen["model"] == "claude-opus-5-6" and seen["system"] == "s" and "temperature" not in seen

    refused = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(
        create=lambda **_: SimpleNamespace(stop_reason="refusal"))))
    with pytest.raises(LLMError, match="refusal"):
        ClaudeClient(sdk=refused).chat("s", "u")

    def gpt(status="completed"):
        return SimpleNamespace(responses=SimpleNamespace(create=lambda **_: SimpleNamespace(
            status=status, output_text="YES", model="m", usage=usage)))
    assert OpenAIClient("m", sdk=gpt()).chat("s", "u").text == "YES"
    with pytest.raises(LLMError):
        OpenAIClient("m", sdk=gpt("incomplete")).chat("s", "u")


def test_the_provider_is_chosen_by_name(monkeypatch):
    monkeypatch.delenv("SCRIPT_LLM_MODEL", raising=False)
    monkeypatch.delenv("SCRIPT_LLM_PROVIDER", raising=False)
    assert make_client().settings.num_ctx >= 16_384
    with pytest.raises(ValueError, match="SCRIPT_LLM_MODEL"):
        make_client("openai")
    with pytest.raises(ValueError, match="Unknown"):
        make_client("other")
