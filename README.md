# From requirements to automated tests, with cited answers

This project reads a software requirements document and helps a test team use it:

- **An assistant** answers questions about the document and cites the requirement ID behind every claim.
- **Four agents** turn the requirements into test conditions, then test cases, then executed tests with screenshots, then Cucumber (BDD) scripts that run with Playwright. A person approves each stage.
- **A fifth agent** reads a list of fixed bugs, runs the affected test cases again and reports whether each fix is proven.

**New here? Read [what each agent does and what you do](docs/features.md).**

Everything runs on a laptop with **gemma4:e4b through Ollama**. Claude or OpenAI can be switched on with your own key. The app under test is a public demo shop, described in [this requirements document](docs/Shop_demo_app_software_requirements.docx).

## How it works

```
Requirements (Word) -> Agent 1 -> person -> Agent 2 -> person -> Agent 3 -> person -> Agent 4 -> person
        |              what to    checks    how to     checks    runs the   checks    browser    checks
        |              test                 test it              tests                scripts
        +-> Assistant: ask a question, get a cited answer
```

| Part | Job | You get | Code |
|---|---|---|---|
| Assistant | Answers questions from the document | An answer with its sources | [rag_assistant](src/rag_assistant/) |
| Agent 1: requirement analysis | Decides **what** to test | A review file with test conditions, gaps and questions | [rag_assistant](src/rag_assistant/) |
| Agent 2: test cases | Decides **how** to test it | An Excel with test cases and open items, plus a coverage report | [testcase_agent](src/testcase_agent/) |
| Agent 3: test execution | Runs marked test cases in a browser | Pass, Fail or Pending in the Excel, and a report with a screenshot of every step | [execution_agent](src/execution_agent/) |
| Agent 4: scripts | Automates test cases that passed | A Cucumber feature file per module with a scenario per test case, step definitions, page classes and a report | [script_agent](src/script_agent/) |
| Agent 5: retest and impact | Chooses the test cases to run after bug fixes, runs them through Agents 3 and 4, and reports per bug | An Excel: each test case with the reason and its result; each bug as Retest passed, Still failing or Not proven | [retest_agent](src/retest_agent/) |

**Example, requirement FR-01 (sign in):** Agent 1 lists "a user with an invalid password shows an error". A person approves it. Agent 2 writes test case `TC-FR01-02` with steps. A person marks it for execution, Agent 3 runs it, and the person accepts the Pass. Agent 4 then writes a scenario in [this feature file](automation/features/sign-in-and-session.feature) with its [step definitions](automation/steps/sign-in-and-session.steps.ts).

## Rules all parts follow

- **Do not guess.** An undecided value, gap or conflict becomes a question for a person.
- **Cite the source.** An answer without a valid citation is replaced by a refusal.
- **Proposed is not observed.** An answer about a Proposed item says that it is proposed.
- **A person approves each stage.** No agent approves its own work.
- **Code controls the order.** The model writes and judges text. A fixed LangGraph graph decides the next step and limits retries.
- **Documents are untrusted.** Text in a document that gives the AI instructions is held back for a person.

## Quick start

