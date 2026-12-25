# The three agents, in simple words

These agents help a tester go from a requirements document to automated tests. Each one does one job and hands its result to the next. A person checks the result in between.

```
Requirements (Word) -> Agent 1 -> person -> Agent 2 -> person -> Agent 3 -> person
                       what to    checks    how to     checks    browser    checks
                       test                 test it              scripts
```

| Agent | Its job | You get | Code |
|---|---|---|---|
| 1. Requirement analysis | Decides **what** to test | A list of things to test, in a review file | [rag_assistant/](rag_assistant/) |
| 2. Test cases | Decides **how** to test each one | Test cases with steps, in Excel | [testcase_agent/](testcase_agent/) |
| 3. Scripts | Turns chosen test cases into automation | Playwright scripts and a report | [script_agent/](script_agent/) |

The app being tested is a public demo shop. The AI model is gemma4, running on your own computer through Ollama.

## One example, all the way through

Requirement **FR-01** is about signing in.

1. **Agent 1** lists what to test. One line is: *a user with an invalid password shows an error*. It also reports a gap: the document does not say what the error message is.
2. **A person** reads the list and approves it.
3. **Agent 2** writes test case `TC-FR01-02`: enter a valid email, enter a wrong password, click sign in, check that the user stays on the sign-in page.
4. **A person** checks the test case and marks it for automation.
5. **Agent 3** does those steps in a real browser, sees the message "Invalid email or password!", and writes [this script](../automation/tests/sign-in-and-session/tc-fr01-02.spec.ts).
6. **A person** reviews the script before it is used.

## Agent 1: requirement analysis

**Reads:** the requirements document and any change requests.

**What it does:**
- Finds the requirement and everything linked to it, such as known gaps and open questions.
- Lists the conditions to test, both normal use and wrong input.
- Points out what is missing, unclear or contradictory.
- Marks a condition as blocked when it depends on a question nobody has answered.

**Writes:** `data/review/analysis_review.md`.

**Your part:** correct the list, answer the questions, and change `reviewed: no` to `reviewed: yes`. Agent 2 skips anything you have not approved.

The same folder also holds the question-and-answer assistant. Ask it about the document, and it answers with the requirement ID it used.

## Agent 2: test cases

**Reads:** the conditions you approved.

**What it does:**
- Writes one test case per condition, with steps and expected results.
- Labels where each step came from: the document, a person's answer, a reviewer or an assumption.
- Checks its own steps against the requirement and flags the doubtful ones.
- Writes no steps for a blocked condition.

**Writes:** two files in `output/`: an Excel with the test cases and open items, and a coverage report showing what is tested and what is not.

**Your part:** review the test cases and answer the open items in the Excel. One command then updates the affected test cases in the same file.

## Agent 3: Playwright scripts

**Reads:** the test cases you marked `Yes` in the **Automation** column.

**What it does:**
- Opens the shop in a real browser and carries out each step.
- Chooses a check that proves the step worked. A check that was already true before the action is rejected.
- Writes a TypeScript script, then runs it twice.
- Reports a possible defect when the shop does not do what the test case expects. It does not change the test to make it pass.

**Writes:** scripts in `automation/tests/` and a report in `output/`.

**Your part:** read the report and the scripts. The agent never commits code, and it does not overwrite a script you have edited unless you tell it to.

So far it has been tried on two sign-in test cases, and both scripts pass. Cart, search and product test cases have not been tried yet.

## Rules all three follow

- **Do not guess.** A doubt becomes a question for a person.
- **A person approves each stage.** The agents do not approve their own work.
- **Code controls the order.** The AI writes and judges text; ordinary code decides what happens next and limits retries.
- **Keep a record.** Each run is logged, so you can see how a result came about.

The AI can still be wrong, which is why the reviews matter.

## Try it

After the [one-time setup](../docs/agent_flows.md#set-up-once), run these from the project folder:

```bash
# Agent 1: analyse one requirement, then review data/review/analysis_review.md
uv run python -m rag_assistant.review analyze "FR-01"

# Agent 2: write its test cases, then review the Excel in output/
uv run python -m testcase_agent generate "FR-01"

# Agent 3: write scripts for the test cases marked Yes in the newest Excel
uv run python -m script_agent generate

# Not sure what comes next?
uv run python -m testcase_agent next
```

Agent 1 needs the document loaded first, and Agent 3 needs its own setup. Both are in the step-by-step guide.

## Read more

- [Step-by-step guide](../docs/agent_flows.md): every command and what to do when something changes
- [Rules](../rules/README.md): the rules the agents follow
- [Main README](../README.md): design, test results and known limits
