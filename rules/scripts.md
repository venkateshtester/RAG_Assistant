# Script rules (Agent 4: how to turn a test case into a Cucumber scenario with Playwright step definitions)

## Enforced by code
- **R-S01** [code] Only a test case with Automation = Yes on its first row is automated; that Yes covers all its steps.
- **R-S02** [code] A step without an action or expected result, or with an expected result that names nothing to look for ("works", "as expected"), is not automated: an Open item asks the Tester first. An answer there releases it.
- **R-S03** [code] The browser stays on the application's own site; a step that leaves it stops the test case.
- **R-S04** [code] Login details never reach the model, a script or a log: the model sees names such as {{VALID_PASSWORD}}, scripts read them from the environment.
- **R-S05** [code] A check must be true on the page after the step, read from the page itself, never taken from the model's word.
- **R-S06** [code] A check after an action must not already have been true before it; otherwise it proves nothing and is rejected.
- **R-S07** [code] A test case whose last action has no accepted check gets no script, only an Open item.
- **R-S08** [code] When the app does not show the expected result, no script is written to fit the app: it is reported as a possible defect for a person to decide.
- **R-S09** [code] Locators come from Playwright MCP for an element that was really on the page; the model never writes a locator or code.
- **R-S10** [code] A script a person has edited is never overwritten unless asked with --force. The script is the scenario and the step definitions it uses; an edit in either counts.
- **R-S11** [code] Every script is type-checked and run twice; a failing script is reported as failing and is never changed to pass.
- **R-S12** [code] A value typed by the script that is neither in the test case nor in the test data list is reported as chosen by the agent.

## Sent to the LLM
- **R-S13** [prompt] Do only the step you are given, never a later one.
- **R-S14** [prompt] Choose the check that would fail if the feature were broken: a message, a new address or a new value, not something that is always on the page.
- **R-S15** [prompt] When you are not sure, say STUCK or UNCLEAR with the reason; a person will answer.
- **R-S16** [prompt+code] Before anything is clicked or typed, a second question asks whether the planned actions do exactly this step with the right element, and nothing of a later step; a NO stops the action.
- **R-S17** [code] When the expected result is about a page and the address changed, the new address is checked as well as what the model chose.
- **R-S18** [code] A deliberately wrong value (wrong password, unknown email) is used only when the step asks for one.
- **R-S19** [code] When a step quotes a name, the element that is clicked must share a word with it.
- **R-S20** [code] A test case starts with a signed-in user unless its precondition says otherwise or its area is listed under signed_out_areas in automation/conventions.json.
- **R-S21** [code] The agent opens a page by address only from the site map in automation/conventions.json, and only when the step or the Tester's answer says to go to a page; a missing start page is asked, not guessed.
- **R-S22** [code] A step that only looks ("Verify ...", "Locate ...") never clicks or types anything.
- **R-S29** [code] When a step only types and expects only that the field accepts it, code reads the field itself; the model is not asked. An expected result that names a number, a text, an error or a page always goes to the model.
- **R-S30** [code] A test case that has not changed since its script passed is not written again: the script is run twice, and only a failure starts a new exploration (--fresh writes it anyway).
- **R-S31** [code] A step that does something (click, select, enter, ...) is never passed over as "nothing to do": the agent acts, or the Tester is asked.
- **R-S32** [prompt+code] A check must agree with the expected result of the test case, not only with the page. Code compares quoted messages, named pages (page_words in automation/conventions.json) and numbers; for the rest a separate question asks SAME or DIFFERENT. A quoted message or named page that is not there is a possible defect; any other disagreement is asked.
- **R-S33** [code] A checkbox that lies under its own label is ticked by clicking that label, as a person does.
- **R-S34** [code] When an element's text changed and the new text is a part of the old one ("25 products" became "5 products"), the script checks the whole text, not a part of it.
- **R-S35** [code] A script with a step that is not fully checked is Incomplete, not Passing: it is kept, its question is in Open items, and it stays out of the pull request.
- **R-S36** [prompt+code] Every separate thing an expected result names needs its own check. Code finds quoted messages and numbers; for a list or an "and" the model says which check proves which thing. What stays unchecked is asked.
- **R-S37** [code] A newly written script is run once more with its last action taken out. When it still passes, it would not notice a broken feature: it is Incomplete, and the Tester is asked.
- **R-S38** [code] When a link, a form or a pop-up leads to another site, the agent's browser stops it before the request is sent. Pictures, styles and scripts of other sites still load, because the shop needs them.

- **R-S39** [code] Every module is one feature file and every test case one scenario in it; the code is in the module's step definitions. The same words with the same code share one definition; with other code the new step gets the test case and step number behind it, so an existing step never changes its meaning.

## Pull request, reviews and learning
- **R-S23** [code] A pull request holds only scripts that passed and have not changed since, with the page classes, step definitions and test data they need; everything else is listed as not included. Scenarios that did not pass stay out of the module's feature file, with the step definitions only they use, and a scenario that is already on GitHub never loses its steps.
- **R-S24** [code] A pull request is opened only when a person asks for it, always as a draft, on a new branch, one at a time; the agent never commits to the main branch and never merges.
- **R-S25** [code] A login detail in any file or in the text stops the pull request, and stops a correction from being stored.
- **R-S26** [code] A tag must match the file: accepted means unchanged, minor-edit means changed; a corrected script must pass twice before it is stored.
- **R-S27** [code] Examples come only from corrections made by a person; the library is rebuilt every 50 tags, and at most 3 similar examples go into one question.
- **R-S28** [code] Every number in the weekly report is counted by code; a suggestion of the model about a test type or test case that is not in the data is dropped.
- **R-S40** [code] Only a test case with a reviewed Pass is automated: a Pass of the execution agent marked Accepted (or Changed to Pass) in Execution_Review whose steps have not changed since, or a Pass a person entered. Any other case is refused before a browser opens.
- **R-S41** [code] A step about a downloaded file follows `files.md`, in the agent's exploration and in the script: the script calls the same comparison code. A doubt in the comparison fails the script too, with the words "a person must look".
- **R-S42** [code] When a whole step says to go to one page the site map knows, code opens it without asking the model.
- **R-S43** [code] A script that passed on one environment and fails on another is reported as Failing and is not rewritten: the feature or its data may differ there. Only `--fresh` writes it anew.
