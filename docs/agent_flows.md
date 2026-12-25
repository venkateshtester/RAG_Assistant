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

## Agent 1: requirement analysis

**Job:** decide *what* to test for each requirement.

### Step 1. Load the document
```bash
uv run python -m rag_assistant.ingest docs/Shop_demo_app_software_requirements.docx   # check how it is read
uv run python -m rag_assistant.index docs/Shop_demo_app_software_requirements.docx    # save it in the index
```
Do this for a new or changed document only. A change request file is loaded the same way.

### Step 2. Analyse
```bash
uv run python -m rag_assistant.review analyze "FR-24 FR-06"   # some IDs
uv run python -m rag_assistant.review analyze "3.5 Cart"      # one section
uv run python -m rag_assistant.review analyze all             # everything, about 10 to 15 minutes
```
Unchanged requirements are skipped, so you can run it again safely.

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
uv run python -W ignore -m rag_assistant.cli "What does FR-24 say?"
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

### Step 5. Review the result (you)
1. Read `output/scripts-<stamp>.md`: status, confidence and what to look at.
2. Read the scripts in `automation/tests/`.
3. Answer rows of type `automation` in the Excel's **Open items** sheet, then run Step 4 again.

| Status | Meaning |
|---|---|
| Passing | The script passed twice |
| Failing | The script was written but fails |
| Clarification | The agent has a question in Open items |
| Possible defect | The app did not do what the test case expects |
| Edited by a person | Left as it is |
| Not run | The browser or the model had an error |

### Step 6. Run the scripts yourself
```bash
cd automation
npm test                # or: npm run test:headed
npm run report          # opens the Playwright report
cd ..
```

### Using Claude or OpenAI instead of local gemma
```bash
uv sync --extra cloud   # once
```
Add to `automation/.env` (git-ignored):

| Claude | OpenAI |
|---|---|
| `SCRIPT_LLM_PROVIDER=anthropic` | `SCRIPT_LLM_PROVIDER=openai` |
| `ANTHROPIC_API_KEY=...` | `OPENAI_API_KEY=...` |
| | `SCRIPT_LLM_MODEL=...` |

```bash
uv run --env-file automation/.env python -m script_agent generate output/testcases-<stamp>.xlsx
```
Without `--env-file`, local gemma is used. The report's `Model:` line shows which model ran. This has not been tested with a real key yet.

**Inside the agent (LangGraph):** check_case → explore → write → test. It stops early when a person must look.

---

## When something changes

| What changed | What to run |
|---|---|
| New requirements document or change request | Agent 1 from Step 1, then Agent 2 from Step 1 |
| You answered Open items in the Excel | Agent 2, Step 3 (`update`) |
| You edited conditions or answers in the review file | Set `reviewed: yes`, then Agent 2, Step 3 (`update`) |
| A test case with a script changed | Agent 3 from Step 3 |
| Agent code, rules or model | `uv run python -W ignore -m rag_assistant.eval_advisor` shows which evals to run |
