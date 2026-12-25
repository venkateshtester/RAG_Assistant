# Scope: Test Case Agent (Flagship #2, part 1)

Written 2026-12-24 from the owner's answers. Design framework: `Design_System.md`, Layer 1.

## Why this exists
It shortens the testing life cycle. Agent 1, the RAG Requirement Analysis Agent (Flagship #1), analyses the requirements. Agent 2, this one, drafts manual test cases from that analysis. Playwright code generation comes later. Flagship #4 tests both agents.

## Scoping questions
| Question | Answer |
|---|---|
| Who is the user, and what is their problem? | A tester. Writing test cases by hand from a requirements document is slow, and negative and boundary cases get missed. |
| Which outcome improves? | Draft test cases for a feature area in minutes, not hours. Every case traces to a requirement ID. |
| Which part of the work does the AI handle? | Agent 1 supplies the analysed requirement. Agent 2 drafts the test cases. |
| How much may it do on its own? | **It only drafts.** A person reviews every case. No email at all. PR and Playwright code come later. |

## Assumptions
**T1. Input:** a requirement ID (`FR-24`) or a section (`3.5 Cart`), not free text.

**T2. Data:** 36 FRs (27 Observed, 9 Proposed) with their linked BR, NFR and GAP rows and open questions. The data is small, structured and in English.

**T3. Output:** the team's template, `docs/tc_template.xlsx` (header row only), decided by the owner on 2026-12-24.
- All 25 template columns are kept, in the template's order.
- Columns are filled by header name. Columns with no grounded value (Tester, Execution Date, Result, Defect ID, Remarks, ...) are left empty for the team.
- The agent's own columns come after the last template column: Requirement ID, Covers, Type, Why this test, Step source, Basis, Status (Draft, Blocked or Needs clarification; the template's own Status column is for Pass/Fail), Version, Notes, Review and Reviewer comment. The first columns up to Test Case No stay frozen while scrolling right.
- The mapping is in `src/testcase_agent/export.py`. Priority Must/Should/Could becomes High/Medium/Low.
- The original template file (with sample rows from another project) is git-ignored and never committed.

The first draft of the layout, replaced by the template above, was one sheet with one row per test step:

| TC ID | Requirement ID | Covers | Test case title | Type | Why this test | Preconditions | Step no. | Test step | Expected result | Step source | Basis | Status | Version | Notes | Review | Reviewer comment |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

- **Step source:** FSD, NOTE CN-x, REVIEW or ASSUMED.
- **Version:** the version of the approved analysis the case was written from.
- **Open items sheet:** it also has an **Answer** column. The PO fills it in, and `testcase_agent import` turns each answer into a context note.

- **Covers:** the acceptance criterion (AC1, AC2, ...) or linked row (GAP-04) the case tests, with its text.
- **Why this test:** why the case is needed for this requirement, so the reviewer can see the reason. It comes from the analysis (R-T06).
- **Review** and **Reviewer comment:** the reviewer fills these in. Review is one of Accepted, Edited, Rejected or Unnecessary. These columns drive the feedback loop.

