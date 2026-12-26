# Agent flows: what to run, step by step

Run every command from the project folder. Example IDs: `FR-24`, `FR-06`. Replace `<stamp>` with the date in your file name.

```
Word file -> Agent 1 -> YOU review -> Agent 2 -> YOU review -> Agent 3 -> YOU review
             what to    review file   test       Excel         Playwright  script
             test                     cases                    scripts     and report
```

| Agent | Input | Output |
|---|---|---|
| 1. Requirement analysis | Word file in `docs/` | `data/review/analysis_review.md` |
| 2. Test cases | Approved requirements | `output/testcases-<stamp>.xlsx` and `output/coverage-<stamp>.xlsx` |
| 3. Scripts | Excel rows with Automation = `Yes` | `automation/tests/` and `output/scripts-<stamp>.md` |

**Not sure where you are?** This lists what each requirement needs next:
```bash
uv run python -m testcase_agent next
```

## Set up once

You need [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) and, for Agent 3, Node.js.

```bash
uv sync
ollama pull gemma4:e4b
```
Ollama must be running whenever an agent runs.

---

## Using Claude or OpenAI (optional, all agents)

Nothing to do for local gemma. With a client's key:
```bash
uv sync --extra cloud
cp .env.example .env
```
Fill in `.env` (git-ignored):

| Claude | OpenAI |
|---|---|
| `LLM_PROVIDER=anthropic` | `LLM_PROVIDER=openai` |
| `ANTHROPIC_API_KEY=...` | `OPENAI_API_KEY=...` |
| | `LLM_MODEL=gpt-6.2-sol` (or another model) |
| `LLM_ALLOW_CLOUD=yes` | `LLM_ALLOW_CLOUD=yes` |

Set `LLM_ALLOW_CLOUD=yes` only when the client agrees that requirements, test cases and page text go to the provider. Then add `--env-file .env` to any command below:
```bash
uv run --env-file .env python -m testcase_agent generate "FR-24"
```
- Each command stops at `LLM_MAX_USD` (default 2.00) or `LLM_MAX_CALLS` (default 500). Raise the limit in `.env` and run the same command again: finished work is kept.
- The last lines of each command show calls, tokens and cost.
- Test logins and keys are replaced by names before a prompt leaves the machine.
- The default Claude model, `claude-opus-5-6`, needs 30-day data retention. If it declines a request, another Claude model answers.
- To compare models: `uv run --env-file .env python evals/compare_models.py --models ollama anthropic`

This has not been tested with a real key yet.

---

## Agent 1: requirement analysis

**Job:** decide *what* to test for each requirement.

