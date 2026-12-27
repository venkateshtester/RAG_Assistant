"""Agent 4 without a model and without a browser: FakeLLMClient plus a scripted FakeBrowser."""

import json
from types import SimpleNamespace

import pytest
from openpyxl import Workbook, load_workbook

from rag_assistant.llm import FakeLLMClient, LLMError, LLMReply, RunStopped
from script_agent import pipeline
from script_agent.bdd import Steps, definitions, edited_by_person, scenario_of, script_text, split_feature, statements, without
from script_agent.cases import AutoCase, CaseStep, Doubt, check_case, read_cases, write_doubts
from script_agent.config import Site, TestData
from script_agent.explore import Action, CaseRun, Check, Explorer, StepRun, parse_lines, same_words
from script_agent.match import COMPARE, COVER, checks_differ, names_several, not_covered, page_differs, unchecked
from script_agent.mcp import Browser, BrowserError, Snapshot, locator_in
from script_agent.pr import ready as pr_ready
from script_agent.providers import make_client
from script_agent.write import Pages, check_code, code_review, key_action, property_name, save_script, scenario_text

SITE = Site("https://shop.test", {
    "bot_check_title": "Checking your browser", "page_names": {"/": "SignInPage"},
    "site_map": {"/": "sign-in page", "/cart.php": "cart page"},
    "page_words": {"sign[- ]?in page": ["/"], "shop home page": ["/shop.php"], "cart page": ["/cart.php"]},
    "signed_out_areas": ["Sign-in and session"],
    "sign_in": {"path": "/", "email": "e", "password": "p", "submit": "s", "lands_on": "/shop.php"}})
DATA = TestData({"VALID_EMAIL": "user@shop.test", "VALID_PASSWORD": "demo", "WRONG_PASSWORD": "nope-123"},
                {"VALID_EMAIL": "", "VALID_PASSWORD": "", "WRONG_PASSWORD": "a wrong password"},
                {"VALID_EMAIL", "VALID_PASSWORD"}, {"WRONG_PASSWORD": "incorrect|wrong|invalid"})


def page(path: str, *lines: str) -> str:
    body = "\n".join(lines)
    return f"### Page\n- Page URL: https://shop.test{path}\n- Page Title: T{path}\n### Snapshot\n```yaml\n{body}\n```"


LOGIN = ('- heading "Sign in" [ref=e1]', '- textbox "Email" [ref=e2]', '- textbox "Password" [ref=e3]', '- button "Login" [ref=e4]')


class Model(FakeLLMClient):
    """The fake model; it finds every check fitting (R-S32) and every part checked (R-S36) unless a test
    gives `verdicts` or `covers`."""

    def __init__(self, replies, verdicts=(), covers=()):
        super().__init__(replies)
        self.verdicts, self.compared, self.covers = list(verdicts), [], list(covers)

    def chat(self, system, user, schema=None, history=None):
        if system == COVER:
            expected = user.split("EXPECTED RESULT: ")[1].split("\n")[0]
            return LLMReply(text=self.covers.pop(0) if self.covers else f"{expected} | 1", model="fake")
        if system != COMPARE:
            return super().chat(system, user, schema, history)
        self.compared.append(user)
        return LLMReply(text=self.verdicts.pop(0) if self.verdicts else "VERDICT: SAME", model="fake")


class FakeBrowser:
    """A two-page shop: a right password opens /shop.php, a wrong one shows an alert."""

    def __init__(self, *_):
        self.path, self.lines, self.fields, self.clicks = "/", list(LOGIN), {}, []

    def __enter__(self): return self
    def __exit__(self, *_): pass
    def open(self, path): pass
    def wait(self, seconds): pass
    def label_of(self, ref, snap): return ""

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
    browser, llm = FakeBrowser(), Model(replies)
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
    _, browser, llm = explore(case(ENTER, CLICK), [FILLS, "YES", "CLICK | e4", "YES",
                                                   "URL | /shop.php", "1 | OK"])
    assert browser.clicks == ["e4"]
    sent = json.dumps(llm.calls)
    assert "user@shop.test" not in sent and ": demo" not in sent


# ---- the explorer ---------------------------------------------------------------------------------

def test_a_good_run_is_ready_and_adds_the_address_check():
    """R-S17"""
    run, *_ = explore(case(ENTER, CLICK), [FILLS, "YES",
                                           "CLICK | e4", "YES", "VISIBLE | f1", "1 | OK\n2 | WEAK | only a headline"])
    assert run.outcome == "ready" and not run.doubts
    assert [c.kind for c in run.steps[0].checks] == ["value", "value"]
    assert [c.kind for c in run.steps[1].checks] == ["url", "visible"]
    assert run.steps[1].weak == "only a headline"


def test_a_check_that_was_already_true_is_rejected():
    """R-S05, R-S06, R-S07: the failed sign-in must not pass on 'Sign in is visible'."""
    wrong = case(("Enter the valid email and a wrong password", "Fields hold the values"), ("Click the sign in button", "An error is shown"))
    run, *_ = explore(wrong, ["FILL | e2 | {{VALID_EMAIL}}\nFILL | e3 | {{WRONG_PASSWORD}}", "YES",
                              "CLICK | e4", "YES", "VISIBLE | e1", "URL | /", "TEXT | e9 | Welcome"])
    assert run.outcome == "doubt" and run.steps[1].checks == [] and run.steps[1].retries == 3
    assert "What exactly should the page show?" in run.doubts[0].text


def test_a_box_that_was_there_before_proves_nothing_when_it_is_ticked():
    """R-S06: the script for "filter by Mobile" only checked that the Mobile box is visible."""
    class Filter(FakeBrowser):
        def click(self, ref):
            self.lines = [ln.replace('"Mobile"', '"Mobile" [checked]') for ln in self.lines] + ['- text "3 products" [ref=e9]']
            return "getByText('Mobile')"
    b = Filter()
    b.lines = ['- checkbox "Mobile" [ref=e5]', '- text "9 products" [ref=e8]']
    llm = Model(["CLICK | e5", "YES", "VISIBLE | e5", "TEXT | e5 | Mobile", "TEXT | e9 | 3 products", "1 | OK"])
    run = Explorer(llm, b, SITE, DATA).run(case(("Select the 'Mobile' filter", "Only mobiles are listed")))
    assert run.outcome == "ready" and run.steps[0].retries == 2 and run.steps[0].checks[0].locator == "getByTestId('e9')"


