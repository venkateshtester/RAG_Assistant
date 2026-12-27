# Features: what the agents do, and what you do

This project turns a requirements document into reviewed test cases, executed tests, automated scripts and retests of fixed bugs. Five agents do the work in order. A person decides after each one.

This page is the overview. Every option and special case is in the [step-by-step guide](agent_flows.md).

```
Requirements    Agent 1       Agent 2       Agent 3        Agent 4         Agent 5
(Word file) --> what to   --> test      --> run them   --> Cucumber    --> retest after
                test          cases         in a browser   scripts         bug fixes
                   |             |              |              |               |
                YOU approve   YOU review    YOU accept     YOU review      YOU close or
                              and answer    the results    the scripts     reopen the bug
```

| Part | It does | You do | You get |
|---|---|---|---|
| Assistant | Answers questions about the document, with the requirement ID | Ask | A cited answer, or "outside the knowledge base" |
| Agent 1: analysis | Lists what to test, and the gaps and open questions | Correct and approve | `data/review/analysis_review.md` |
| Agent 2: test cases | Writes one test case per approved condition | Review, answer the open items | `output/testcases-<stamp>.xlsx` and a coverage report |
| Agent 3: execution | Runs the test cases you marked, with a screenshot of each step | Accept or change each result | Results in the Excel, and `output/execution/<run time>/report.md` |
| Agent 4: scripts | Writes Cucumber + Playwright scripts for test cases that passed | Read and tag the scripts | `automation/features/` and `output/scripts-<stamp>.md` |
| Agent 5: retest | Chooses and runs the test cases that fixed bugs affect | Decide on the wider ones, close or reopen bugs | `output/retest-<stamp>.xlsx` |

---

## Before you start (once)

You need macOS or Linux, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com), and Node.js for Agents 3 and 4. Run everything from the project folder.

```bash
uv sync
ollama pull gemma4:e4b
(cd automation && npm install && npm run browsers && cp -n .env.example .env)
```

**You:** write the test login into `automation/.env`. Ollama must be running whenever an agent works.

