# Agent flows: what to run, step by step

Run every command from the project folder. Example IDs: `FR-24`, `FR-06`. Replace `<stamp>` with the date in your file name.

```
Word file -> Agent 1 -> YOU review -> Agent 2 -> YOU review -> Agent 3 -> YOU accept -> Agent 4 -> YOU review
             what to    review file   test       Excel         runs the    results and   Cucumber   script
             test                     cases                    test cases  screenshots   scripts    and report

Fixed bugs -> Agent 5 -> YOU say Yes or No
              runs the test cases again, one result per bug
```

| Agent | Input | Output |
|---|---|---|
| 1. Requirement analysis | Word file in `docs/` | `data/review/analysis_review.md` |
| 2. Test cases | Approved requirements | `output/testcases-<stamp>.xlsx` and `output/coverage-<stamp>.xlsx` |
| 3. Test execution | Excel rows with Functional_Execution = `Yes` | Results in the same Excel, `output/execution/<run time>/` with a report and screenshots |
| 4. Scripts | Excel rows with Automation = `Yes` and an accepted Pass | `automation/features/`, `automation/steps/` and `output/scripts-<stamp>.md` |
| 5. Retest and impact | The client's list of fixed bugs | `output/retest-<stamp>.xlsx` |

**Not sure where you are?** This lists what each requirement needs next:
```bash
uv run python -m testcase_agent next
```

## The whole flow, in order

Each line is one step. The sections below explain them. Lines marked **YOU** are done by a person, and the next command waits for them.

```bash
# --- once ---
uv sync
ollama pull gemma4:e4b
(cd automation && npm install && npm run browsers && cp -n .env.example .env)      # Agents 3 and 4; YOU: fill in automation/.env

# --- 1. load the document (new or changed document only) ---
uv run python -m rag_assistant.ingest docs/Shop_demo_app_software_requirements.docx
uv run python -m rag_assistant.index docs/Shop_demo_app_software_requirements.docx
uv run python -m rag_assistant.index docs/CR_demo_shop_changes.docx                # change requests, if you have any
uv run python -W ignore -m rag_assistant.cli "What does FR-24 say?"                # try it

# --- 2. Agent 1: what to test ---
uv run python -m rag_assistant.review analyze "FR-24 FR-06"
#   YOU: review data/review/analysis_review.md and set "reviewed: yes"
uv run python -m rag_assistant.review status

# --- 3. Agent 2: test cases ---
uv run python -m testcase_agent generate "FR-24 FR-06"
#   YOU: in output/testcases-<stamp>.xlsx fill in Review, and answer the Open items (Status = Resolved)
uv run python -W ignore -m testcase_agent update output/testcases-<stamp>.xlsx --author "Your name" --role PO

# --- 4. Agent 3: run the test cases ---
#   YOU: write Yes in Functional_Execution on every step of a test case, in the same Excel
uv run python -m execution_agent check output/testcases-<stamp>.xlsx
uv run python -m execution_agent run output/testcases-<stamp>.xlsx
#   YOU: read output/execution/<run time>/report.md, then choose Accepted or Changed in Execution_Review

# --- 5. Agent 4: Cucumber scripts ---
#   YOU: write Yes in the Automation column of the same Excel
uv run python -m script_agent check output/testcases-<stamp>.xlsx
uv run python -m script_agent generate output/testcases-<stamp>.xlsx
#   YOU: read output/scripts-<stamp>.md and the features in automation/features/
uv run python -m script_agent review TC-FR01-01 accepted                           # or minor-edit, rewrite
uv run python -m script_agent pr                                                   # preview
uv run --env-file automation/.env python -m script_agent pr --open                 # draft pull request

# --- 6. Agent 5: after bug fixes ---
uv run python -W ignore -m retest_agent select <bug list>                          # .xlsx, .csv, .docx, .txt or .md; runs nothing
uv run python -W ignore -m retest_agent run <bug list>                             # select, and run levels 1 and 2 straight away
#   YOU: look through output/retest-<stamp>.xlsx

# --- any time ---
uv run python -m testcase_agent next                                               # what does each requirement need?
uv run python -m workbench                                                         # the same steps in the browser
ollama stop gemma4:e4b                                                             # free the memory when you are done
```