def test_a_count_that_is_a_part_of_the_old_one_is_checked_as_a_whole(tmp_path):
    """R-S34: 'contains "5 products"' is also true for "25 products", so the script was green without the filter."""
    class Filter(FakeBrowser):
        def click(self, ref):
            self.lines = ['- checkbox "Mobile" [checked] [ref=e5]', '- generic [ref=e8]: 5 products']
            return "getByText('Mobile')"
        def inspect(self, ref):
            return "getByText('5 products')", {"text": "5 products", "value": "", "visible": True}
    b = Filter()
    b.lines = ['- checkbox "Mobile" [ref=e5]', '- generic [ref=e8]: 25 products']
    b.snapshot = lambda: Snapshot.parse(page("/", *b.lines))
    llm = Model(["CLICK | e5", "YES", "TEXT | e8 | products", "TEXT | e8 | 5 products", "1 | OK"])
    run = Explorer(llm, b, SITE, DATA).run(case(("Select the 'Mobile' filter", "Only mobiles are listed")))
    check = run.steps[0].checks[0]
    assert run.outcome == "ready" and check.exact and check.proves and run.steps[0].retries == 1
    assert "New or changed since the step" in llm.calls[3]["user"] and "5 products" in llm.calls[3]["user"]
    (tmp_path / "pages").mkdir()
    assert '.toHaveText("5 products")' in check_code(check, Pages(tmp_path, SITE))


@pytest.mark.parametrize("empty_looks, works", [(3, True), (99, False)])
def test_the_sign_in_waits_for_its_form_but_not_for_ever(empty_looks, works):
    """After the site's own browser check the page can still be empty for a moment."""
    class Late(FakeBrowser):
        looks = 0
        def fill(self, ref, text):
            if ref == '[data-testid="e"]':
                self.looks += 1
                if self.looks <= empty_looks:
                    raise BrowserError(f'Error: "{ref}" does not match any elements.')
            return super().fill(ref, text)
        def click(self, ref): self.path = "/shop.php"
    b = Late()
    ex = Explorer(Model([]), b, SITE, DATA)
    if works:
        assert ex.sign_in().path == "/shop.php" and b.looks == 4
    else:
        with pytest.raises(BrowserError, match="does not match"):
            ex.sign_in()
        assert b.looks == 60


def test_a_text_without_its_ref_is_found_when_it_is_there_once():
    run, *_ = explore(case(("Verify the heading", "The heading is shown")), ["TEXT | Sign in |", "1 | OK"])
    assert run.outcome == "ready" and run.steps[0].checks[0].locator == "getByTestId('e1')"
    run, *_ = explore(case(("Verify the heading", "The heading is shown")), ["TEXT | Goodbye |"] * 3)
    assert run.outcome == "doubt"  # the page still decides (R-S05)


def test_a_last_step_that_only_looks_does_not_replace_the_missing_proof():
    """R-S07"""
    run, *_ = explore(case(("Click the sign in button", "Something happens"), ("Verify the page", "The sign-in page is shown")),
                      ["CLICK | e4", "YES", "UNCLEAR | what?", "VISIBLE | e1"])
    assert run.outcome == "doubt" and "would pass even" in run.doubts[-1].text


def test_a_different_result_is_a_possible_defect_not_a_script():
    """R-S08"""
    run, *_ = explore(case(("Enter the valid email and a wrong password", "Fields hold the values"), CLICK),
                      ["FILL | e3 | {{WRONG_PASSWORD}}", "YES", "CLICK | e4", "YES",
                       "MISMATCH | an error is shown"])
    assert run.outcome == "mismatch" and "Is this a defect" in run.doubts[0].text


def test_not_navigating_is_retried_and_never_called_a_defect():
    run, *_ = explore(case(("Navigate to the cart page from the menu", "The cart is displayed")),
                      ["NONE", "MISMATCH | this is the sign-in page", "NONE", "MISMATCH | still the sign-in page"])
    assert run.outcome == "doubt" and "defect" not in run.doubts[0].text


def test_the_check_must_be_what_the_test_case_expects_not_what_the_page_shows():
    """R-S32: 'the link opens the cart' passed because the script checked the page it really got."""
    for expected in ("The cart page is opened", 'The message "You have 3 items" is shown'):
        run, _, llm = explore(case(ENTER, ("Click the sign in button", expected)), [FILLS, "YES", "CLICK | e4", "YES"])
        assert run.outcome == "mismatch" and "Is this a defect" in run.doubts[0].text and run.steps[1].checks == []
        assert len(llm.calls) == 4  # code saw it: the model was not asked what proves it


def test_a_check_that_disagrees_is_asked_again_and_never_becomes_a_script():
    """R-S32"""
    step = ("Click the sign in button", "The user is greeted")
    replies = [FILLS, "YES", "CLICK | e4", "YES", "VISIBLE | f2", "VISIBLE | f1", "1 | OK"]
    llm = Model(list(replies), ["EXPECTED: a greeting\nFOUND: a logout button\nVERDICT: DIFFERENT", "VERDICT: SAME"])
    run = Explorer(llm, FakeBrowser(), SITE, DATA).run(case(ENTER, step))
    assert run.outcome == "ready" and [c.shown for c in run.steps[1].checks] == ["Shop"]
    assert "a logout button" in llm.calls[5]["user"] and "The user is greeted" in llm.calls[5]["user"]
    for replies_after in (["VISIBLE | f2"] * 3, ["VISIBLE | f2", "UNCLEAR | no greeting"]):
        for steps in ([ENTER, step], [ENTER, step, ("Verify the shop", "The shop home page is shown")]):
            llm = Model([*replies[:4], *replies_after], ["VERDICT: DIFFERENT"] * 3)
            run = Explorer(llm, FakeBrowser(), SITE, DATA).run(case(*steps))
            assert run.outcome == "doubt" and len(run.steps) == 2  # also a step in the middle stops the case


