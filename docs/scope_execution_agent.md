# Scope: Functional Execution Agent (Agent 3)

Written 2026-12-26, agreed by the owner on 2026-12-27. All build steps are built. Design framework: `Design_System.md`. Rules: `rules/execution.md`.

## Where it sits (owner)
```
Agent 1  Requirement analysis   -> person approves
Agent 2  Test cases             -> person marks Functional_Execution = Yes
Agent 3  Functional execution   -> Pass / Fail / Pending + screenshots -> person reviews
Agent 4  Automation scripts     -> only for passed cases marked Automation = Yes
         Regression run         -> run the scripts again in later cycles
```
The script agent was built as "Agent 3" and is now Agent 4. Its folder, `src/script_agent/`, keeps its name.

## Layer 1: scope
| Question | Answer |
|---|---|
| Who is the user, and what is their problem? | A tester whose client wants the test cases executed, with evidence. Today that is manual. |
| Which outcome improves? | A marked test case gets a result, a date and screenshots without anyone clicking through it. |
| Which part of the work does the AI handle? | Matching each step to a page element, choosing what on the page shows the expected result, and comparing the two when the wording is loose. Code does the rest. |
| How much may it do on its own? | Run marked cases on the demo shop and write the results. It never changes a test case, raises a defect or marks a case for automation. |

## Assumptions
- **E1. Input:** the current Excel in `output/`, never a backup in `output/history/`. `Yes` in **Functional_Execution** means the steps are fine to execute (owner).
- **E2. Whole cases only** (owner): a case runs when every step is marked. A partly marked case is not run and is listed in the report, because step 3 means nothing without steps 1 and 2.
- **E3. Browser:** Playwright MCP (owner), with a fresh browser for each case.
- **E4. Evidence:** screenshots in the output folder (owner), one after every step, passes included (owner).
- **E5. Results** (owner): every run is kept in a history file; the Excel shows the latest one.
- **E6. Test data:** login details come from `automation/.env`. The model never sees the values. Screenshots can show the login details (the demo shop prints them on its sign-in page), so they stay in `output/`, which is not in Git.
- **E7. Worst harm:** a Pass for a broken feature. When in doubt the result is Pending, never Pass.
- **E8. Actions on the shop:** the same limits as the script agent: only the shop's own site, and the shop is a public demo.
- **E9. Preconditions:** the agent signs in, and code sets up the other starting points it has a recipe for, such as a product in the cart (`setups` in `automation/conventions.json`). A setup counts only when the page proves it. In the Excel of 2026-12-25, 44 of the 71 test cases name a starting point other than the sign-in; 41 of them can now be set up. The other 3 (FR-07 banners, FR-11 search result, FR-11 applied filter) never get a Fail, only Pass or Pending.

## Result rules
| Result | When |
|---|---|
| Pass | Every step was done, and code confirmed on the page a check for every part of every expected result |
| Fail | Code can see that the page contradicts an expected result (another page, or a quoted message that is missing) and still does after a second look. The case stops there; later steps are "Not run" |
| Pending Result Verification | Everything else: an unclear expected result, an element not found, another number, a precondition that was not set up, or only the model thinks something is wrong. The reason is written down |
| (no result) | The site, the browser or the model did not work. Reported as "Not run"; the Excel is not changed |

The three results are the values of the template's own Status column. A loosely worded result ("An error is shown") needs the model to say whether the text found fits it. The report marks such a Pass, so the reviewer looks there first.

## Layer 2: architecture (KARC)
```
marked cases -> complete? (code) -> per step: choose element (LLM) -> act (code, MCP) -> screenshot
   -> check the expected result (code, LLM for loose wording) -> verdict (code)
   -> Excel + history + report -> person reviews
```
- **Know:** the marked test cases, the live page, `automation/conventions.json`. No document search. (E1)
- **Act:** the setup recipes, by code. Then the script agent's actions (open, click, type, select, press key, read) plus one new one: take a screenshot. (E3, E4, E8)
- **Remember:** the run history only. No learning in the first version. (E5)
- **Coordinate:** one fixed LangGraph graph, as in the other agents. The model never chooses the next node. Limits as in the script agent: 15 steps, 2 retries per question, 10 minutes per case.

**Reuse:** the browser layer (`mcp.py`) and the step runner (`explore.py`) of the script agent. The verdict must be new: the runner looks for a check a script can use, not for a test result.

**Output**
```
output/execution/<run time>/report.md
output/execution/<run time>/TC-FR01-01/step-1.png, step-2.png, ...
data/execution/runs.jsonl          one line per case and run
Excel: Execution Date, Result (what was seen), Status; Defect ID stays for a person
```

## Handover to the script agent
- (owner) A case with `Automation = Yes` but no reviewed Pass is refused, not only warned about. A case tested by hand counts once a person enters its Pass in the Excel.
- A Pass is out of date when the steps or expected results change afterwards.
- (owner) A person marks a result as reviewed in a new template column, **Execution_Review** (Accepted / Changed). `Review` is about the test case, not its result.

## Layer 3: observe
One trace per run: prompts, replies, actions, checks, times. Login details are masked.

| Component | What can go wrong | Check |
|---|---|---|
| Choosing the element (LLM) | Wrong element, stuck | Retries per step; the screenshot |
| Verdict (code, LLM) | False Pass | Answer key with traps: wrong expected results that must not pass |
| Verdict | Too many Pending | Share of Pending per run |
| Excel (code) | Overwrites the team's work | Backup first; refused while Excel has the file open; only the three result columns change, and Execution_Review is emptied for a new result; a result a person entered or marked Changed is kept (R-E11) |
| Whole agent | The tester disagrees | Verdicts a person changed, counted |

## Layer 4: production
- **Now:** limits, backup, masking, one run at a time.
- **Left out on purpose:** parallel runs, several browsers, a schedule or CI, video, defect tickets.

## Layer 5: optimize (only when earned)
Give the steps that worked to the script agent, so it does not explore the page again. First measure how much time that would save.

## Build order (all built)
1. Run marked cases: verdict, screenshots, report, history. The Excel is not touched yet.
2. Write the results into the Excel, and keep them when `update` rebuilds rows whose steps are the same. **(built)**
3. Answer key and eval, with traps.
4. The stop in the script agent (`src/script_agent/passed.py`, R-S40), and the new agent numbers in the docs.
5. A page in the web app (Test execution).
6. Added on 2026-12-27: setting up preconditions (`src/execution_agent/setup.py`, R-E13, R-E14).

## Success measures
- 0 false passes on the answer key.
- Every result has a screenshot for each step that ran, and a reason when it is not a Pass.
- Only marked cases run; no test case text changes.
- First trial (2026-12-27, gemma): TC-FR01-01 and TC-FR01-02 passed in 3 of 3 runs. Six cases that must not pass did not: 3 Fail, 2 Pending, 1 Not run. They are not an answer key yet (build step 3).
- Answer key (39 cases): 0 false passes in every run so far. Full key on the final code (2026-12-27, one run): 55 of 55 right, broken-shop runs included; see [findings.md](findings.md), section 4.