**More than one environment (DEV, SIT, UAT)?** Make one file per environment and fill in its address and login:
```bash
cp -n automation/.env.example automation/.env.uat        # the same for .env.sit and .env.dev
```
Then add `--env uat` to a command of Agent 3, 4 or 5, or choose the environment on the web page. [All the details](agent_flows.md#dev-sit-and-uat-agents-3-4-and-5).

Load the documents. Do this again only when a document is new or has changed:
```bash
uv run python -m rag_assistant.index docs/Shop_demo_app_software_requirements.docx
uv run python -m rag_assistant.index docs/CR_demo_shop_changes.docx        # change requests, if you have any
```

**Screenshots in the document** are read too, about 10 seconds per picture. Name the requirement in the caption (`Figure 1: Cart page (FR-24)`), then check the text in `data/screenshots/screenshots.md`. [How it works](agent_flows.md#screenshots-in-the-document).

**Prefer a web page?** It has the main steps of Agents 1 to 4 and the assistant:
```bash
uv run python -m workbench        # then open http://127.0.0.1:8080
```

**Not sure what comes next?** This shows what each requirement is waiting for:
```bash
uv run python -m testcase_agent next
```

In the commands below, replace `<stamp>` with the date and time in your file name.

---

## Assistant: ask the document

```bash
uv run python -W ignore -m rag_assistant.cli "What does FR-24 say?"
```
- Every answer names the requirement it comes from.
- It says when something is undecided or only proposed, and refuses questions the document does not cover.
- Without a question, the command opens a chat where you can rate the answers.

---

## Agent 1: decide what to test

It reads a requirement with its linked rows, screenshots and change requests, and lists the conditions to test. It never settles an open question itself: it asks you.

```bash
uv run python -m rag_assistant.review analyze "FR-24 FR-06"      # or a section, or: all
```

**You**, in `data/review/analysis_review.md`:
1. Correct, delete or add condition lines.
2. Write your reply after `answer:` under each GAP, CONFLICT, IDEA, QUESTION, MISSING or SCREENSHOT item.
3. Change `reviewed: no` to `reviewed: yes`. Without it, Agent 2 writes nothing for that requirement.

```bash
uv run python -m rag_assistant.review status
```

---

## Agent 2: write the test cases

It writes steps and expected results for each approved condition. Whatever it cannot know goes to the **Open items** sheet.

```bash
uv run python -m testcase_agent generate "FR-24 FR-06"           # or: all
```

**You**, in `output/testcases-<stamp>.xlsx`:
1. Sheet **Test cases:** set **Review** to Accepted, Edited, Rejected or Unnecessary.
2. Sheet **Open items:** write the **Answer** and set **Status** to Resolved.
3. Save and close the file, then apply your answers:

```bash
uv run python -W ignore -m testcase_agent update output/testcases-<stamp>.xlsx --author "Your name" --role PO
```
This updates the same Excel and keeps a backup in `output/history/`. The role is PO, Developer or Tester.

---

## Agent 3: run the test cases

It opens the shop in a browser, does each step and compares what it sees with the expected result. It can also download an Excel or CSV file and compare it with the table on the page.

**You:** write `Yes` in **Functional_Execution** on **every step** of a test case. Save and close the Excel.

```bash
uv run python -m execution_agent check output/testcases-<stamp>.xlsx       # is it ready?
uv run python -m execution_agent run output/testcases-<stamp>.xlsx         # add --headed to watch
```

| Result | Meaning |
|---|---|
| Pass | Every step was checked and agrees |
| Fail | The page clearly shows something else |
| Pending Result Verification | The agent is not sure. You decide |
| Not run | The site, browser or model did not work, a step is not marked, or an expected result is too vague to check |

**You:** look at the screenshots in the report, then choose `Accepted` in **Execution_Review**. If you disagree, correct the Status and choose `Changed`.

---

## Agent 4: write the automation scripts

It only takes a test case with a Pass that a person has reviewed. It writes a Cucumber scenario with its step definitions, runs it twice, and then proves that the script fails when its last action is removed.

**You:** write `Yes` in **Automation** on the **first row** of the test case. Save and close the Excel.

```bash
uv run python -m script_agent check output/testcases-<stamp>.xlsx
uv run python -m script_agent generate output/testcases-<stamp>.xlsx
```

**You:** read `output/scripts-<stamp>.md` and the scenarios in `automation/features/`, then tag each script:
```bash
uv run python -m script_agent review TC-FR01-01 accepted         # or: minor-edit, rewrite
```

Run the scripts yourself at any time:
```bash
(cd automation && npm test)
```

Send the passing scripts to GitHub as a draft pull request. This needs a `GITHUB_TOKEN` in `automation/.env`:
```bash
uv run python -m script_agent pr                                            # preview, sends nothing
uv run --env-file automation/.env python -m script_agent pr --open          # opens the draft
```

---

## Agent 5: retest fixed bugs

It reads the client's list of fixed bugs, finds the test cases they affect and runs them. It uses a passing script when there is one, otherwise Agent 3.

**You:** save the list as `.xlsx`, `.csv`, `.docx`, `.txt` or `.md`. Each bug needs an ID and a description. A test case or requirement ID per bug makes the choice exact. An invented example is in `testdata/fixed_bugs_sample.csv`.

```bash
uv run python -W ignore -m retest_agent select <bug list>        # only choose, run nothing
uv run python -W ignore -m retest_agent run <bug list>           # choose, and run the direct and linked test cases
```

**You:** in `output/retest-<stamp>.xlsx`, set **Run?** to Yes or No for the test cases of the same module. Save, close, and run what is left:
```bash
uv run python -W ignore -m retest_agent run output/retest-<stamp>.xlsx
```

| Result per bug | You do |
|---|---|
| Retest passed | Look at the evidence, then close the bug |
| Still failing | Reopen the bug |
| Not proven | Read the column **Why** |

---

## What the agents never do

- **Guess.** An unclear value becomes a question for a person.
- **Approve their own work,** or replace a result you typed or changed.
- **Close a bug.**
- **Follow instructions hidden in a document or web page.** Such text is treated as data.
- **Send data to a cloud model** unless you switch it on ([Claude or OpenAI](agent_flows.md#using-claude-or-openai-optional-all-agents)).

---

## How well they work

Measured with the local model gemma4:e4b on one document and one demo shop. The samples are small, and some of these cases were used to improve the agents, so new cases may do worse.

| Part | Result |
|---|---|
| Assistant | The right requirement was found for 88% of 46 questions; 4 of 4 out-of-scope questions refused |
| Agent 1 | 93% of the acceptance criteria covered. It lists too many conditions |
| Screenshots | All texts found on 7 invented screens, none made up, 99% with the right label. Not tried on a client's document |
| Agent 3 | 55 of 55 right, no wrong Pass |
| Agent 4 | 18 of 18 right, no wrong Pass. A person has not checked its answer key yet |
| Agent 5 | Tried on 4 invented bugs only |

Details and lessons: [findings.md](findings.md).

**Limits today**
- Requirements must be Word tables with IDs such as FR-01. PDFs and tickets are not read.
- Downloaded files were tried on a small practice site, not yet on a client's application.
- The web page has no login and no page for Agent 5.
- Claude and OpenAI have not been tried with a real key.

---

## Optional extras

| You want to | Command |
|---|---|
| Tell the agents something the document does not say | `uv run python -m rag_assistant.notes add --ids FR-24 --author "Your name" --role PO --type clarification --text "..."` |
| Use real records from a MySQL test database | [Set it up](agent_flows.md#test-data-from-mysql-optional-agents-1-and-2) |
| See the unanswered questions and ratings | `uv run python -m rag_assistant.report` |
| See the weekly script report | `uv run python -m script_agent report` |
| Run the unit tests | `uv run pytest -q` |
| See which quality checks (evals) are due | `uv run python -W ignore -m rag_assistant.eval_advisor` |
| Add your team's test rules | [rules/README.md](../rules/README.md) |
| Free the memory when you are done | `ollama stop gemma4:e4b` |