def snap(path, *lines):
    return Snapshot.parse(page(path, *lines))


@pytest.mark.parametrize("expected, path, differs", [
    ("The cart page is opened", "/register.php", True), ("The cart page is opened", "/cart.php?x=1", False),
    ("The cart page is not opened", "/register.php", False), ("The cart page link is blue", "/", False),
    ("The user returned from the cart page to the shop home page", "/", False),  # two pages named: code cannot tell
    ('Message "Your Cart is Empty" is shown', "/cart.php", False), ("Message “your cart is empty!” is shown", "/cart.php", False),
    ('Message "You have 3 items" is shown', "/cart.php", True), ('The message "You have 3 items" is not shown', "/cart.php", False),
    ('The price "$5.00" is shown', "/cart.php", False), ('The price "$500" is shown', "/cart.php", True),
    ("Only 'Laptop' items are shown", "/cart.php", False), ("The category's page and the user's name are shown", "/", False)])
def test_code_sees_another_page_or_a_missing_message(expected, path, differs):
    """R-S32"""
    now = snap(path, '- generic [ref=e1]: Your Cart is Empty', '- text: $5.00')
    assert bool(page_differs(expected, now, SITE.conventions["page_words"])) == differs


def test_code_compares_quotes_numbers_and_pages_and_leaves_the_rest_to_the_model():
    """R-S32"""
    def result(expected, *checks):
        return checks_differ(expected, list(checks), SITE.conventions["page_words"])
    empty = Check("text", "/", "getByTestId('m')", "Your Cart is Empty")
    assert result('"Your Cart is Empty" is shown', empty) == ""
    assert result('The "Start Shopping" button is shown', Check("visible", "/", "getByTestId('start-shopping-btn')")) == ""
    assert "not checked" in result('"Total" is shown', empty)
    assert result('"Total" and "Your Cart is Empty" are shown', empty) == ""  # the missing one: unchecked()
    assert "another number" in result("The total $25 is shown", Check("text", "/", "x", "Total: $0"))
    assert result("The total 1,000 is shown", Check("text", "/", "x", "Total: 1000")) is None
    assert result("The cart page is opened", Check("url", "/cart.php", value="/cart.php")) == ""
    assert result("The cart page is opened", empty) is None and result("An error is shown", empty) is None


def test_a_page_with_two_addresses_is_described_the_same_way():
    site = Site(SITE.base_url, {**SITE.conventions, "page_names": {"/": "SignInPage", "/index.php": "SignInPage"}})
    about = Explorer(Model([]), None, site, DATA).about_page
    assert about(snap("/index.php")) == about(snap("/")) == "sign-in page"
    assert about(snap("/cart.php")) == "cart page" and about(snap("/other.php")) == "T/other.php"


def test_the_comparison_never_sees_a_login_detail():
    class Greets(FakeBrowser):
        def click(self, ref):
            super().click(ref)
            self.lines = ['- heading "Hello user@shop.test" [ref=f1]']
            return "getByTestId('b')"
    llm = Model([FILLS, "YES", "CLICK | e4", "YES", "VISIBLE | f1", "1 | OK"])
    Explorer(llm, Greets(), SITE, DATA).run(case(ENTER, ("Click the sign in button", "The user is greeted")))
    assert "Hello" in llm.compared[0] and "user@shop.test" not in llm.compared[0]


def test_a_box_under_its_label_is_ticked_by_clicking_the_label():
    """R-S33"""
    class Styled(Browser):
        def __init__(self, covered=True): self.covered = covered
        def _call(self, tool, target="", function=""):
            box = target == "e5" and self.covered or target == "e6"
            return f'### Result\n"{"box-1" if box else ""}"\n### Ran Playwright code'
    now = snap("/", '- checkbox "Mobile" [ref=e5]', '- generic [ref=e6]: Mobile', '- button "Go" [ref=e7]')
    assert Styled().label_of("e5", now) == "e6"
    assert Styled(covered=False).label_of("e5", now) == "" and Styled().label_of("e7", now) == ""
    alone = snap("/", '- checkbox "Mobile" [ref=e5]', '- button "Go" [ref=e7]')
    assert Styled().label_of("e5", alone) == 'label[for="box-1"]'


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
    run, *_ = explore(case(("Navigate to the cart page from the menu", "The cart is shown")),
                      ["OPEN | /admin.php", "OPEN | /cart.php", "YES", "UNCLEAR | x"])
    assert [a.kind for a in run.steps[0].actions] == ["open"] and run.steps[0].retries == 1
    run, *_ = explore(case(("Select a quantity of 1", "1 is shown")), ["OPEN | /cart.php"] * 3)
    assert run.steps[0].actions == [] and run.outcome == "doubt"