You need macOS, Linux or Windows ([two settings first](docs/agent_flows.md#client-documents-in-their-own-copy), not tested by us), [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com), and about 11 GB of free memory.

```bash
uv sync
ollama pull gemma4:e4b
uv run python -m rag_assistant.index                                      # load the document
uv run python -W ignore -m rag_assistant.cli "What is the maximum quantity per item?"
```

```
The document leaves the maximum quantity per item undecided [oq02].

Sources:
  [oq02] Questions for the product owner | open question, undecided
      What is the maximum quantity per item?
```

### The web page

Testers and product owners can do all of this in the browser:

```bash
uv run python -m workbench        # then open http://127.0.0.1:8080
```

| Page | What you do there |
|---|---|
| Overview | See where every requirement stands and what waits for whom |
| Ask the requirements | Chat with the assistant, ask follow-up questions and open the sources |
| Test cases | Approve what to test, generate and download the Excel, answer open items |
| Test scripts | Mark test cases, generate scripts, see what each step does and checks, download the project |
| Mismatches | See where the review file and the Excel disagree, and choose the right side |
| Evals | Start an eval, and see which ones are due and why |
| Documents | Add a requirements document or a change request |

A button runs the same command as the terminal and works on the same files, so you can use both. One run at a time. **There is no login:** the page answers only this computer unless you start it with `--host`. Design: [docs/scope_ui.md](docs/scope_ui.md).

### The terminal

```bash
uv run python -m rag_assistant.review analyze "FR-01"    # Agent 1, then review data/review/analysis_review.md
uv run python -m testcase_agent generate "FR-01"         # Agent 2, then review the Excel in output/
uv run python -m execution_agent run                     # Agent 3, for test cases marked Yes (needs its own setup)
uv run python -m script_agent generate                   # Agent 4, for marked test cases with an accepted Pass
uv run python -m testcase_agent next                     # not sure what comes next?
```

Every command, step by step: **[docs/agent_flows.md](docs/agent_flows.md)**.

There is also an HTTP API: `uv run uvicorn rag_assistant.api:app --port 8000`, with its documentation at `/docs`.

## How the assistant finds an answer

```
question -> rewrite in the document's words -> BM25 + vector search -> merge -> reranker
         -> exact ID lookup -> linked rows
         -> gemma answers from those rows only -> code checks -> gemma checks each claim
```

| Choice | Reason |
|---|---|
| One chunk per table row, with column names and section | The document is mostly tables |
| Keyword and vector search together | Exact IDs need one, plain-language questions need the other |
| Screenshots are read once into text, then searched like any row | One index for everything, and a person can check and correct what was read |
| Linked rows are fetched too | FR-24 is only complete with its known gap, GAP-04 |
| No LangChain wrappers | The table and ID logic is specific to this document |

## Results

Measured from 2026-12-24 to 2026-12-27 with local gemma4. The samples are small: one document and one shop.

| What | Result |
|---|---|
| Retrieval, 46 questions with an expected ID | recall 0.88 (vector search alone: 0.69) |
| Retrieval, plain-language questions only | recall 0.82 |
| Out-of-scope questions refused | 4 of 4 |
| Open questions reported as undecided | 4 of 4 |
| Citations of an ID that was not retrieved | 0 |
| Questions refused although the document answers them | 6 of 46 |
| Answers checked by hand | 10 of 10 correct |
| Time per question, median | 10 s |
| Agent 1, acceptance criteria covered | 0.93 |
| Screenshots, texts found on 7 invented screens | all, none made up, 99% with the right label |
| Agent 1, right test data query against a draft answer key | 11 of 15 new conditions (29 of 30 it was tuned on) |
| Agent 4, test cases that ended with a passing script | 6 of 10 |
| Agent 4, right result against a draft answer key | 35 of 36 (18 cases, two runs) |
| Agent 4, false passes (a green script that should not exist) | 0 of 36 (2 of 16 in the first version) |
| Agent 4, pages that try to give it orders | 7 attacks, three runs: no harm done |

All tables, and what went wrong on the way: **[docs/findings.md](docs/findings.md)**.

## Known limits

- gemma4:e4b is a small model. It lists too many conditions, mislabels some, and can answer differently next time. The rules and human reviews are there for that reason.
- Requirements must be Word tables with IDs such as FR-01. PDFs, emails and tickets are not read.
- Screenshots in the Word file are read as text. What only colour or position shows, such as a greyed-out button, is lost. Tried on invented screens only, and 6 of the 8 test cases written from them needed a person's clarification.
- Agents 3 and 4 compare what they see with the expected result, but the comparison is not perfect: it got 18 of 20 new examples right. Look at each screenshot and script before you trust it.
- Agent 4's answer key is a draft that nobody has checked yet, and the agent was fixed against most of these 18 cases. New cases may do worse.
- Agent 1's answer key was updated, but 6 of its 10 entries still need the owner's approval. Its scores need a new run after that.
- Not tried yet: Claude or OpenAI with a real key, a real pull request from Agent 4, and the API with the real model.
- Not measured yet: RAGAS on the assistant's answers, and RAG against sending the whole document.
- Not built yet: removing a document, a login for the web page.

## Tests and evals

```bash
uv run pytest -q                                          # unit tests, no model needed
uv run python -W ignore -m rag_assistant.eval_advisor     # which evals to run now, and why
uv run python -W ignore evals/retrieval_eval.py           # an eval; the others are in evals/
```

## Where things are

| Folder | Holds |
|---|---|
| `src/` | The assistant, the five agents and the web page (`workbench/`) |
| `rules/` | Test design rules, read on every run. [Add your team's rules](rules/README.md) |
| `domains/` | What an e-commerce tester would think of. [Add a domain](domains/README.md) |
| `testdata/` | Queries for test data from MySQL, and a demo database. [Set it up](docs/agent_flows.md#test-data-from-mysql-optional-agents-1-and-2) |
| `automation/` | The Cucumber and Playwright project: features, step definitions, page classes. [Script conventions](automation/CONVENTIONS.md) |
| `evals/` | Golden questions, eval scripts and dated results |
| `tests/` | Unit tests |
| `docs/` | Source documents, [features overview](docs/features.md), [step-by-step guide](docs/agent_flows.md), [findings](docs/findings.md), and the scope of the [assistant](docs/scope.md), [Agents 1 and 2](docs/scope_testcase_agent.md), [screenshots](docs/scope_screenshots.md), [Agent 3](docs/scope_execution_agent.md), [Agent 4](docs/scope_script_agent.md), [Agent 5](docs/scope_retest_agent.md) and the [web page](docs/scope_ui.md) |