### Step 1. Load the document
```bash
uv run python -m rag_assistant.ingest docs/Shop_demo_app_software_requirements.docx   # check how it is read
uv run python -m rag_assistant.index docs/Shop_demo_app_software_requirements.docx    # save it in the index
```
Do this for a new or changed document only. A change request file is loaded the same way ([format](scope_testcase_agent.md#change-request-files-added-2026-12-25-owner-decision)).

**For a new document**, copy it to `docs/` first. Never use employer or personal documents. It must look like this:
- Sections use the Word styles Heading 1, 2 and 3.
- The first row of each table holds the column names. `ID`, `Basis`, `Priority` and `Severity` are recognised.
- IDs look like `FR-01`, `BR-01`, `NFR-01` or `GAP-01`, and no other loaded document uses the same ID.
- Open questions start with `☐`.
- A row is shorter than 512 tokens. `index` stops with an error if one is longer.

**After loading:**
- A `QUARANTINED` line is a row that reads like an instruction to the AI. If it is a real requirement, set its decision to `approve` in `data/junk_flags.json` and run `index` again.
- Optional: `uv run python -m rag_assistant.junk_filter docs/<file>.docx` lets the model flag useless rows. You decide `keep` or `drop` in the same file.
- Restart the API if it is running.
- Add questions for the document to `evals/golden.jsonl`.

There is no command to remove a document yet. Delete `data/chroma` and load the others again.

### Step 2. Analyse
```bash
uv run python -m rag_assistant.review analyze "FR-24 FR-06"   # some IDs
uv run python -m rag_assistant.review analyze "3.5 Cart"      # one section
uv run python -m rag_assistant.review analyze all             # everything, about 10 to 15 minutes
```
Unchanged requirements are skipped and each finished one is saved, so you can stop and run it again safely. A change request ID (`CR-02`) means the requirements it changes.

### Step 3. Review (you)
Open `data/review/analysis_review.md`. For each requirement:
1. Read the condition lines (`C1 | ...`). Correct, delete or add lines.
2. Write replies after `answer:` under each GAP, CONFLICT, IDEA, QUESTION or MISSING item.
3. Change `reviewed: no` to `reviewed: yes`.

Without `reviewed: yes`, Agent 2 writes no test cases for that requirement.

If you answered a QUESTION, run the `analyze` command again, then check the new version.

### Step 4. Check the status
```bash
uv run python -m rag_assistant.review status
```

**Inside the agent (LangGraph):** prepare → ask_model (one retry) → apply_rules → check_dependencies (if there are open questions) → finish

### Also in this package: ask the document a question
```bash
uv run python -W ignore -m rag_assistant.cli "What does FR-24 say?"   # without a question: chat, and rate the answers
uv run python -m rag_assistant.report                                 # unanswered questions and ratings
```
**Inside:** plan → rewrite → retrieve → answer → check → verify → finish. A refusal skips verify.

---

## Agent 2: test cases

**Job:** decide *how* to test. It writes one test case per approved condition.

### Step 1. Generate
```bash
uv run python -m testcase_agent generate "FR-24 FR-06"   # some IDs
uv run python -m testcase_agent generate all             # every approved requirement
```
Each run creates a **new** Excel and a coverage report in `output/`.

### Step 2. Review the Excel (you)
- **Test cases sheet:** set the **Review** column to Accepted, Edited, Rejected or Unnecessary. Add a **Reviewer comment** when you reject one.
- **Open items sheet:** write the **Answer** and set **Status** to Resolved. An answer on a row that is still Open is not used.

Save and close the file.

### Step 3. Apply your answers
```bash
uv run python -W ignore -m testcase_agent update output/testcases-<stamp>.xlsx --author "Your name" --role PO
```
`--role` is PO, Developer or Tester. This one command:
- reads your reviews and Resolved answers
- analyses the affected requirements again
- writes the updated test cases into the **same** Excel, with a backup in `output/history/`

If an answer contradicts the requirement (a CONFLICT), that requirement waits. Settle it in the review file, set `reviewed: yes`, and run `update` again.

### Step 4. See the feedback so far (optional)
```bash
uv run python -m testcase_agent report
```

**Inside the agent (LangGraph):** prepare → write (one retry) → build_steps → check_steps → finish. A blocked condition stops after prepare, with no steps. After two unusable replies, hand_over passes the case to a person.

---

## Agent 3: Playwright scripts

**Job:** run each marked test case in a browser and write a TypeScript script for it.

### Step 1. Set up once
```bash
cd automation
npm install
npm run browsers
cp .env.example .env      # skip if .env already exists; then fill in VALID_EMAIL and VALID_PASSWORD
cd ..
```

### Step 2. Mark the test cases (you)
In the Excel, write `Yes` in the **Automation** column, on the **first row** of each test case. Save and close the file.

Do this in the Excel you will use: a new Excel from Agent 2 starts without marks.

### Step 3. Check the marks
```bash
uv run python -m script_agent check output/testcases-<stamp>.xlsx
```
This uses no browser and no model. It prints `ready`, or what is missing.

### Step 4. Generate the scripts
```bash
uv run python -m script_agent generate output/testcases-<stamp>.xlsx                      # all marked cases
uv run python -m script_agent generate output/testcases-<stamp>.xlsx --cases TC-FR01-01   # only this one
```
- Without a file name, the newest Excel is used.
- `--headed` shows the browser.
- `--force` replaces scripts a person has edited.
- A test case that has not changed since its script passed is only run again (about 3 s). `--fresh` writes every script anew.

### Step 5. Review the result (you)
1. Read `output/scripts-<stamp>.md`: status, confidence and what to look at.
2. Read the scripts in `automation/tests/`.
3. Answer rows of type `automation` in the Excel's **Open items** sheet, then run Step 4 again.
4. If the agent cannot find a page a step names, add the page to `site_map` in `automation/conventions.json`.

| Status | Meaning |
|---|---|
| Passing | The script passed twice, every step is fully checked, and it fails without its last action |
| Incomplete | The script runs, but a step (or a part of its expected result) has no check, or it still passes without its last action. The question is in Open items; the script stays out of the pull request |
| Failing | The script was written but fails |
| Clarification | The agent has a question in Open items |
| Possible defect | The app did not do what the test case expects |
| Edited by a person | Left as it is |
| Not run | The browser or the model had an error |

### Step 6. Open a pull request
Once: create a fine-grained GitHub token for this repository only, with **Contents** and **Pull requests** set to read and write. Add `GITHUB_TOKEN=...` to `automation/.env`.
```bash
uv run python -m script_agent pr                                       # preview: sends nothing
uv run --env-file automation/.env python -m script_agent pr --open     # opens a draft pull request
```
- It holds only scripts with status Passing that are new or changed. The text lists the covered cases with their confidence, the cases that need clarification and the cases without a script.
- Your local branch is not touched. To correct a script, use the `git` line the command prints: it moves you to the new branch.
- `generate --pr` does the run and the pull request in one go.

### Step 7. Tag each script (you)
```bash
uv run python -m script_agent review TC-FR01-01 accepted
uv run python -m script_agent review TC-FR01-02 minor-edit --reason "the check was on every page"
uv run python -m script_agent review TC-FR05-01 rewrite --reason "wrong page"
```
Correct the script file **before** you tag it `minor-edit` or `rewrite`. The command runs the corrected script, then stores the original next to your version. Every 50 tags the example library is rebuilt, and the agent sees similar corrections in later runs.

`uv run python -m script_agent examples` lists the library; `--refresh` rebuilds it now.

### Step 8. Weekly report
```bash
uv run python -m script_agent report             # last 7 days; --days 30 for longer
```
It shows the scripts produced, the acceptance rate at first review and which test types needed the most edits. The model then suggests which examples to add. Nothing runs by itself: start it once a week.

### Any time: run the scripts yourself
```bash
cd automation
npm test                # or: npm run test:headed
npm run report          # opens the Playwright report
cd ..
```

**Inside the agent (LangGraph):** check_case → rerun → explore → write → test → prove. `rerun` handles unchanged test cases without the model. `prove` runs a copy of the script without its last action: it must fail. It stops early when a person must look. The pull request, tags and report are plain commands outside the graph.

---

## When something changes

| What changed | What to run |
|---|---|
| New requirements document or change request | Agent 1 from Step 1, then Agent 2 from Step 1 |
| You answered Open items in the Excel | Agent 2, Step 3 (`update`) |
| You edited conditions or answers in the review file | Set `reviewed: yes`, then Agent 2, Step 3 (`update`) |
| A test case with a script changed | Agent 3 from Step 3 |
| The model (gemma, Claude, OpenAI) | `evals/compare_models.py`, before you rely on it |
| Agent code, rules or model | `uv run python -W ignore -m rag_assistant.eval_advisor` shows which evals to run |