---

## The web page: the same flow without commands

```bash
uv run python -m workbench                      # then open http://127.0.0.1:8080
uv run python -m workbench --port 9000          # another port
uv run --env-file .env python -m workbench      # with a client's model or the test database
```

| Step | Page | What you do |
|---|---|---|
| 1 | top right | Set your name and role. They are stored with what you decide |
| 2 | Documents | Load a requirements document or a change request |
| 3 | Ask the requirements | Ask, and ask follow-ups: "what is its severity?" works. "Understood as" shows how a follow-up was read. **New chat** starts again |
| 4 | Test cases, first tab | Analyse, correct the conditions, approve (Agent 1) |
| 5 | Test cases | Generate, review, answer the open items, update, download the Excel (Agent 2) |
| 6 | Test execution | Mark test cases, execute, look at the screenshots, accept or change each result (Agent 3) |
| 7 | Test scripts | Mark test cases, generate, read each result, tag it (Agent 4) |
| 8 | Mismatches | Choose the right side where the review file and the Excel disagree |
| 9 | Evals | See which evals are due, and start one |

- A button runs the same command on the same files, so you can switch between page and terminal. One run at a time.
- Only in the terminal: opening the pull request, context notes, and removing a document.
- The chat remembers the last 5 questions. A follow-up right after a refused answer is often not understood: ask it as a complete question.
- There is no login. The page answers this computer only. `--host <address of this computer>` opens it to your network: then everyone there can approve and start runs.

---

## Set up once

You need [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) and, for Agents 3 and 4, Node.js.

```bash
uv sync
ollama pull gemma4:e4b
```
Ollama must be running whenever an agent runs.

Do you also want Claude or OpenAI, and the RAGAS evals? Then use this line instead, and use it every time: a plain `uv sync` removes those packages again.
```bash
uv sync --extra cloud --group eval
```

---

## DEV, SIT and UAT (Agents 3, 4 and 5)

**1. One file per environment (you).** Each has its own `BASE_URL` and login. Git ignores them.
```bash
cp -n automation/.env.example automation/.env.dev
cp -n automation/.env.example automation/.env.sit
cp -n automation/.env.example automation/.env.uat
```
`BASE_URL` is only the address of the server, such as `https://uat.example.com`, without a path behind it.

**2. Choose the environment.**
```bash
uv run python -m execution_agent run output/testcases-<stamp>.xlsx --env uat        # Agent 3
uv run python -m script_agent generate output/testcases-<stamp>.xlsx --env uat      # Agent 4
uv run python -W ignore -m retest_agent run <bug list> --env uat                    # Agent 5
(cd automation && TEST_ENV=uat npm test)                                            # the scripts, without an agent
(cd automation && TEST_ENV=uat npm run runner -- "@TC-FR01-01")                     # or set env in runner.js
```
- **Always the same one:** put `TEST_ENV=uat` in `automation/.env`. `--env` still wins.
- **Only one environment:** change `BASE_URL` and the login in `automation/.env`. Nothing else is needed.
- **Web page:** choose it at the top of Test execution and Test scripts. Agent 5 has no page.
- **Build server:** set `TEST_ENV`, `BASE_URL`, `VALID_EMAIL` and `VALID_PASSWORD` as variables. No file is needed.

**What to know**
- Every run prints its environment first. The report, the history and the Excel name it too: `Agent run 2026-12-27-101500 on uat. Pass: ...`
- The Excel holds one result per test case, the newest. A UAT run replaces a SIT result, also one you had accepted, and the agent says so. A result you typed yourself stays. To keep both, use a copy of the Excel per environment.
- Agent 4 accepts a reviewed Pass from any environment. A script that passed on SIT and fails on UAT is reported and not rewritten; `--fresh` rewrites it.
- One retest Excel belongs to one environment. For UAT, run the bug list again with `--env uat`.
- An environment uses only its own values. When one is missing the run stops, so a SIT login never goes to UAT.
- The test data must exist there. The set-up steps in `automation/conventions.json` use product 21, and the records from the test database (`TEST_DB_URL`) come from one database.
- Not supported yet: a sign-in on another server (single sign-on) and a certificate the browser does not trust.

---

