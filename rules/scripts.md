# Script rules (Agent 3: how to turn a test case into a Playwright script)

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
- **R-S10** [code] A script a person has edited is never overwritten unless asked with --force.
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