def test_opening_a_page_again_makes_its_content_checkable():
    run, *_ = explore(case(("Verify the heading", "Shown"), ("Navigate to the sign-in page again", "Shown"), ("Verify the button", "Shown")),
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


def test_typing_is_checked_by_code_unless_the_expected_result_says_more():
    """R-S29"""
    run, _, llm = explore(case(ENTER), [FILLS, "YES", "1 | OK"])
    assert [c.words() for c in run.steps[0].checks] == ["getByTestId('e2') holds {{VALID_EMAIL}}", "getByTestId('e3') holds {{VALID_PASSWORD}}"]
    assert run.outcome == "ready" and len(llm.calls) == 3
    for expected in ("The field accepts 5", "An input error is accepted", "The input is not accepted", 'The field holds "x"'):
        run, _, llm = explore(case(("Enter the valid email", expected)), ["FILL | e2 | {{VALID_EMAIL}}", "YES", "UNCLEAR | asked"])
        assert "EXPECTED RESULT" in llm.calls[-1]["user"] and run.outcome == "doubt"


def test_a_field_that_does_not_keep_the_value_goes_to_the_model():
    """R-S29"""
    class Clears(FakeBrowser):
        def fill(self, ref, text):
            self.fields[ref] = "10"
            return f"getByTestId('{ref}-input')"
    llm = Model(["FILL | e2 | 11", "YES", "MISMATCH | the field shows 10"])
    run = Explorer(llm, Clears(), SITE, DATA).run(case(("Enter 11", "The field accepts the value")))
    assert run.outcome == "mismatch" and run.steps[0].checks == []


def test_an_icon_button_is_checked_by_its_label():
    """The shop's Logout button is an icon: no text, only a label. It was refused three times."""
    class Icon(FakeBrowser):
        def inspect(self, ref):
            locator, shown = super().inspect(ref)
            return locator, {**shown, "text": "" if ref == "f2" else shown["text"]}
    llm = Model([FILLS, "YES", "CLICK | e4", "YES", "TEXT | f2 | Logout", "1 | OK"])
    run = Explorer(llm, Icon(), SITE, DATA).run(case(ENTER, CLICK))
    assert run.outcome == "ready" and [c.kind for c in run.steps[1].checks] == ["url", "visible"] and run.steps[1].retries == 0
    llm = Model([FILLS, "YES", "CLICK | e4", "YES", *["TEXT | f2 | Goodbye"] * 3])
    assert Explorer(llm, Icon(), SITE, DATA).run(case(ENTER, CLICK)).outcome == "doubt"  # a wrong label still fails


def test_a_page_is_sent_once_and_the_conversation_only_grows():
    """Prompt caching: a model reuses a prompt only when an earlier one is its exact beginning."""
    wrong = case(("Enter an incorrect password", "The field accepts it"), ("Click the sign in button", "An error is shown"),
                 ("Verify the user stays", "The sign-in page is shown"))
    run, _, llm = explore(wrong, ["FILL | e3 | {{WRONG_PASSWORD}}", "YES", "CLICK | e4", "YES", "TEXT | e9 | Welcome",
                                  "TEXT | e9 | Invalid email or password!", "URL | /", "1 | OK"])
    assert run.outcome == "ready"
    talk = [c for c in llm.calls if "QUESTION ACT" in c["system"]]
    assert len({c["system"] for c in talk}) == 1 and len(talk) == 5
    for before, after in zip(talk, talk[1:]):
        assert [q for q, _ in after["history"]] == [q for q, _ in before["history"]] + [before["user"]]
    assert sum("SNAPSHOT:" in c["user"] for c in talk) == 1
    assert '- textbox "Email" [ref=e2]' not in talk[2]["user"] and '- alert "Invalid email or password!"' in talk[2]["user"]
    assert talk[3]["user"].startswith("NEW ON THE PAGE: nothing") and "EXPECTED RESULT" not in talk[3]["user"]  # a short retry
    assert all("history" not in c or c["history"] == [] for c in llm.calls if c not in talk)  # the second opinion sees no talk


def test_another_page_starts_a_new_conversation():
    _, _, llm = explore(case(ENTER, CLICK), [FILLS, "YES", "CLICK | e4", "YES", "URL | /shop.php", "1 | OK"])
    check = llm.calls[4]
    assert check["history"] == [] and "PAGE /shop.php SNAPSHOT" in check["user"] and '"Login"' not in check["user"]
    assert "/cart.php" not in llm.calls[0]["user"]  # no site map: the step does not go to a page
    _, _, llm = explore(case(("Navigate to the cart page from the menu", "Shown")), ["OPEN | /cart.php", "YES", "UNCLEAR | x"])
    assert "/cart.php = cart page" in llm.calls[0]["user"]


def test_a_step_that_does_something_is_never_skipped():
    """R-S31: a script passed without ever clicking the filter it was about."""
    run, browser, _ = explore(case(ENTER, CLICK), [FILLS, "YES", "NONE", "NONE", "NONE"])
    assert run.outcome == "doubt" and "could not do it" in run.doubts[0].text and browser.clicks == []


def test_a_refused_element_is_not_tried_again():
    """A click that cannot work costs 5 s each time."""
    class Covered(FakeBrowser):
        def click(self, ref):
            self.clicks.append(ref)
            raise BrowserError("Timeout 5000ms exceeded")
    browser = Covered()
    run = Explorer(Model(["CLICK | e4", "YES", "CLICK | e4", "CLICK | e4"]), browser, SITE, DATA).run(case(CLICK))
    assert browser.clicks == ["e4"] and run.outcome == "doubt"


def test_a_slow_page_is_waited_for_and_a_restless_one_is_not_waited_for_long():
    class Timed(FakeBrowser):
        waited = 0.0
        def wait(self, seconds): self.waited += seconds
        def snapshot(self):
            if self.late and self.waited >= self.late:
                self.lines = [*LOGIN, '- alert "Saved" [ref=e9]']
            if self.restless:
                self.lines = [*LOGIN, f'- text "{self.waited}" [ref=e8]']
            return super().snapshot()
    def settle(late=0, restless=False, acted=True):
        b = Timed(); b.late = b.restless = 0
        before = b.snapshot()
        b.late, b.restless = late, restless
        return Explorer(None, b, SITE, DATA).settled(before, acted), b.waited
    snap, waited = settle(late=3)
    assert "Saved" in snap.lines[-1] and waited == 3.5
    assert settle()[1] == 4.0  # nothing ever changed
    assert settle(restless=True)[1] == 1.0 and settle(acted=False)[1] == 0.5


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
    return explore(case(ENTER, CLICK, title='Sign "in"'), [FILLS, "YES", "CLICK | e4", "YES",
                                                          "URL | /shop.php", "1 | OK"])[0]


def script(run, pages) -> str:
    """The scenario with its step definitions, as they would be on disk."""
    steps = Steps(pages.root)
    return steps.script(scenario_text(run, pages, steps, "t.xlsx"))


def test_the_script_uses_page_objects_and_names_never_values(tmp_path):
    run = ready_run()
    pages = Pages(tmp_path, SITE)
    text = script(run, pages)
    assert 'await this.signInPage.e2Input.fill(testData.VALID_EMAIL);' in text
    assert 'url.pathname + url.search === "/shop.php"' in text
    assert "user@shop.test" not in text and '"demo"' not in text
    assert "readonly e2Input = this.page.getByTestId('e2-input');" in pages.sources["SignInPage"]
    assert script(run, pages) == text  # a second run reuses the locators
    assert code_review(text, run, ["demo", "user@shop.test"]) == []
    assert code_review(text + "fill('demo')", run, ["demo"]) == ["a login detail is written in the script"]


def test_property_names():
    assert property_name("getByTestId('login-email-input')") == "loginEmailInput"
    assert property_name("getByRole('link', { name: 'Shop Men Fashion' })") == "shopMenFashionLink"
    assert property_name("getByRole('heading', { name: '$0 total' })") == "n0TotalHeading"


CART = "getByTestId('cart')"


def put(root, id_, *steps, area="Cart", force=False):
    """Write a script as the agent does. Each step: (action, expected, locator to click)."""
    run = CaseRun(case(*[(a, e) for a, e, _ in steps], id=id_, area=area, title=id_),
                  [StepRun(CaseStep(n, a, e), [Action("click", "/", loc)], [Check("visible", "/", CART)]) for n, (a, e, loc) in enumerate(steps, 1)])
    (root / "pages").mkdir(exist_ok=True)
    path, pages, code = pipeline.feature_path(root, run.case), Pages(root, SITE), Steps(root)
    code.forget(path, id_)
    scenario = scenario_text(run, pages, code, "t.xlsx")
    save_script(path, run.case, scenario, code, force)
    pages.save()
    return path


ADD, OPEN = ("Click Add", "The cart is shown", "getByTestId('add')"), ("Click Cart", "The cart is shown", "getByTestId('cart-link')")


def test_a_module_is_one_feature_and_every_test_case_a_scenario_in_it(tmp_path):
    """R-S39"""
    path = put(tmp_path, "TC-FR01-01", ADD, area="Shopping cart")
    assert put(tmp_path, "TC-FR01-02", OPEN, area="Shopping cart") == path
    home = put(tmp_path, "TC-FR05-01", ADD, area="Home page")
    assert [f.name for f in sorted((tmp_path / "features").iterdir())] == ["home-page.feature", "shopping-cart.feature"]
    text = path.read_text()
    assert text.startswith("@shopping-cart\nFeature: Shopping cart\n\n  # agent-hash: ") and text.count("Feature:") == 1
    assert text.index("Scenario: TC-FR01-01") < text.index("Scenario: TC-FR01-02") and "TC-FR05-01" in home.read_text()
    assert "  @TC-FR01-01 @FR-01 @positive\n  Scenario: TC-FR01-01" in text
    assert "    # Step 1\n    When Click Add\n    Then The cart is shown\n" in text and "await" not in text
    assert list(definitions((tmp_path / "steps" / "shopping-cart.steps.ts").read_text())) == ["Click Add", "The cart is shown", "Click Cart"]
    assert "the application is open" in (tmp_path / "steps" / "common.steps.ts").read_text()
    assert "get signInPage(): SignInPage" in (tmp_path / "support" / "world.ts").read_text()


def test_a_new_version_takes_the_place_of_the_old_scenario_only(tmp_path):
    path = put(tmp_path, "TC-1", ADD)
    put(tmp_path, "TC-10", ADD)
    path.write_text(path.read_text() + "\n  @mine\n  Scenario: my own\n    When I look\n")
    others = split_feature(path.read_text())[1][1:]
    put(tmp_path, "TC-1", OPEN)
    head, scenarios = split_feature(path.read_text())
    assert head == "@cart\nFeature: Cart\n" and scenarios[1:] == others and len(scenarios) == 3
    assert "Click Cart" in scenarios[0] and "Click Add" not in scenarios[0]


def test_the_same_words_share_a_step_and_other_code_gets_other_words(tmp_path):
    """R-S39: Cucumber refuses two definitions with the same words, also in two files."""
    cart, checkout = put(tmp_path, "TC-1", ADD), put(tmp_path, "TC-2", ADD, area="Checkout")
    assert not (tmp_path / "steps" / "checkout.steps.ts").exists()
    put(tmp_path, "TC-3", ("Click Add", "The cart is shown", "getByTestId('add-from-list')"), area="Checkout")
    assert "When Click Add (TC-3, step 1)\n" in scenario_of(checkout, "TC-3") and "When Click Add\n" in scenario_of(checkout, "TC-2")
    assert "addFromList" in script_text(checkout, "TC-3") and "addFromList" not in script_text(cart, "TC-1")
    assert not any(edited_by_person(p, i) for p, i in ((cart, "TC-1"), (checkout, "TC-2"), (checkout, "TC-3")))


def test_a_new_version_leaves_no_old_step_behind_and_no_shared_one_out(tmp_path):
    path = put(tmp_path, "TC-1", ADD)
    put(tmp_path, "TC-2", ADD, OPEN)
    file = tmp_path / "steps" / "cart.steps.ts"
    file.write_text(file.read_text() + "\nWhen(/^my own (.+)$/, async function (this: ShopWorld, x: string) {\n  await mine(x);\n});\n")
    put(tmp_path, "TC-2", ADD)
    assert "Click Cart" not in file.read_text() and "Click Add" in file.read_text() and "my own" in file.read_text()
    assert not edited_by_person(path, "TC-1") and not edited_by_person(path, "TC-2")


def test_signs_that_mean_something_to_cucumber_are_escaped(tmp_path):
    words = 'Enter 5/10 (max) in {qty} and "OK" \\ go'
    path = put(tmp_path, "TC-1", (words, "Shown", "getByTestId('x')"))
    source = (tmp_path / "steps" / "cart.steps.ts").read_text()
    assert r'5\\/10 \\(max\\) in \\{qty\\}' in source and words in definitions(source)
    assert "no step definition" not in script_text(path, "TC-1")
    assert "no step definition for: Gone" in Steps(tmp_path).script("  Scenario: x\n    When Gone\n")


def test_a_script_a_person_edited_is_kept(tmp_path):
    """R-S10: an edit in the scenario or in a step definition it uses, and only for the test cases it touches."""
    path = put(tmp_path, "TC-1", ADD)
    put(tmp_path, "TC-2", ADD)
    path.write_text(path.read_text().replace("Scenario: TC-1 TC-1", "Scenario: TC-1 my title"))
    assert edited_by_person(path, "TC-1") and not edited_by_person(path, "TC-2")
    with pytest.raises(Exception, match="edited by hand"):
        put(tmp_path, "TC-1", OPEN)
    put(tmp_path, "TC-1", OPEN, force=True)
    assert not edited_by_person(path, "TC-1") and "Click Cart" in scenario_of(path, "TC-1")
    file = tmp_path / "steps" / "cart.steps.ts"
    file.write_text(file.read_text().replace("this.signInPage.cartLink.click()", "this.signInPage.cartLink.dblclick()"))
    assert edited_by_person(path, "TC-1") and not edited_by_person(path, "TC-2")


def test_the_proof_copy_changes_one_step_and_no_real_file(tmp_path):
    """R-S37: step 3 has the words and the code of step 1; only step 3 loses its click."""
    path = put(tmp_path, "TC-1", ADD, OPEN, ADD)
    put(tmp_path, "TC-2", ADD)
    before = {f: f.read_text() for f in tmp_path.rglob("*") if f.is_file()}
    feature, extra = without(path, "TC-1", 3, "await this.signInPage.add.click();", tmp_path / ".without")
    assert all(f.read_text() == t for f, t in before.items())
    text = feature.read_text()
    assert text.count("When Click Add\n") == 1 and text.count("(one action taken out)") == 1 and "TC-2" not in text
    assert text.index("# Step 3") < text.index("(one action taken out)") and "Feature: Cart" in text
    assert "click" not in extra.read_text() and "taken out to see" in extra.read_text()
    with pytest.raises(ValueError, match="has no line"):
        without(path, "TC-1", 2, "await nothing();", tmp_path / ".without")


def test_the_code_of_a_step_is_found_by_its_number(tmp_path):
    path = put(tmp_path, "TC-1", ADD, OPEN)
    assert statements(script_text(path, "TC-1")) == {
        1: ["await this.signInPage.add.click()", "await expect(this.signInPage.cart).toBeVisible()"],
        2: ["await this.signInPage.cartLink.click()", "await expect(this.signInPage.cart).toBeVisible()"]}


def cucumber(*steps):
    return [{"elements": [{"steps": [{"keyword": "When ", "name": "x", "result": {"status": s, **({"error_message": m} if m else {})}} for s, m in steps]}]}]


def test_only_a_scenario_that_ran_and_passed_counts():
    """R-S11"""
    assert pipeline.first_error(cucumber(("passed", ""), ("passed", ""))) == ""
    assert pipeline.first_error(cucumber(("passed", ""), ("failed", "\x1b[31mexpect(x) failed"), ("skipped", ""))) == "expect(x) failed"
    assert pipeline.first_error(cucumber(("undefined", ""))) == "step undefined: x"
    assert "no scenario" in pipeline.first_error([])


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
    monkeypatch.setattr(pipeline, "run_script", lambda script, case_id, root, times=2, extra=None: error if times == 2 else "expect(locator) failed")
    x = excel(tmp_path / "t.xlsx", [("TC-1", 1, *ENTER, "Yes"), (None, 2, *CLICK, None)])
    wb = load_workbook(x)
    for r in (2, 3):
        wb.active.cell(r, 4, "Sign-in and session")
    wb.save(x)
    llm = Model([FILLS, "YES", "CLICK | e4", "YES", "URL | /shop.php", "1 | OK"])
    results, warnings, trace = pipeline.generate(x, llm, root=root, say=lambda _: None, browser_factory=FakeBrowser, need_pass=False)
    out = pipeline.save(results, warnings, x, "fake", tmp_path / "out")
    assert results[0].status == status and results[0].script.exists()
    assert status.lower() in out.read_text() and "user@shop.test" not in trace.read_text()


def test_an_unchanged_case_is_only_run_again(tmp_path, monkeypatch):
    """R-S30, R-S43"""
    root = tmp_path / "automation"
    (root / "data").mkdir(parents=True)
    (root / "pages").mkdir()
    (root / ".env").write_text("BASE_URL=https://shop.test\nVALID_EMAIL=user@shop.test\nVALID_PASSWORD=demo\n")
    (root / "conventions.json").write_text(json.dumps(SITE.conventions))
    (root / "data" / "test-data.json").write_text(json.dumps({n: {"env": n} for n in ("VALID_EMAIL", "VALID_PASSWORD")}))
    monkeypatch.setattr(pipeline, "TRACES", tmp_path / "traces")
    monkeypatch.setattr(pipeline, "ORIGINALS", tmp_path / "originals")
    monkeypatch.setattr(pipeline, "type_check", lambda root: "")
    errors = []
    monkeypatch.setattr(pipeline, "run_script", lambda script, case_id, root, times=2, extra=None:
                        "expect(locator) failed" if times == 1 else errors.pop(0) if errors else "")

    def table(expected=CLICK[1]):
        x = excel(tmp_path / "t.xlsx", [("TC-1", 1, *ENTER, "Yes"), (None, 2, CLICK[0], expected, None)])
        wb = load_workbook(x)
        for r in (2, 3):
            wb.active.cell(r, 4, "Sign-in and session")
        wb.save(x)
        return x

    def go(x, **options):
        llm = Model([FILLS, "YES", "CLICK | e4", "YES", "URL | /shop.php", "1 | OK"])
        results, *_ = pipeline.generate(x, llm, root=root, say=lambda _: None, browser_factory=FakeBrowser, need_pass=False, **options)
        return results[0], len(llm.calls)

    first, calls = go(table())
    assert (first.status, first.kept, calls) == ("Passing", False, 6)
    again, calls = go(table())
    assert (again.status, again.kept, again.confidence, calls) == ("Passing", True, first.confidence, 0)
    assert len((tmp_path / "originals" / "runs.jsonl").read_text().splitlines()) == 1  # the record still describes it
    assert "only run again" in pipeline.report([again], [], tmp_path / "t.xlsx", "fake")
    assert go(table(), fresh=True)[1] == 6
    errors.append("the button is gone")  # the page changed: explore again
    assert go(table())[1] == 6
    code = first.script.read_text()
    (root / ".env.uat").write_text("BASE_URL=https://shop.test:8443\nVALID_EMAIL=user@shop.test\nVALID_PASSWORD=demo\n")
    monkeypatch.setenv("TEST_ENV", "uat")
    errors.append("typed demo\nvalue: \"demo\"")  # another environment: that is no reason to rewrite the script
    other, calls = go(table())
    assert (other.status, other.kept, calls, first.script.read_text()) == ("Failing", True, 0, code)
    assert "passed on shop.test and fails on uat" in other.reasons[0] and '"demo"' not in other.error
    monkeypatch.delenv("TEST_ENV")
    assert go(table(expected="The shop page is opened"))[1] == 6  # the test case changed
    first.script.write_text(first.script.read_text().replace("When Click", "And Click"))
    assert go(table())[0].status == "Edited by a person"


# ---- every part is checked, and the test notices (R-S35 to R-S37) --------------------------------------------

def test_code_finds_the_numbers_and_messages_that_no_check_compares():
    """R-S36"""
    two = Check("text", "/", "getByTestId('count')", "2 items")
    assert unchecked("The cart shows 2 items and the total $50", [two]) == ["$50"]
    assert unchecked("The cart shows 2 items and the total $50", [two, Check("text", "/", "x", "Total: $50.00")]) == []
    assert unchecked('"Saved" and "2 items" are shown', [two]) == ['"Saved"']
    assert unchecked("The total $50 is shown", [Check("visible", "/", "getByTestId('row-50')")]) == ["$50"]  # an ID is no proof
    assert unchecked("The total $50 is shown", [Check("visible", "/", "getByText('Total: $50')")]) == []
    assert unchecked("A quantity of 11 is not accepted", [two]) == []


def test_the_model_is_asked_only_when_several_things_are_named():
    """R-S36"""
    assert names_several("Image, name and price are present") and names_several("The page opens with 5 products")
    assert not names_several('The message "Saved, and closed" is shown') and not names_several("The total $1,000 is shown")


def test_the_models_answer_about_parts_is_read_with_care():
    """R-S36"""
    c = [Check("text", "/", "x", "Red Shirt"), Check("text", "/", "y", "Saved")]
    reply = "- the name | 1\nthe price | NONE\na delivery date tomorrow | NONE\nthe image | 7"
    assert not_covered(reply, "The image, the name and the price are shown", c) == ["the price", "the image"]
    assert not_covered('the message "Saved" is shown | NONE', 'The message "Saved" is shown and the form closes', c) == []
    assert not_covered("All fine!", "The name and the price are shown", c) is None


def test_a_missing_part_is_asked_for_and_the_first_check_is_kept():
    """R-S36: the second part may have been on the page before; it is no proof, only a check."""
    step = ("Click the sign in button", "An error is shown and the heading stays")
    wrong = ("Enter the valid email and a wrong password", "Fields hold the values")
    replies = ["FILL | e3 | {{WRONG_PASSWORD}}", "YES", "CLICK | e4", "YES", "VISIBLE | e9", "VISIBLE | e1", "1 | OK"]
    llm = Model(replies, covers=["An error | 1\nthe heading stays | NONE", "An error | 1\nthe heading stays | 2"])
    run = Explorer(llm, FakeBrowser(), SITE, DATA).run(case(wrong, step))
    assert run.outcome == "ready" and not run.doubts and run.steps[1].missing == []
    assert [c.proves for c in run.steps[1].checks] == [True, False]
    assert "the heading stays" in llm.calls[5]["user"]


def test_a_part_nobody_can_find_is_asked_and_written_into_the_script(tmp_path):
    """R-S35, R-S36"""
    step = ("Click the sign in button", "The shop home page is opened and a greeting is shown")
    llm = Model([FILLS, "YES", "CLICK | e4", "YES", "URL | /shop.php", "UNCLEAR | no greeting", "1 | OK"],
                covers=["home page is opened | 1\na greeting | NONE"])
    run = Explorer(llm, FakeBrowser(), SITE, DATA).run(case(ENTER, step))
    assert run.outcome == "ready" and run.steps[1].missing == ["a greeting"] and [c.kind for c in run.steps[1].checks] == ["url"]
    assert "not: a greeting" in run.doubts[0].text
    (tmp_path / "pages").mkdir()
    assert "# NOT CHECKED (see Open items): a greeting" in script(run, Pages(tmp_path, SITE))
    assert pipeline.confidence(run, [], "Incomplete")[0] <= 80


def test_the_action_taken_out_is_the_last_one_that_does_something():
    """R-S37"""
    def last(*actions, start="/"):
        return key_action(CaseRun(None, [StepRun(CaseStep(1, "a", "e"), list(actions))]), start)
    go, home, click = Action("open", "/", value="/cart.php"), Action("open", "/", value="/"), Action("click", "/", "x")
    assert last(click, go) is click and last(home, go) is go and last(home) is None and last() is None


def project(tmp_path, monkeypatch, run_script):
    root = tmp_path / "automation"
    (root / "data").mkdir(parents=True)
    (root / "pages").mkdir()
    (root / ".env").write_text("BASE_URL=https://shop.test\nVALID_EMAIL=user@shop.test\nVALID_PASSWORD=demo\n")
    (root / "conventions.json").write_text(json.dumps(SITE.conventions))
    (root / "data" / "test-data.json").write_text(json.dumps({n: {"env": n} for n in ("VALID_EMAIL", "VALID_PASSWORD")}))
    for name in ("TRACES", "ORIGINALS"):
        monkeypatch.setattr(pipeline, name, tmp_path / name)
    monkeypatch.setattr(pipeline, "type_check", lambda root: "")
    monkeypatch.setattr(pipeline, "run_script", run_script)
    return root


def generate_one(tmp_path, root, llm, *steps):
    x = excel(tmp_path / "t.xlsx", [("TC-1" if n == 1 else None, n, *s, "Yes" if n == 1 else None) for n, s in enumerate(steps, 1)])
    wb = load_workbook(x)
    for r in range(2, len(steps) + 2):
        wb.active.cell(r, 4, "Sign-in and session")
    wb.save(x)
    results, *_ = pipeline.generate(x, llm, root=root, say=lambda _: None, browser_factory=FakeBrowser, need_pass=False)
    return results[0]


@pytest.mark.parametrize("without, status, says", [
    ("Error: expect(page).toHaveURL failed", "Passing", ""),
    ("", "Incomplete", "still passes without its last action"),
    ("Error: page.goto: net::ERR_INTERNET_DISCONNECTED\nawait expect(page)", "Incomplete", "run generate again")])
def test_a_script_that_does_not_miss_its_last_action_is_incomplete(tmp_path, monkeypatch, without, status, says):
    """R-S37"""
    copies = []

    def run_script(script, case_id, root, times=2, extra=None):
        if times == 2:
            return ""
        copies.append((script, script.read_text() + extra.read_text()))
        return without
    root = project(tmp_path, monkeypatch, run_script)
    r = generate_one(tmp_path, root, Model([FILLS, "YES", "CLICK | e4", "YES", "URL | /shop.php", "1 | OK"]), ENTER, CLICK)
    assert r.status == status and says in " ".join(r.reasons) and bool(r.doubts) == (without == "")
    [(copy, text)] = copies
    assert ".click()" not in text and ".click()" in script_text(r.script, "TC-1") and copy != r.script and not copy.exists()
    assert pr_ready({"case": "TC-1", "status": r.status, "script": r.script.relative_to(root).as_posix(), "script_hash": r.script_hash}, root) == (
        "" if status == "Passing" else "Incomplete")


def test_a_case_without_a_reviewed_pass_never_reaches_the_browser(tmp_path, monkeypatch):
    """R-S40"""
    monkeypatch.setattr(pipeline, "TRACES", tmp_path / "traces")
    monkeypatch.setattr(pipeline, "ORIGINALS", tmp_path / "runs")
    monkeypatch.setattr(pipeline.Site, "load", classmethod(lambda cls, root: SITE))
    monkeypatch.setattr(pipeline.TestData, "load", classmethod(lambda cls, root: DATA))

    def no_browser(*_):
        raise AssertionError("the browser was opened")
    x = excel(tmp_path / "t.xlsx", [("TC-1", 1, *ENTER, "Yes")])
    [r], *_ = pipeline.generate(x, Model([]), root=tmp_path, say=lambda _: None, browser_factory=no_browser)
    assert r.status == "Not executed" and "no execution result" in r.reasons[0] and not r.doubts
    assert not (tmp_path / "runs" / "runs.jsonl").exists()  # an older record of a passing script stays the last one


def test_a_step_without_a_check_makes_the_script_incomplete(tmp_path, monkeypatch):
    """R-S35: it used to be Passing, with a comment in the script."""
    root = project(tmp_path, monkeypatch, lambda script, case_id, root, times=2, extra=None: "" if times == 2 else "expect(page) failed")
    llm = Model([FILLS, "YES", "UNCLEAR | what does ready mean?", "CLICK | e4", "YES", "URL | /shop.php", "1 | OK"])
    r = generate_one(tmp_path, root, llm, (ENTER[0], "The form is ready"), CLICK)
    assert r.status == "Incomplete" and r.script.exists() and "NOT CHECKED" in r.script.read_text()
    assert "What exactly should the page show?" in r.doubts[0].text


# ---- the model behind it (more in test_providers.py) ---------------------------------------------------------

def test_agent_3_gets_a_larger_window(monkeypatch):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "SCRIPT_LLM_PROVIDER", "SCRIPT_LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert make_client().settings.num_ctx >= 16_384


def test_a_used_up_budget_stops_the_run_and_keeps_what_is_done(tmp_path, monkeypatch):
    root = tmp_path / "automation"
    (root / "data").mkdir(parents=True)
    (root / ".env").write_text("BASE_URL=https://shop.test\nVALID_EMAIL=user@shop.test\nVALID_PASSWORD=demo\n")
    (root / "conventions.json").write_text(json.dumps(SITE.conventions))
    (root / "data" / "test-data.json").write_text(json.dumps({n: {"env": n} for n in ("VALID_EMAIL", "VALID_PASSWORD")}))
    monkeypatch.setattr(pipeline, "TRACES", tmp_path / "traces")
    monkeypatch.setattr(pipeline, "ORIGINALS", tmp_path / "originals")

    class Empty:
        def chat(self, *_, **__): raise RunStopped("limit")
    x = excel(tmp_path / "t.xlsx", [("TC-1", 1, *ENTER, "Yes"), ("TC-2", 1, *ENTER, "Yes")])
    wb = load_workbook(x)
    for r in (2, 3):
        wb.active.cell(r, 4, "Sign-in and session")
    wb.save(x)
    results, warnings, _ = pipeline.generate(x, Empty(), root=root, say=lambda _: None, browser_factory=FakeBrowser, need_pass=False)
    assert [r.status for r in results] == ["Not run"] and "Not started: TC-2" in warnings[-1]


def test_a_badge_that_changes_from_0_to_1_is_a_proof():
    """The snapshot writes a bare number as "1"; the quotes are not on the page (found by the execution eval)."""
    class Badge(FakeBrowser):
        def click(self, ref):
            self.lines = ['- button "Add to Cart" [ref=e5]', '- generic [ref=e1]: "1"']
            return "getByText('Add to Cart')"
        def inspect(self, ref):
            return "getByTestId('badge')", {"text": "1", "value": "", "visible": True}
    b = Badge()
    b.lines = ['- button "Add to Cart" [ref=e5]', '- generic [ref=e1]: "0"']
    b.snapshot = lambda: Snapshot.parse(page("/", *b.lines))
    run = Explorer(Model(["CLICK | e5", "YES", 'TEXT | e1 | "1"', "1 | OK"]), b, SITE, DATA).run(case(("Click the Add to Cart button", "The cart badge shows 1")))
    check = run.steps[0].checks[0]
    assert run.outcome == "ready" and check.value == "1" and check.exact and check.proves


def test_a_known_page_is_opened_without_asking_the_model():
    """R-S42: gemma was stuck on "Go to the orders page" in 4 of 18 cases"""
    run, _, llm = explore(case(("Go to the cart page", "The heading is shown")), ["VISIBLE | e1", "1 | OK"])
    assert [(a.kind, a.value) for a in run.steps[0].actions] == [("open", "/cart.php")] and "QUESTION CHECK" in llm.calls[0]["user"]