## Using Claude or OpenAI (optional, all agents)

Nothing to do for local gemma. With a client's key:
```bash
uv sync --extra cloud --group eval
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
- Screenshots stay on this machine unless you also set `LLM_ALLOW_CLOUD_IMAGES=yes`: a name or login inside a picture cannot be masked. Without it, a run that has to read a picture stops.
- To compare models: `uv run --env-file .env python evals/compare_models.py --models ollama anthropic`

This has not been tested with a real key yet.

---

## Test data from MySQL (optional, Agents 1 and 2)

**Job:** give a test case a real record, for example "Black T-Shirt, price 150", in the Excel's **Test Data** column. Agents 3 and 4 read that column too. Without `TEST_DB_URL` the agents work as before.

```
testdata/queries.toml (SQL written by a person)
        |
Agent 1 picks a query by name -> data: line in the review file -> YOU check -> Agent 2 reads the record -> Test Data column
```

The model never writes SQL and Agent 2's model never sees the record. Code reads it and fills the column.

### Step 1. Set up MySQL (once)
Skip the first block if you already have a MySQL **test** database.
```bash
brew install mysql@8.4
brew services start mysql@8.4
export PATH="$(brew --prefix)/opt/mysql@8.4/bin:$PATH"
mysql -uroot < testdata/demo_shop.sql        # the 85 products of the demo shop
```
The data is then stored in `/opt/homebrew/var/mysql`, outside this project. Create a user that can only read, with your own password:
```bash
mysql -uroot -e "CREATE USER 'agent_ro'@'localhost' IDENTIFIED BY 'your-password'; GRANT SELECT ON demo_shop.* TO 'agent_ro'@'localhost';"
```
Add the address to `.env` (git-ignored; copy `.env.example` if you have none):
```
TEST_DB_URL=mysql://agent_ro:your-password@127.0.0.1:3306/demo_shop
```
Write `@ : / #` in a password as `%40 %3A %2F %23`.

### Step 2. Describe your queries (once)
`testdata/queries.toml` has 8 queries for the demo shop. For another database, write your own:
```toml
[product_by_brand]
about = "one electronics product of a brand, for a test of the brand filter"
sql = "SELECT id, name, brand, type, price FROM products WHERE brand = :brand ORDER BY id"
params = { brand = ["Samsung", "LG", "Panasonic", "Toshiba", "Sony"] }
```
The model chooses by the `about` line, so use a tester's words. The file explains the other settings.

### Step 3. Run the agents with the address
Add `--env-file .env` to the usual commands:
```bash
uv run --env-file .env python -m rag_assistant.review analyze "FR-15"
uv run --env-file .env python -m testcase_agent generate "FR-15"
```
- **Web page:** start it with `uv run --env-file .env python -m workbench`. It does not show the `data:` lines or the record yet; see them in the review file and the Excel.
- **Review file:** `data: C1 = product_by_brand (brand = Samsung)` stands under its condition. Correct it, or write `none`. Requirements you approved earlier get these lines on the next `analyze` and stay approved.
- **An Excel you already have:** run Agent 2, Step 3 (`update`) with `--env-file .env`. It fills the column for the requirements that got a `data:` line.
- **Open items:** a row of type `test data` when no record matches. The test case is still written.
- **Accepted** test cases are kept as they are, so they get no record.

### Step 4. Before you run scripts
```bash
uv run --env-file .env python -m testcase_agent check-data output/testcases-<stamp>.xlsx
```
It lists the records in the Excel that have changed or are gone.

### Safety
- The run stops before the first model call if the database user can do more than read, or if the address contains `prod` or `live`.
- One SELECT per query, at most 20 rows and 5 seconds, one retry.
- The database gives inputs, never expected results, and never answers an open question.
- Keep passwords and logins out of the queries. List private columns under `personal`: the Excel then shows `{{email}}` instead of the value.
- Each read is logged in `data/traces/testdata-<date>.jsonl`, without the record.

All rules: [rules/test_data.md](../rules/test_data.md). Not built: creating or changing data, SQL written by the model, reserving a record for one tester.

---

## Agent 1: requirement analysis

**Job:** decide *what* to test for each requirement.

