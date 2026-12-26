# Scope: Test Script Agent (Flagship #2, part 2: Agent 4; built as "Agent 3")

Written 2026-12-25 from the owner's answers. Design framework: `Design_System.md`.

## Layer 1: scope
| Question | Answer |
|---|---|
| Who is the user, and what is their problem? | A tester with approved manual test cases. Turning each one into an automated test by hand is slow. |
| Which outcome improves? | A marked test case becomes a running, review-ready Cucumber scenario in minutes. |
| Which part of the work does the AI handle? | Mapping each step to a page element, choosing what proves the expected result, and a second look at those checks. Code does the rest. |
| How much may it do on its own? | Run the case on the demo shop and write files in `automation/`. When asked, it opens a draft PR on its own branch. It never commits to main, merges or emails. |

## Assumptions
- **S1. Input:** Agent 2's Excel. `Yes` in the **Automation** column on a test case's first row marks the whole case, all its steps (owner). `Yes` on a later row alone does not count.
- **S2. Approval:** `Automation = Yes` is enough; `Review = Accepted` is not needed. Open clarifications are shown in the report (owner).
- **S3. Output:** since 2026-12-26 BDD with Cucumber.js, TypeScript and Playwright in `automation/`: one feature file per module, one scenario per test case, step definitions per module, page classes, `getByTestId` first (owner). Before that: plain Playwright tests.
- **S4. Doubts:** go to the Excel **Open items** sheet, type `automation`, raised for the Tester. No email (owner). An Answer there is used on the next run.
- **S5. Model:** gemma4:e4b by default. A client may use Claude or OpenAI instead (owner). Same pipeline and same rules for all three; only the model behind it changes. Since 2026-12-25 this holds for all agents (`rag_assistant/providers.py`).
- **S6. App:** a public demo shop, UI only. It shows a "Checking your browser" page for a few seconds. The agent waits for it and does nothing to get around it.
- **S7. Test data:** login details come from `automation/.env`. The model sees names such as `{{VALID_PASSWORD}}`, never the values.
- **S8. Model limit (measured 2026-12-25):** as a free tool-calling agent gemma4 failed at the first form fill in 2 of 2 tries. Writing one plain line per action, it got every action right on 2 test cases. So code owns the loop.
- **S9. Worst harm:** a script that passes while the feature is broken. gemma's first checks had this fault (after login it checked an address that is the same when login fails). Rules R-S05 to R-S07 are the first answer. The eval then found scripts that checked what the page shows instead of what the test case expects; R-S32 and R-S34 are the answer to that.

- **S10. Pull request (2026-12-25):** the repository is public, so only scripts that passed go in, and a login detail in any file or in the text stops it. The preview is the default.
- **S11. Learning:** the model writes no TypeScript, so a corrected script cannot be shown to it as it is. Code turns the changed step back into lines such as `URL | /cart.php`. A change with no such line is listed in the weekly report, not learned.
- **S12. Speed (measured 2026-12-25):** two thirds of a run was gemma reading page text (about 450 tokens a second) and a sixth was fixed waiting. Ollama reuses a prompt only when it is the exact beginning of the new one, so the questions about a page are one growing conversation. Claude and OpenAI cache the same way.

## Layer 2: architecture (KARC)
```
Excel (Automation = Yes) -> completeness check -> run the case through Playwright MCP -> write script
   -> self-review -> type check + run twice -> run once without the last action (must fail)
   -> report + Open items      -> draft PR (when asked)
person reviews -> tag -> original + correction stored -> example library (every 50 tags) -> back into the questions
```
- **Know:** the marked test cases, the tester's answers, the live page snapshot, `automation/CONVENTIONS.md`. (S1, S4)
- **Act:** snapshot, open, click, type, select, press key, read one element. Nothing else of MCP's 25 tools, and only on the shop's own site: a move to another site is blocked before the request is sent. (S6)
- **Act on GitHub:** one draft PR, on a new branch, only on the command `pr --open` or `generate --pr`. The token needs this one repository only. (S10)
- **Remember (examples):** a person's corrections, translated into the model's own answer lines; at most 3 similar ones per question. (S11)
- **Remember:** page classes and step definitions grow run by run. Each scenario carries a hash of itself and its step definitions, so a script a person edited is never overwritten. (S3)
- **Coordinate:** one fixed LangGraph graph (owner decision, 2026-12-25; first built in plain Python). The model never chooses the next node. Limits: 15 steps, 2 retries per question, 10 minutes per case. An unchanged test case skips the model (`rerun`). (S8, S12)

## Layer 3: observe
- One JSONL trace per run (`data/traces/script-*.jsonl`): every prompt's size, reply, action, check, rejection and time. Secrets are masked.
- Checks per component:

| Component | What can go wrong | Check |
|---|---|---|
| Step mapping (LLM) | Wrong element, stuck | MCP error or STUCK, retries per step |
| Check choice (LLM) | Proves nothing | Code: true on the page now, and not true before the action |
| Self-review (LLM) | Misses a weak check | Tester's review of the script |
| Writer (code) | Broken TypeScript | `tsc`, then the script is run twice |
| Parts of an expected result (code, LLM) | A part has no check | `evals/check_match_eval.py`, second part |
| Whole script | Green although the feature does nothing | Proof run without the last action (R-S37) |
| Page text | The page gives the agent orders | `evals/page_injection_eval.py` |
| Whole agent | Script not usable | Accepted / minor edit / rewrite by the tester (`review`) |
| Example library | Teaches nothing, or something wrong | A correction must pass twice before it is stored; acceptance rate before and after a refresh |
| Weekly suggestions (LLM) | Invented | Code drops a type or test case that is not in the data; a person decides |

## Layer 4: production
- **Now:** limits, retries, login details outside the code, trace, backup of the Excel before it is changed.
- **Left out on purpose:** CI, several browsers, parallel generation, API tests (the requirements describe no API).

## Layer 5: optimize (only when earned)
Stronger model per hard case. It needs feedback data first.

## Build order
1. Excel to running script, report and Open items. **(built)**
2. Reviewer tags (accepted, minor edit, rewrite) and stored corrections. **(built)**
3. Draft PR with PyGithub, on the owner's go-ahead. **(built; not yet opened for real, no token was available)**
4. Weekly report and example library. **(built; no real reviews yet, so no effect measured)**

## Success measures
- Every script comes from a case marked `Yes`; none from any other.
- 0 passwords in scripts, page objects, traces or prompts.
- Every script has a check that was not already true before the last action.
- A doubt always produces an Open item, never a guessed check.