- Every test step has exactly one expected result.
- Type is positive, negative or boundary.
- Status is Draft, Blocked or Needs clarification.
- A second sheet, Open items, is described below.
- A JSON copy of the same data is kept for programs (Flagship #4, a later LangGraph flow).

**T4. Operating limits:**
- runs locally with gemma4:e4b through Ollama on a 16 GB Mac
- runs as a batch job; a whole section may take several minutes

**T5. Worst harms and the rules against them:**
- An expected result that the requirement does not support. The verifier flags it.
- A test that depends on an open question (for example, the maximum quantity in FR-24). The case is written with a placeholder such as `<MAX — undecided>`, Status is **Blocked**, and Notes name the open question. No invented value.
- A test for a **Proposed** item. Basis is "Proposed" and Notes say "Not yet in the app; the expected result is the target behaviour. A failure is not a defect." Without this note, the tester would raise false defects.
- A missed acceptance criterion. The coverage check flags it.

**T6. Model limitation:** gemma4 loops or over-refuses on JSON with arrays (Flagship #1 finding). Test cases and steps are lists. Because of this:
- the model writes one test case per call
- the model writes its steps as plain numbered lines
- code parses those lines into rows

**T7. Feedback:** the reviewer marks each case as accepted, edited or rejected. This is stored for later improvement (few-shot examples).

## Who does what
- **Agent 1 (Requirement Analysis) decides WHAT to test.**
- **Agent 2 (Test Case) decides HOW to test it.**

Agent 2 gets its input from a new **`POST /analyze`** endpoint on Agent 1. It does not use `/ask`. The response has three parts:

1. **Facts (code, no LLM).** An exact lookup returns the requirement, its acceptance criteria word for word, Basis, priority, linked GAP/BR/NFR rows and open questions. This part can never refuse or paraphrase.
2. **Analysis (LLM).** A list of test conditions. Each condition has a type (positive, negative or boundary), the acceptance criterion it covers, and a one-line reason. The analysis also lists ambiguities and knowledge gaps: things a tester needs that the requirements document does not say, such as navigation, exact error text or test data.
3. **Checks (code).** The rules below are applied before anything reaches Agent 2.

`/ask` stays for questions from people. It returns prose that Agent 2 would have to parse, and it refused 5 of 46 answerable questions in the eval.

Both agents live in this repo as separate packages (`src/rag_assistant`, `src/testcase_agent`) and share only the JSON contract. A later LangGraph flow can join them without a rewrite.

## Strict rules: no unnecessary test cases
- **Positive:** one condition per acceptance criterion. Criteria that share one flow are merged into one condition.
- **Negative:** only when the criterion contains a rule that can be broken, such as a limit, required field, validation, permission or state. "Show the logo" gets no negative case.
- **Boundary:** only for ranges and limits, such as FR-24's 1..max.
- **Traceability:** every condition must name the acceptance criterion it covers and give a reason. Code drops any condition that names no criterion, and removes duplicates.
- **Cap:** at most 6 conditions per requirement. If there are more, the extra ones are flagged for a person to review, not dropped silently.
- **Nothing the LLM proposes is thrown away.** The owner decided this on 2026-12-24.
  - A condition that names no criterion of this requirement does not become a test case for it.
  - It goes to the **Open items** sheet as a suggestion, with the requirement it probably belongs to. For example, "page loads < 2 s" goes to NFR-01.
  - The tester decides whether to keep it.

## Open items and clarifications
- Statuses are **Draft**, **Blocked** (depends on an open question) and **Needs clarification** (the agent is unsure or sees a gap).
- A test case or step in doubt carries the tag `CLARIFICATION` in Notes.
- The Excel file gets a second sheet, **Open items**, with these columns:

| Item ID | Requirement ID | Test case ID | Type | Question / gap | Raised for | Status |
|---|---|---|---|---|---|---|

  - Type is one of: open question, clarification, assumed step, suggestion, conflict, knowledge gap, awaiting review.
  - Raised for is PO, developer or tester.
  - Status is Open or Resolved.

## Open questions: linked by the agent, one entry each (owner decision, 2026-12-25)
- Nobody keeps a links file by hand. The agent decides which requirements each open question affects (R-A39): code links IDs named in the question; gemma names the rest in one line per question; code adds the observed GAP rows the document links to them. When unsure it includes a requirement: a per-condition check (R-A13) then decides whether the answer really changes a result. A missed link is the worse mistake.
- Links are stored in `data/oq_links_auto.json` (a machine file), asked again only for new or changed requirements, and never removed by a re-ask. Only a person's answer settles a question.
- **All doubts in one place:** every open question of the document is ONE row in the Excel Open items sheet, in plain words (no internal question codes anywhere a person reads), at the top, listing every requirement it affects and every condition it blocks, even when it affects nothing (R-T19). One answer there becomes one note for all its requirements.
- Measured against the owner's earlier hand-made links (`evals/oq_links_golden.json`): recall 1.00 (no link missed), precision 0.25 (15 extra links, mostly oq01 to the GAP rows and oq03 to checkout rows).

## Additional context (change requests and notes)
- The product owner, a developer or a tester can add a **context note** tied to one or more requirement IDs. Examples:
  - a change request
  - an answer to an open question ("max quantity is 10")
  - an exact error text
  - a navigation path
- Notes are stored in `data/context_notes.jsonl`. Each note has an ID (CN-001), requirement IDs, author, role, date, type (answer, change request, clarification or reviewer comment), the open question it answers if any, and text.
- A note of type answer that names an open question removes that question from the requirement. The note's text is given instead.
- They are added through a CLI command and a `POST /context` endpoint.
- Agent 1 returns the notes with the facts for those IDs. The analysis uses them, and test cases cite them with their own label, such as `[NOTE CN-003, PO, 2026-12-28]`, never as `[FSD]`.
- A note that answers an open question turns the dependent Blocked cases back into Draft.
- **No test cases from assumptions.** The owner decided this on 2026-12-24.
  - If a note contradicts the FSD, the agent picks neither side.
  - No test case is written for the conflicting criterion. The conflict goes to Open items (type: conflict, raised for PO) and quotes both the FSD and the note.
  - Test cases are written again once a person resolves the conflict.
- Notes are untrusted text, like the documents. They are neutralized, and instructions inside them are never followed.

## Change request files (added 2026-12-25, owner decision)
The owner decided: a change request (CR) file is the **updated requirement**. It comes in already
business-approved, so it needs no second business approval. Agent 1 analyses it and Agent 2 writes
test cases from it after the usual analysis review.

Assumptions:
- **Upload means approved.** A CR file is uploaded only after the business has approved it.
- **Format:** a Word file with one table, one row per change: `ID` (CR-01), `Change` (Add, Modify
  or Remove), `Affects` (the requirement IDs it changes; empty for Add), `Requirement`,
  `Acceptance criteria`, `Approved by`, `Date`. CR files in free prose are left for later.
- **Precedence:** a CR beats the original document for what it changes. A newer CR beats an
  older one (by Date, then by upload order).
- **Linking:** IDs in `Affects` are matched by code. A Modify or Remove row with no known ID is
  not guessed: it goes to Open items for the Tester, who adds the ID.
- **Add** creates a requirement with the CR's own ID (CR-01), analysed like any other row.
- **Modify** replaces the requirement text and acceptance criteria of the IDs it affects. The
  facts show "changed by CR-01"; the requirement is re-analysed as a new version (R-A18).
- **Remove** marks the requirement Withdrawn: no analysis, no test cases, and an Open item that
  lists its old test cases as obsolete.
- **Two CRs that change the same requirement differently on the same date:** a conflict for the PO.
- **Provenance:** test steps resting on a CR cite it as `[CR-01]`, never `[FSD]`.
- **Delta review:** after a change, conditions for criteria whose text did not change are kept
  from the earlier review. Conditions for changed criteria are dropped and written fresh, marked
  NEW. The reviewer only has to check the NEW lines, then sets reviewed: yes. The business approved
  the requirement; the person still checks that the AI read it correctly.
- A **context note** of type "change request" is different: anyone can type one and it is not
  business-approved, so a note that contradicts the requirement is still a conflict (R-A16).
- CR files are untrusted text, like any document: same injection screen and neutralizing.

## Review gate: nothing reaches Agent 2 without a person's approval
The owner decided this on 2026-12-24.

```
Agent 1 analysis ──► data/review/analysis_review.md ──► reviewer edits, adds comment:, sets reviewed: yes
reviewed: yes ──► Agent 2 writes test cases from the REVIEWED lines; comments are context, cited [REVIEW]
reviewed: no  ──► Open item "awaiting review"; no test cases and no steps
Open item answered ──► context note (type answer) ──► requirement re-analysed ──► reviewed: no again
                   ──► after approval, test cases regenerated as the next version; the old version is kept
```

- **Review file format:** the same line format as the agent's output and the golden file.
  - Each requirement has `reviewed:`, `version:`, `fingerprint:` and `changed:` lines, then condition lines.
  - It ends with `comment:` lines for the reviewer.
  - A condition marked `clarify` in the depends field Needs clarification.
- **The reviewer is the authority.** Approved lines go through the same code rules again: traceability, Blocked, the Proposed note and Open items. They skip the LLM dependency check.
- **Fingerprint:** a hash of the requirement's facts, links, open questions and notes.
  - If it has not changed, a re-run keeps the reviewer's version and does not call the LLM.
  - If it has changed (for example, an open question was answered), the requirement is re-analysed and set to `reviewed: no`. The version goes up, and the old section is saved to `data/review/history/`.
- **The golden file (`evals/testcase_golden.md`) is the eval's answer key.** No agent ever reads it. It measures gemma's raw analysis, before any reviewer edits.

**Second review (owner decision, 2026-12-25):** the test cases Agent 2 writes are reviewed too, in the Excel Review column (Accepted / Edited / Rejected / Unnecessary), and imported before anyone runs them. Agent 2 adds steps and test data the FSD does not give, and those need a person's check.

## Steps the requirements document does not describe
- The model writes each step as a plain line tagged `[FSD]` (stated or directly implied by the document) or `[ASSUMED]` (needed to run the test, but not in the document). An example of `[ASSUMED]` is "Click the cart icon in the header".
- The verifier checks the `[FSD]` tags. A step it cannot support becomes `[ASSUMED]`.
- In Excel, an `[ASSUMED]` step gets a Notes entry: "Not in the current FSD. Upload the earlier FSD or user guide for this area to confirm."
- Each run ends with a **knowledge-gap summary**. It lists the areas with assumed steps and the document that would close each gap. This feeds the "missing documents" report planned in Flagship #1, Step 5.
- Uploaded documents must be public or demo documents only, never employer documents.

## Rules folder
- Every rule the agents follow is listed in `rules/` (see `rules/README.md`).
- Each rule has an ID and says who enforces it: code, the LLM prompt, or both.
- The team adds its own rules to `rules/team.md`. They are sent to the LLM on the next run with no code change.
- A test fails if a `[code]` rule has no code that names its ID. That way a rule that silently does nothing is always caught.

## Evals and feedback loop (Layer 3)
Each eval points to one component, so a failure says what to fix.

| Component | What can go wrong | Check | How |
|---|---|---|---|
| Facts (code) | Wrong row, missing link or open question | Golden facts for about 10 IDs | Code |
| Analysis (LLM) | Missed criterion; unnecessary condition; wrong Blocked | Criterion coverage; owner's "unnecessary" rate; Blocked matches golden | Code + owner |
| Rules (code) | A rule is not applied | One unit test per rule (`tests/test_analysis.py`) | Code |
| Dependency check (LLM) | Blocks too much or too little | Precision and recall of Blocked against the golden set | Code |
| Test cases (LLM) | Expected result not in the FSD; invented step | Verifier per step; RAGAS faithfulness | LLM judge (weak evidence) |
| End to end | Cases the tester would not accept | Accepted / Edited / Rejected / Unnecessary from the Review column | Owner |

- **Golden set:** the owner writes the expected conditions and test cases for about 10 requirements, in `evals/testcase_golden.jsonl`. The set covers Observed and Proposed rows, rows with and without open questions, a BR row and a GAP row.
- **RAGAS:**
  - Faithfulness: is every expected result supported by the requirement facts?
  - Answer relevancy: does the case test its requirement?
  - The context is the facts and linked rows; the answer is the test case.
  - It runs with gemma as the judge, so the score counts only as weak evidence and is reported beside the owner's review.
  - If RAGAS is too slow or cannot parse gemma's output, the README will say so.
- **Feedback loop:**
  - The reviewed Excel file is read back in, and every Review value is stored with the trace in `data/testcase_feedback.jsonl`.
  - A report shows the acceptance rate by condition type and by rule, and lists the rejected and unnecessary cases.
  - Accepted and edited cases become few-shot examples later (Layer 5). That happens only when the report shows a need.
- **Traces:** one JSONL line per requirement (`data/traces/analysis-*.jsonl`) holds the raw model output, the parsed conditions, every code correction (warnings) and the time per step. Eval runs write to `data/eval_traces/` so they are not counted as real use.

## Domain view (added 2026-12-25, owner decision)
- **T7. Domain:** this project is e-commerce. The checklist `domains/ecommerce.md` holds generic, public points (no employer material). Claude wrote the first version; testers keep adding their own expertise. The file is picked by `DOMAIN` in config, so a banking project needs only `domains/banking.md`.
- **Where:** after the review gate, before test cases are written.
- **What it does:** it flavors test data, preconditions and wording of the test cases that come from the requirements. Gaps and conflicts it finds go to Open items, raised for the **PO**.
- **What it never does:** add a test case outside the requirements, or supply an expected result (R-D03). Rules R-D01 to R-D07 are in `rules/domain.md`.

## Coverage report (added 2026-12-25, owner decision)
- After every `generate`, a separate Excel `output/coverage-<stamp>.xlsx`: Summary, Requirements, Criteria sheets.
- Level 1 (every FR/BR/NFR analysed, reviewed, tested) and level 2 (every acceptance criterion has a test case) are counted by code. Level 3 (the right test ideas) stays with the reviewer and the golden set.
- An uncovered criterion becomes an Open item for the Tester (R-A29). It never blocks the review gate.

## Cycle fixes (2026-12-25)
After a full walk-through: stable Open item IDs and a register across runs; answers saved with their questions; reviews carried forward on re-analysis (R-A32); reviewer decisions reused (R-T16); one Open item per open question; assumed steps go to the Tester; linked GAP rows need a condition (R-A30); a check that each test case tests its condition (R-T15); list-style criteria split (R-A31); a rules stamp on approvals (R-A33); repeatable runs through a reply cache; `testcase_agent next`; the API runs the same gate. Details are in the README.

## Success measures
- 100% of cases trace to a real requirement ID.
- 0 invented values for open questions. Every case that depends on one is Blocked.
- 100% of cases for Proposed items carry the Proposed note.
- Every acceptance criterion has at least one test case.
- The owner marks no more than 10% of cases as unnecessary.
- 100% of steps carry an `[FSD]` or `[ASSUMED]` tag, and every `[ASSUMED]` step carries the upload note.
- The owner accepts at least 70% of cases with no or minor edits, on a golden set of about 10 requirements written by hand. If this is not met after the prompt fixes, the model options in the README apply.

## Out of scope for version 1
Email, PR, Playwright code, running tests, agent loops, cloud LLMs (allowed since 2026-12-25 with a client's key). (LangGraph was on this list; the owner added it on 2026-12-25 for the control flow of all three agents.)