### Step 1. Load the document
```bash
uv run python -m rag_assistant.ingest docs/Shop_demo_app_software_requirements.docx   # check how it is read
uv run python -m rag_assistant.index docs/Shop_demo_app_software_requirements.docx    # save it in the index
```
Do this for a new or changed document only. A change request file is loaded the same way ([format](scope_testcase_agent.md#change-request-files-added-2026-12-25-owner-decision)).

**For a new document**, copy it to `docs/` first. Never add employer or personal documents to this project. A client uses their own copy: see [client documents](#client-documents-in-their-own-copy). It must look like this:
- Sections use the Word heading styles.
- Requirements are one of these:
  - **Table rows.** The first row holds the column names. `ID`, `Basis`, `Priority` and `Severity` are recognised, and IDs look like `FR-01`, `BR-01`, `NFR-01` or `GAP-01`. Such a row must be shorter than 512 tokens.
  - **Use cases**, with headings such as `UC-AB-002: Account Settings`: see the next section.
- No other loaded document uses the same ID. If one does, `index` says so and does not load the document.
- Open questions start with `☐`.

**After loading:**
- A `QUARANTINED` line is a row that reads like an instruction to the AI. If it is a real requirement, set its decision to `approve` in `data/junk_flags.json` and run `index` again.
- Optional: `uv run python -m rag_assistant.junk_filter docs/<file>.docx` lets the model flag useless rows. You decide `keep` or `drop` in the same file.
- Restart the API if it is running.
- Add questions for the document to `evals/golden.jsonl`.

**Screenshots in the document** are read automatically by `index`: see the next section.

There is no command to remove a document yet. Delete `data/chroma` and load the others again.

### Documents with use cases or batch jobs
| In the document | Becomes |
|---|---|
| Heading `UC-AB-002: Account Settings` | A use case. It is a requirement of its own only when rules stand directly under it |
| A heading below it: `Create View`, `Delete User` | The requirement `UC-AB-002-CREATE`, `UC-AB-002-DELETE-USER` |
| More than 6 rules in one view | A second requirement, `UC-AB-002-CREATE-P2` |
| Another heading in a view, such as `Error messages` | Part of that view |
| A job heading in a file with "batch" or "job" in its name or title | `JOB-DAILY-REPORT` |

**1. Check what the agent sees**, before anything else. This needs no model:
```bash
uv run python -m rag_assistant.ingest "docs/Phase1/Back office.docx"
```
It lists every requirement with its number of rules. Lines with `NOT READ` name text that has to be changed in Word first, such as tracked changes.

**2. Load the text first, the pictures later.** You can name a file or a whole folder:
```bash
uv run python -m rag_assistant.index docs/Phase1 --text-only
uv run python -m rag_assistant.index "docs/Phase1/Back office.docx"      # later: also reads its pictures
```
You can stop while it reads pictures: each one is saved, and the next run goes on.

**3. Analyse one use case**, and check the result before you do more:
```bash
uv run python -m rag_assistant.review analyze "UC-AB-002"            # all its views
uv run python -m rag_assistant.review analyze "UC-AB-002-CREATE"     # one view
```
If the application is no web shop, add `--domain none` when you generate test cases.

**Try it** with two invented documents: `uv run python evals/usecase_sample.py docs/usecase_sample`, then use that folder in the commands above.

Rules: [rules/use_cases.md](../rules/use_cases.md). Assumptions and limits: [scope_use_cases.md](scope_use_cases.md).

### Client documents in their own copy
- Git ignores Word and PDF files in `docs/` and the pictures read from them. The review file and the notes are tracked here, because they hold the demo review. In a client's copy, take them out of git once: `git rm -r --cached data/review data/context_notes.jsonl data/oq_links_auto.json data/junk_flags.json`, and add these four paths to `.git/info/exclude`.
- gemma runs on the laptop. A coding assistant such as Claude Code sends what it reads to its provider: ask the client before it opens their documents.
- **On Windows**, set this once in PowerShell and open a new terminal: `setx PYTHONUTF8 1`. Without it, a character such as `☐` or `≥` can stop a run. If `uv` refuses the certificate of a company network: `setx UV_SYSTEM_CERTS true`.

### Screenshots in the document
gemma reads every picture in the Word file (PNG, JPG and similar) and its text goes into the same search index as the requirements. A picture takes about 10 seconds, once: an unchanged picture is not read again.

**Say which requirement a picture belongs to.** The first of these that fits is used:
1. The picture stands in the requirement's table row.
2. The caption names the ID: `Figure 1: Cart page (FR-24)`.
3. The sentence before the picture names the ID.
4. None of these: the picture is background for every requirement in its section.

In a use case it is the view the picture stands in, unless the caption names another requirement.

**YOU: check what was read.** Open `data/screenshots/screenshots.md`, or the requirement on the web page, where the picture stands next to its text.
- Correct a line if it is wrong, and set `checked: yes`. Then run `index` again. Your correction is kept.
- Until then the picture is used, and it is listed as an open item.
- A logo or photo is marked as not used.

**What the agents do with it**
- Agent 1 writes conditions for each message on the screen. A message that contradicts the requirement text becomes a CONFLICT for you.
- Agent 2 cites the picture in its steps, for example `[SCR-02]`.
- Sample values in a picture, such as a name or an order number, are never expected results.

**Try it** with an invented document (it adds FR-41 to FR-45 to your index):
```bash
uv run python -m rag_assistant.index docs/Screenshots_demo_shop.docx
uv run python -W ignore -m rag_assistant.cli "How many gift cards can I order?"
uv run python -m rag_assistant.review analyze "FR-41 FR-43 FR-45"
```
Only read the pictures again, without the index: `uv run python -m rag_assistant.screenshots docs/<file>.docx --fresh`. Pictures that you corrected or checked are left alone.

Not read: what is only visible as colour or position (a greyed-out button, for example), and Word drawings or old formats such as EMF. The run names each picture it could not open.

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
2. Write replies after `answer:` under each GAP, CONFLICT, IDEA, QUESTION, MISSING or SCREENSHOT item. A SCREENSHOT item is a picture nobody has checked yet.
3. Change `reviewed: no` to `reviewed: yes`.

Without `reviewed: yes`, Agent 2 writes no test cases for that requirement.

If you answered a QUESTION, run the `analyze` command again, then check the new version.

### Step 4. Check the status
```bash
uv run python -m rag_assistant.review status
```

### Optional: tell the agents something the document does not say
```bash
uv run python -m rag_assistant.notes add --ids FR-24 --author "Your name" --role PO --type clarification --text "The limit is per order line."
uv run python -m rag_assistant.notes list
```
`--type` is `answer`, `change request`, `clarification` or `reviewer comment`. Run `analyze` again for these requirements. To answer an open question, use the review file or the Excel instead: they need no internal question code.

```bash
uv run python -W ignore -m rag_assistant.oq_links     # which requirements does each open question affect, and why?
```

**Inside the agent (LangGraph):** prepare → check_screenshots (if a picture shows a message) → ask_model (one retry) → apply_rules → check_dependencies (if there are open questions) → pick_data (if there is a test database) → finish

### Also in this package: ask the document a question
```bash
uv run python -W ignore -m rag_assistant.cli "What does FR-24 say?"   # without a question: chat, and rate the answers
uv run python -m rag_assistant.report                                 # unanswered questions and ratings
```
**Inside:** (follow_up) → plan → rewrite → retrieve → answer → check → verify → finish. A refusal skips verify. `follow_up` runs only in the web chat, from the second question on: it turns "what is its severity?" into a complete question, and the page shows it as "Understood as".

---

## Agent 2: test cases

**Job:** decide *how* to test. It writes one test case per approved condition.

### Step 1. Generate
```bash
uv run python -m testcase_agent generate "FR-24 FR-06"   # some IDs
uv run python -m testcase_agent generate all             # every approved requirement
```
Each run creates a **new** Excel and a coverage report in `output/`.

| Option | Use |
|---|---|
| `--fresh` | Ask the model again. Without it, an unchanged test case gets its saved reply |
| `--domain none` | Without the e-commerce view ([domains/](../domains/README.md)) |
| `--app "Shop"` | The name in the Application column |
| `--template docs/<file>.xlsx` | Another Excel template |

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

Only store the reviews and answers, and change no test case yet:
```bash
uv run python -m testcase_agent import output/testcases-<stamp>.xlsx --author "Your name" --role PO
```

If an answer contradicts the requirement (a CONFLICT), that requirement waits. Settle it in the review file, set `reviewed: yes`, and run `update` again.

### Step 4. See the feedback so far (optional)
```bash
uv run python -m testcase_agent report
```

**Inside the agent (LangGraph):** prepare → fetch_data → write (one retry) → build_steps → check_steps → finish. A blocked condition stops after prepare, with no steps. After two unusable replies, hand_over passes the case to a person.

---

## Agent 3: run the test cases

**Job:** run each marked test case in a browser and give it Pass, Fail or Pending Result Verification, with screenshots. It comes before the scripts below and uses the same setup (Step 1 there). In the Excel it writes only Execution Date, Result and Status, after a backup in `output/history/`.

1. In the Excel, write `Yes` in **Functional_Execution** on **every step** of a test case. Save and close the file.
2. Run:
```bash
uv run python -m execution_agent check                                                    # what is marked, and ready
uv run python -m execution_agent run output/testcases-<stamp>.xlsx                        # all marked cases
uv run python -m execution_agent run output/testcases-<stamp>.xlsx --cases TC-FR01-01 --headed
```
3. Read `output/execution/<run time>/report.md` and look at the screenshots, first where it says "Look here first".

4. In the Excel, choose **Execution_Review**: `Accepted` when you agree. When you do not, correct the Status and choose `Changed`. A later run never replaces a result you changed or typed yourself; it tells you when it disagrees. To let the agent write again, empty Status, Result and Execution_Review.

`--no-excel` leaves the Excel alone. If the Excel was open at the end of a run, close it and use `uv run python -m execution_agent write <run time>`.

**Starting points.** Some test cases start in the middle, for example "A product is in the cart". The agent signs in and then sets these up itself: one or several products in the cart, a quantity above 1, the cart page, the billing form, the shop page and the product lists. It goes on only when the page proves it. Any other starting point can still give Pass or Pending, but never Fail. The recipes are in `automation/conventions.json` under `setups`; a tester can add one without changing code.

### Test cases that download a file
A step can export an `.xlsx`, `.xlsm` or `.csv` file and compare it with the table on the page. There is no extra command: `run` does it when a step is about a file. Agent 4 does the same in its scripts, and the machine that runs them then needs `uv` as well as Node.js.

1. Write the steps like this in the Excel. Name the file, the columns and the column that identifies a row:

| Test step | Expected result |
|---|---|
| Click "Export" | The file orders.xlsx is downloaded |
| Open orders.xlsx | The columns Order ID, Customer and Total match the table on the page, matched by Order ID |

2. Write `Yes` in Functional_Execution on every step and run Agent 3 as above.
3. Look at the evidence next to the screenshots in `output/execution/<run time>/`: the file itself, and `step-<number>-differences.csv` with the row, the column and both values.

- **Fail** names the row, the column and both values. **Pending** means the agent could not be sure, for example because the step is vague or the page shows only part of the list.
- **Dates such as 03/04/2026** can be read in two ways, so they give Pending. Set the order once in `automation/conventions.json`: `"date_order": "DMY"` or `"MDY"`.
- Tables inside frames are read. Cards and charts are not. Agent 4 cannot compare files yet.

The demo shop has no export, so there is a small practice site with invented orders to try it on:
```bash
uv run python -W ignore evals/practice_site.py                    # 18 trial cases, about 2 minutes
uv run python -W ignore evals/practice_site.py --only F01 F05     # only these
uv run python -W ignore evals/practice_site.py --scripts          # the same cases for Agent 4; each good script must fail on a wrong file
uv run python -W ignore evals/practice_site.py --serve            # only show the site; Ctrl+C stops it
```
The report goes to `output/practice/`. All rules: [scope](scope_file_validation.md) and [rules/files.md](../rules/files.md).

### What the results mean
A Pending result is for a person to decide. "Not run" means the site, the browser or the model did not work, or not every step is marked.

---

## Agent 4: Cucumber scripts

**Job:** run each marked test case in a browser and write it as a Cucumber (BDD) test with Playwright.

| File in `automation/` | Holds |
|---|---|
| `features/<module>.feature` | One feature file per module. Each test case is a scenario in it, in the words of the test case |
| `steps/<module>.steps.ts` | The step definitions of the module |
| `pages/<Name>Page.ts` | The page classes with the locators |
| `support/` | Browser start and stop, and the link from steps to page classes |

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
**Only a test case with a reviewed Pass gets a script.** Either Agent 3 passed it and you chose `Accepted` in Execution_Review, or you tested it by hand and typed `Pass` in its Status. If its steps changed after the Pass, run it again. Anything else is refused as "Not executed", and `check` says why.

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
2. Read the feature files in `automation/features/` and their code in `automation/steps/`.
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
Correct the scenario or its step definitions **before** you tag it `minor-edit` or `rewrite`. The command runs the corrected script, then stores the original next to your version. Every 50 tags the example library is rebuilt, and the agent sees similar corrections in later runs.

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
npx cucumber-js features/sign-in-and-session.feature    # one module
npm run runner -- "@TC-FR01-01"                 # one test case, by tag
npm run report          # opens the test report
cd ..
```

**Run by tag.** `automation/runner.js` works like a Java `TestRunner` with `@CucumberOptions`: set `tags` and `headed` at the top of the file, then run `npm run runner`. Tags given in the command replace the ones in the file.

| Tags | What runs |
|---|---|
| `@TC-FR01-01` | One test case |
| `@TC-FR01-01 or @TC-FR01-02` | Several test cases |
| `@FR-01 and @negative` | Only scenarios with both tags |
| `''` (in the file only) | Everything |

A tag that matches no scenario is an error, so a typing mistake does not look like a pass.

**Inside the agent (LangGraph):** check_case → rerun → explore → write → test → prove. `rerun` handles unchanged test cases without the model. `prove` runs a copy of the script without its last action: it must fail. It stops early when a person must look. The pull request, tags and report are plain commands outside the graph.

---

## Agent 5: retest after bug fixes

**Job:** read the client's list of fixed bugs, choose the test cases to run again, run them, and say for every bug whether the fix is proven. It never closes a bug and never changes your test case Excel. Agent 3 may use the model; everything else here is code.

1. Get the list as `.xlsx`, `.csv`, `.docx`, `.txt` or `.md`. A table needs a header row with a bug ID and a description. A test case, requirement or module per bug makes the choice exact. In a text, each bug needs its number, such as `BUG-12`. Bugs that the list calls open are skipped.
2. Choose first, or choose and run in one go:
```bash
uv run python -W ignore -m retest_agent select testdata/fixed_bugs_sample.csv     # an invented example; runs nothing
uv run python -W ignore -m retest_agent run <bug list>                            # chooses, then runs levels 1 and 2
uv run python -W ignore -m retest_agent run <bug list> output/testcases-<stamp>.xlsx
```
3. Open `output/retest-<stamp>.xlsx`:

| Sheet | Shows |
|---|---|
| Test cases | What to run, the level, why, whether it can run today, what to check first, the result and what happened |
| Bugs | The result per bug, why, possible side effects, and what the bug was matched to. `NOT MATCHED` means: add a test case or requirement to the list |
| Not covered | Affected requirements that have no test case |

| Level | Chosen because | Run? |
|---|---|---|
| 1 Direct | It is the bug's own test case, or of the same requirement | Yes is filled in |
| 2 Linked | The requirements are linked in the document | Yes is filled in |
| 3 Same module | It belongs to the same module | **You decide** |

4. Set `Run?` to Yes or No for level 3, save and close the Excel, and run what is left:
```bash
uv run python -W ignore -m retest_agent run output/retest-<stamp>.xlsx            # Yes, and no result yet
uv run python -W ignore -m retest_agent run output/retest-<stamp>.xlsx --again    # everything with Yes once more
```

| Result per bug | Means | You do |
|---|---|---|
| Retest passed | All of the bug's own test cases passed | Look at the evidence, then close the bug |
| Still failing | One of its own test cases failed | Reopen the bug |
| Not proven | No test case is named for it, one did not run or needs a decision, or its expected result may be wrong | Read the column Why |

- A test case with a passing script runs with that script. The others run through Agent 3, and only when every step is marked Yes in `Functional_Execution`. If neither is possible, the result is Not run, with the reason.
- A script that fails is not proof on its own, because the fix may have changed the page. Agent 3 then looks too, and only a Fail from both counts as a Fail.
- A test case marked Needs clarification counts only once a person has accepted a Pass of the same steps. When the review file and the Excel disagree about its requirement, the bug stays Not proven, even after a Pass.
- A failure in another chosen test case is a possible side effect. It does not change the bug's own result.
- Agent 3's results stay in the retest Excel and the history. To put them into the test case Excel too: `uv run python -m execution_agent write <run time>`.

**Inside the agent (LangGraph):** run_scripts → execute → report. `execute` is skipped when nothing is left for Agent 3. Every result is saved as soon as a script, or Agent 3's part, is finished. History per bug: `data/retest/runs.jsonl`.

---

## Check the agents: tests and evals

```bash
uv run pytest -q                                          # unit tests, no model needed
uv run pytest -m ollama                                   # the few tests that call gemma
uv run python -W ignore -m rag_assistant.eval_advisor     # which evals are due, and why
```
An eval compares an agent with an answer key. Run the ones the advisor names:

| Agent | Command | Measures |
|---|---|---|
| Assistant | `uv run python -W ignore evals/retrieval_eval.py` | The right rows are found |
| | `uv run python -W ignore evals/followup_eval.py` | Follow-up questions are understood |
| | `uv run python -W ignore evals/answer_eval.py` | Citations and refusals (about 10 minutes) |
| | `uv run python -W ignore evals/injection_eval.py` | Orders hidden in documents are ignored |
| | `uv run --group eval python -W ignore evals/ragas_eval.py` | RAGAS scores of the last `answer_eval` |
| Agent 1 | `uv run python -W ignore evals/analysis_eval.py` | Test conditions |
| | `uv run python -W ignore evals/screenshot_eval.py` | The texts on a screenshot are read correctly (about 1 minute) |
| | `uv run python -W ignore evals/oq_link_eval.py` | Open questions reach the right requirements |
| | `uv run python -W ignore evals/data_pick_eval.py` | The right test data query |
| Agent 2 | `uv run python -W ignore evals/verifier_eval.py` | Invented expected results are noticed |
| | `uv run --group eval python -W ignore evals/testcase_ragas.py` | Test cases stay with the requirement |
| Agent 3 | `uv run python -W ignore evals/execution_eval.py` | A Pass can be trusted (about 20 minutes) |
| | `uv run python -W ignore evals/practice_site.py` | Downloaded files are compared correctly (trial cases, not an answer key) |
| Agent 4 | `uv run python -W ignore evals/script_eval.py` | Right scripts, no false pass (about 10 minutes) |
| | `uv run python -W ignore evals/check_match_eval.py` | A check agrees with the expected result |
| | `uv run python -W ignore evals/page_injection_eval.py` | Orders hidden in web pages are ignored |
| All | `uv run python evals/compare_models.py` | The same evals per model |

---

## The HTTP API (optional)

```bash
uv run uvicorn rag_assistant.api:app --port 8000          # then open http://127.0.0.1:8000/docs
```
For other programs: ask, retrieve, analyse, review status and generate. It treats every question as a first question.

---

## When you are done

```bash
ollama stop gemma4:e4b       # frees about 10 GB of memory; the next question loads the model again
```
Without this, the model leaves memory 10 minutes after the last call.

---

## When something changes

| What changed | What to run |
|---|---|
| New requirements document or change request | Agent 1 from Step 1, then Agent 2 from Step 1 |
| You answered Open items in the Excel | Agent 2, Step 3 (`update`) |
| You edited conditions or answers in the review file | Set `reviewed: yes`, then Agent 2, Step 3 (`update`) |
| Data in the test database | `check-data`, then Agent 2 for the test cases it lists |
| A test case with a script changed | Agent 3 again, accept the Pass, then Agent 4 from Step 3 |
| The client fixed bugs | Agent 5 |
| The model (gemma, Claude, OpenAI) | `evals/compare_models.py`, before you rely on it |
| Agent code, rules or model | `uv run python -W ignore -m rag_assistant.eval_advisor` shows which evals to run |
