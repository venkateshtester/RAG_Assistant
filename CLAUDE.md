# RAG Knowledge Assistant (Flagship #1)

## Who I am
- ~8 years in test automation (Java, Selenium, Playwright). Now moving into Python and AI engineering.
- I know programming. Python syntax, OOP and type hints are still new to me, so compare with Java where it helps.
- I work on a Mac. Give macOS commands.
- Goal: learn AI engineering by building this, and show it publicly as an interview project.

## How to mentor me
1. Explain the topic first, in plain words.
2. Give small check problems and wait for my answers.
3. Then teach the lesson, then give exercises.
- When you give examples, use this order and label each: 1) classic, 2) AI use case, 3) everyday, 4) test automation, 5) fixed version of any bug shown.
- One step at a time. Stop after each and wait for me.
- Explain every file and function you add. Let me write the small, important parts myself.
- Keep it lean. No extra features or frameworks before they are needed.

## Design rule (always, before building any AI agent or system)
Follow my Obsidian note `AI Roadmap/AI engineering system design.md`. Read it if you can reach the vault; the summary below covers it. Work through the layers in order, and trace every component back to a written assumption.

1. **Scope and assumptions.** Who is the user and what is their problem? What outcome improves? Which part of the work does the AI handle? How much may it do on its own? Then write assumptions on data, input types, operating limits and risk of actions.
2. **Architecture (KARC).**
   - Know: parse, chunk, embed; hybrid search (vector plus BM25) and a reranker. No GraphRAG unless evals show a need.
   - Act: least-privilege tools, limited damage if one misfires, limited retries then hand over to a person. Treat user messages, documents and tool output as untrusted.
   - Remember: working, semantic, episodic, procedural. Use only what the assumptions justify.
   - Coordinate: start with one agent or pipeline, with hard limits on steps, retries and time.
3. **Observe.** Log inputs, outputs, retrieved chunks, tool calls, retries, time per step and cost. Each eval must point to a component. Code checks for objective things, LLM judges with clear rubrics for subjective ones.
4. **Production.** Scale, speed, reliability, fresh data, security and audit trail. Say what is needed now and what is deliberately left out.
5. **Optimize.** Find the bottleneck first (speed, cost, quality, failure pattern). Extra complexity, including multi-agent, has to be earned.

## What we are building
A FastAPI service that loads documents, answers questions from them with citations, and measures its own accuracy.

## Stack
- LLM: **gemma4:e4b through Ollama, running locally, is the default** for every LLM job. A client may use Claude or OpenAI with their own key for all agents (owner, 2026-12-25). Cloud stays off until `LLM_ALLOW_CLOUD=yes`.
- Every model call goes through `make_client()` in `rag_assistant/providers.py` (choice, masking, budget). Never create a model client anywhere else.
- Set `num_ctx` explicitly (start at 8192). Ollama's default can be too small and cut off retrieved text without an error.
- Embeddings: Sentence Transformers, `BAAI/bge-small-en-v1.5`. Keep chunks under its 512-token limit.
- Vector store: Chroma, local.
- Python with `uv`, FastAPI, pytest. Write plain Python first; suggest LangChain or LlamaIndex only with a clear reason.
- Check the current official docs before using Ollama, Chroma or RAGAS APIs.

## Documents
`docs/Shop_demo_app_software_requirements.docx`: requirements for a public demo shop (shop.qaautomationlabs.com). It is the only source for now.

What matters about this document:
- It is mostly tables. Make one chunk per table row, and repeat the column names and section heading in each chunk.
- Keep the ID (FR, BR, NFR, GAP) as metadata. Cite ID and section.
- Keep the Basis value. An answer about a "Proposed" item must say it is proposed, not seen in the app.
- Acceptance criteria and gaps are linked (for example FR-24 and GAP-04). Retrieval should bring back both.
- It has open questions. The assistant must say they are undecided and not invent an answer.
- It is small enough to fit in one prompt. After Step 3, compare RAG with sending the whole document, and note the result in the README.

Never add employer or personal documents to this project.

## Existing work
If `ingest.py` and `query.py` (my "second brain" POC, vectorless RAG) are in this folder, read them first and tell me what to reuse.

## Steps
**Step 0, before any code.** Take me through Layer 1 as questions, then write my answers to `docs/scope.md` (one page). Propose the architecture from it and wait for my OK.

Each later step has an AI layer. Build both.

1. **Ingest and chunk.** Start with the Word file, including its tables; other formats later. Split by section and table row and keep source, title, date and author.
   AI layer: the LLM flags useless chunks (too short, mostly headers or footers) and we filter them out.
2. **Semantic search.** Embed the chunks and store them in Chroma. Add BM25 keyword search (IDs like FR-24 need exact matching) and a reranker, and measure what each adds.
   AI layer: test retrieval on 50 questions, each with its expected ID (is that ID in the top results?) and fix weak spots.
3. **Cited answers.** Answer only from retrieved sections and cite document and section. Below a confidence threshold, reply "This question is outside the available knowledge base."
   AI layer: a second LLM call checks that each claim is supported by its citation and flags failures.
4. **Measure accuracy.** About 50 question-answer pairs to begin with (grow to 100 when more documents are added), scored with RAGAS (faithfulness, answer relevance, context use), tracked over time.
   AI layer: a weekly report on the trend and the likely causes of failures. (Dropped by the owner on 2026-12-24.)
5. **Chat UI and admin.** Follow-up questions work; add and remove documents; see most-used ones; mark authoritative sources.
   AI layer: a monthly report of unanswered questions, showing what documents are missing.

## Testing rules
- Unit tests must not call the real model: fake `LLMClient`.
- Measure retrieval with plain code (is the right chunk in the top k?) before using any LLM judge.
- A small local model judging its own answers is weak evidence. Have me check a sample by hand, and say so in the README. RAGAS may also be slow or fail to parse its output with a local model; tell me if that happens.

## Start here
Ask me these and wait for my answers:
1. I ask "What is the maximum quantity per item?" The document lists this as an open question. What should the assistant reply?
2. A chunk holds only the text of one table row, without the column names. What is lost?
3. The assistant finds FR-06 and answers "Signed-out users are blocked." What is wrong with that answer?

Then begin Step 0.

## Progress
At the end of each session, update this section with what is done, what is next and open questions. If an Obsidian tool is available, also add it to `AI Roadmap/Daily Log/YYYY-MM-DD.md`.

- 2026-12-24: project chosen; nothing built yet.
- 2026-12-24 (later): scope approved (`docs/scope.md`; plain-language questions in scope; output is a JSON contract for Flagship #2). Built Steps 1–3:
  - Step 1 `ingest.py` (101 chunks: 90 table rows, 7 paragraphs, 4 open questions; Basis, priority, severity, linked IDs as metadata), `llm.py` + `config.py` (LLMClient over Ollama HTTP, FakeLLMClient, num_ctx 8192, num_predict 1024, refuses truncated prompts/replies), `junk_filter.py` (gemma flags, a person decides in `data/junk_flags.json`; 0 flagged on this clean file).
  - Step 2 `index.py` + `retrieve.py` + `query_plan.py`: Chroma + bge-small, BM25 with ID-aware tokenizer, RRF, ID lookup, link expansion, bge-reranker-base (MiniLM was worse), list filters added after search results. Retrieval eval (`evals/retrieval_eval.py`, 50 golden questions in `evals/golden.jsonl`): recall 0.80 → 0.86, MRR 0.79 → 0.83.
  - Step 3 `answer.py`: cited answers + per-sentence verifier + JSONL traces; `evals/answer_eval.py`.
  - Findings for the README: reranker score cannot set the refusal threshold (overlaps); gemma4 JSON schemas need free text first, decision last, no arrays (else blank-line loop or over-refusal); verifier caught check problem 3 (FR-06 stated as fact).
  - Answer eval (50 questions): out-of-scope refused 4/4, open questions undecided 4/4, no invented citations, 5/46 false refusals (4 are retrieval misses on plain-language wording), code added the "proposed" note 11 times, median 7.9 s. Owner hand-checked 10 answers: all correct.
  - Feedback loop: `cli.py` (chat + y/n rating), `feedback.py` (data/feedback.jsonl, linked by request_id), `report.py` (unanswered questions with closest chunks, thumbs down, unverified answers → data/reports/). Eval runs trace to data/eval_traces so reports count real use only.
  - Injection smoke test 7/7 blocked; ingest screen quarantines rows that address the AI; tags neutralized; Basis check covers IDs named in the question.
  - Query rewriting (`rewrite.py`): retrieval recall 0.86 → 0.88 (plain 0.77 → 0.82), but answer false refusals 5 → 6 and +2 s per question. Not yet earned; owner to decide on/off.
  - FastAPI (`api.py`: /ask, /retrieve, /feedback, /health), unit-tested; not yet run against the real model.
  - RAGAS script (`evals/ragas_eval.py`, eval dependency group) written, not run. Whole-document baseline (`answer_eval.py --mode full`) written; run stopped before finishing.
  - README written; first push to github.com/venkateshtester/RAG_Assistant.
- Next: run the whole-document baseline and RAGAS, real API smoke test, fix answer-prompt false refusals (q20–q22 have the right chunk), decide on query rewriting, then Step 5 (follow-ups, UI, admin, monthly missing-documents report).
- 2026-12-24 (Flagship #2 start): scope for the Test Case Agent approved in `docs/scope_testcase_agent.md` (#1 = Requirement Analysis Agent decides WHAT to test, #2 decides HOW; Excel output with Open items sheet; context notes; no test cases from assumptions; no email). Step 1a done: `requirements.py` (FactsLookup: ID or section → facts, linked rows, open questions via `data/open_question_links.json`) and `POST /analyze` (facts only), 9 new tests.
  - `data/open_question_links.json` saved (oq02 → FR-24, GAP-04; oq04 → BR-05, GAP-06, FR-29; oq01/oq03 block nothing).
  - Step 1b done: `rules/` folder (README, analysis.md R-A01..R-A28, test_cases.md planned R-T01..R-T07, team.md) loaded by `rules.py`; `analysis.py` (gemma writes `C | type | covers | condition | why | depends` lines, code applies [code] rules, R-A13 LLM dependency check, JSONL trace); `/analyze` returns conditions + open items (facts_only flag). 134 tests; a test fails if a [code] rule has no code naming its ID.
  - Real-run findings: gemma first left "the maximum" conditions as Draft (fixed by R-A28 + example); first dependency check over-blocked (1 and 0 for FR-24), fixed with "would a realistic answer change the result?" wording. FR-24 now right. Owner decided (R-A14): questionable cases are never settled by the agent; they stay Blocked/Needs clarification, each listed in Open items with its ID in Notes (BR-05 C1–C5 stay Blocked). FR-23 got 3 positives for AC1 (R-A20 not always followed).
  - Golden set drafted by Claude in `evals/testcase_golden.md` (10 requirements); owner reviewed 7 (FR-23, FR-13, FR-28 still `reviewed: no`). The agent never reads it (answer key).
  - Review gate built (owner decision): `notes.py` (context notes, CLI + `POST /context`; answer notes remove their open question, R-A15), notes and CONFLICT lines in the analysis (R-A16), `review.py` (data/review/analysis_review.md; reviewed: yes required for Agent 2, R-A17; fingerprint → re-analysis as next version, old kept in history, R-A18; reviewed lines re-checked by code only, R-A19). CLI: `python -m rag_assistant.review analyze|status`. 147 tests.
  - First real review file: FR-24, FR-06, FR-22, FR-26, BR-07 (all reviewed: no). FR-22 over-generated (6 conditions vs 2 golden, incl. "negative quantity calculated correctly", which contradicts FR-23).
  - Owner reviewed FR-24, FR-06, FR-26 (comments on the reviewed: line; parser now accepts that). FR-22, BR-07 left unreviewed.
  - Analysis eval (`evals/analysis_eval.py`, 7 golden reqs): criterion recall 0.93, 45% extra conditions (FR-22), status agreement 0.83, blocked recall 0.22; word-overlap matcher undercounts (hand check in results/_review.md).
  - Agent 2 built (`src/testcase_agent/`: generate, export, feedback, `python -m testcase_agent generate|import|report`; rules R-T01..R-T14): one test case per approved Draft condition, steps tagged FSD/NOTE/REVIEW/ASSUMED, R-T07 support check, R-T14 contradiction check on ASSUMED steps (caught FR-06 step "shop page displayed" to a signed-out user), Blocked → no steps. Excel: Test cases + Open items (Answer column) sheets. Import: Review column → data/testcase_feedback.jsonl; answers → context notes. 163 tests.
  - RAGAS on test cases (`evals/testcase_ragas.py`): faithfulness 0.79, relevancy 0.86, 5 min 20 s for 7 cases; one clear false 0.0 (weak evidence).
  - README section for Flagship #2 part 1 written.
  - Excel now follows the owner's template `docs/tc_template.xlsx` (header-only copy of `docs/TC template.xlsx`, which is git-ignored because its sample rows come from another project): 25 template columns by name, agent columns after them. 165 tests.
  - Fixed verifier false flag: R-T07 now also sees the approved condition (was missing); `evals/verifier_eval.py` 15/18 → 54/54 (2 rounds), trap with invented extra still caught. Also removed stray literal backslashes from Agent 2 prompts. Latest Excel: output/testcases-2026-12-24-2042.xlsx (5 Draft, 2 Blocked, 2 real contradictions flagged). 167 tests.
  - Agent columns renamed to the owner's words (Status, Notes); first 5 columns frozen (F2). Latest: output/testcases-2026-12-24-2044.xlsx. docs/testcases-2026-12-24-2014.xlsx is an old pre-template copy.
  - Next: owner reviews the Excel (Review column) and answers Open items; clarify FR-06 comment "we need to add signin"; review FR-22, BR-07 and golden FR-23/FR-13/FR-28; commit. Later: Playwright code (#2 step 3), LangGraph only if earned.
  - Old next (superseded): owner writes the golden set (`evals/testcase_golden.jsonl`, ~10 requirements); then Agent 2 (steps, Excel with Why column and Review columns, Open items sheet).
- 2026-12-25: domain view added (owner: project is e-commerce; flavor only, no out-of-requirement test cases, gaps go to the PO). `domains/ecommerce.md` (15 points, D-EC01..15, written by Claude, testers extend it), `domains/README.md`, `rules/domain.md` (R-D01..R-D07), `src/testcase_agent/domain.py` (load, section matching, DomainCheck), flavor + `DOMAIN |` line in `generate.py`, `--domain` CLI flag (`none` = off), `DOMAIN` in config. 176 tests. Real run FR-24/FR-06/FR-26: 1 domain gap (D-EC02), flavor mostly wording; used-points line in 1/5 cases. Next: owner reviews the domain flavor in output/testcases-2026-12-25-1115.xlsx (vs -1116 without); maybe a small domain eval.
- 2026-12-25 (later): coverage. R-A29 (uncovered acceptance criterion → Open item for Tester, not a block) in `apply_rules`; `src/testcase_agent/coverage.py` writes a separate `output/coverage-<stamp>.xlsx` after every generate (Summary / Requirements / Criteria; linked rows shown as Context, not counted). 181 tests. First report: 5/54 analysed, 3 reviewed, 3 criteria 2 covered 1 waiting. Draft count varied 5 → 3 between identical runs (verifier instability). Next: analyse more requirements (49 not analysed); finish golden FR-23/FR-13/FR-28 for level-3 coverage.
- 2026-12-25 (gap review): fixed 13 gaps in the Agent 1/2 cycle (README "The cycle, after the gap review"). New: stable Open item IDs (`item_id`), `testcase_agent/register.py`, `CachedLLM` (+ `--fresh`), `carry_forward` + `closest_criterion` in review.py, `store_decisions`/`read_edited` in feedback.py, R-T15 check, `next` command, API /review/analyze, /review/status, /generate. Rules R-A30..R-A33, R-T15..R-T17. 195 tests. Re-analysed FR-24, FR-06, FR-26, FR-22, BR-07 to v2 (one-time: criteria now in the fingerprint); all at reviewed: no; v1 kept in data/review/history/. Next: owner re-approves the v2 sections (fix FR-24-C6 "100,000 is accepted" -> "rejected"), then generate.
- 2026-12-25 (change requests): owner decided a CR file is the updated requirement, upload = business-approved; a person (not the agent) confirms whether a CR answers an open question; test cases get a second review in the Excel before use. Built: CR table ingest (`CR-xx` IDs, change/affects/change_date metadata, Basis Proposed), sample `docs/CR_demo_shop_changes.docx` (invented; indexed), FactsLookup applies CRs (R-A34 modify/newest wins, R-A35 withdrawn, R-A36 open question → Tester item, R-A37 bad row / same-day conflict), review sections record criteria and drop lines for changed criteria (R-A38), Agent 2 cites `[CR-02]` (R-T18), coverage shows Withdrawn and CR-added rows. README: CR section, two reviews, known limits. 218 tests. Real run: FR-24 → v3 (5 old AC1 lines dropped, 5 NEW for 1–10), CR-01 v1, FR-13 withdrawn. Next: owner reviews FR-24 v3 (fix kept GAP-04 line "100,000 is accepted" → rejected; move 0/11/0.5 lines to AC2; decide whether CR-02 answers oq02), CR-01 and BR-07, then generate; commit.
- 2026-12-25 (open questions): owner dropped the hand-made links file. `oq_links.py` (R-A39): the agent links questions (code IDs + one gemma `AFFECTS` line per question + code adds requirement→GAP links; inclusive; incremental; links only grow) into `data/oq_links_auto.json`; old file is now the answer key `evals/oq_links_golden.json`; `evals/oq_link_eval.py` recall 1.00, precision 0.25. Excel Open items: one row per open question (ID OQ02, R-T19), answers become one note for all linked IDs. FR-06 re-analysed to v3 (new oq03 link; C1 stayed Draft) and needs re-approval. R-A40: review sections record their open questions; kept lines get the dependency check against newly linked ones. 229 tests.
- 2026-12-25 (whole document): `analyze all` / `generate all` (FR, BR, NFR, CR-added = 55; GAP rows via their requirement); review file saved after each requirement; a requirement whose model calls all failed is not saved (retried next run); progress line per requirement. 232 tests. 45 of 55 still to analyse.
- 2026-12-25 (plain words): owner: no internal question codes (oq02) anywhere a person reads. Review lines end `blocked: <question>` (parsed back by text; plain `blocked` works with one open question), notes and Open items use the question text, question rows get one stable ID (OI-xxxxx) for all requirements, the import finds questions by item ID (JSON next to the Excel). Review file converted in place (approvals kept, 23 approved). Answers go only through the Excel Answer column. 232 tests. Not changed: rule files (changing them marks approvals stale), RAG chat citations still show [oq02].
- 2026-12-25 (eval advisor): `eval_advisor.py` says which evals to run and why (agent files, model, golden set, new document, reviewer corrections ≥30%); FIX FIRST when the answer key is stale (golden FR-24 changed by CR-02, FR-13 withdrawn, 3 unreviewed). Every eval records a stamp in `evals/results/eval_stamps.json`; `testcase_agent next` shows a summary line. 239 tests. No eval has a recorded stamp yet: first runs set the baseline.
- 2026-12-25 (one-command update): `testcase_agent update <xlsx> --author --role` (`src/testcase_agent/update.py`): Resolved answers -> notes -> re-analysis -> previously approved sections approved again by the command unless a new CONFLICT -> updated test cases written into the same Excel (`export.update_excel`, other rows and Review values kept; backup in output/history/). Trial run on a copy (data restored after): 8 requirements re-analysed in 42 s; FR-24 held (answer 100 vs CR-02 1-10); the other 7 were never approved. 246 tests. Owner's 3 answers are NOT imported yet: the owner runs update on output/testcases-2026-12-25-1328.xlsx.
- 2026-12-25 (short review file): analysis_review.md now shows reviewed / changed / C1.. lines / GAP, CONFLICT, IDEA, QUESTION, MISSING each with an answer: line / comment:. Bookkeeping in analysis_review.meta.json. Answers under items -> reviewer comments for Agent 2; under QUESTION -> answer note (`import_review_answers`, run by `review analyze` and `testcase_agent update`). Converted in place, approvals kept. 252 tests. FR-24 v4 waits: CONFLICT on C1 (100,000 accepted vs 1-10).
- 2026-12-25 (update sees review edits): generate/update store a review_hash per requirement in the JSON; update re-generates any approved requirement whose lines, comments or answers changed since. 253 tests. Owner's FR-24 v4 is in the Excel; owner answered CONFLICT "accept 100,000" (contradicts CR-02 1-10 and C5 "11 rejected": flagged to owner).
- 2026-12-25 (review answers -> Open items): answers under GAP/CONFLICT/IDEA/MISSING/QUESTION in the review file now mark the matching Excel Open items Resolved with that answer (`update.apply_review_answers`, also in generate; register updated). The '11 is rejected' case the owner saw was from the 14:29 run (C5 deleted before the 14:32 run). Ran update: FR-24 now 5 cases, 4 items Resolved from the review file. 255 tests.
- 2026-12-25 (coverage stays current): `update` rebuilds the paired coverage report (`update.refresh_coverage`, old one to output/history/). Current report: 25 requirements with test cases, 39 criteria, 29 covered, 7 waiting, 3 not covered (FR-09 GAP-01, FR-19 GAP-08, FR-20 GAP-09). 256 tests.
- 2026-12-25 (Agent 3, script generator): scope `docs/scope_script_agent.md`, rules `rules/scripts.md` (R-S01..R-S22), code `src/script_agent/`, Playwright project `automation/`. `python -m script_agent check|generate`. Owner chose a two-case trial: TC-FR01-01 (valid) and TC-FR01-02 (wrong password), both marked Automation = Yes. Both pass; 4 runs gave identical scripts; both fail when the credentials are swapped. README results added. Not committed. Next: owner reviews the two scripts, commit, then reviewer tags (build step 2). Not tried: cart, filter, search, product cases; Claude/OpenAI with a real key.
- 2026-12-25 (LangGraph): owner asked for LangGraph in all 3 agents. Control flow of `Assistant.ask`, `Analyzer.analyze_one`, `TestCaseAgent.one` and script_agent `build_graph` is now a graph; nodes reuse the old code, public methods unchanged, `GRAPH_LIMITS` = 15 steps. Old vs new output identical on recorded replies (71 test cases, 5 questions, 4 analyses) and on Agent 3's two scripts. `tests/test_graphs.py`; 292 tests. Pushed to main (cb5a621), with `docs/agent_flows.md`. Not used: checkpoints/interrupt for the review gate (possible next step), LangChain wrappers.
- 2026-12-25 (Agent 3: PR, reviews, learning): `pr.py` (draft PR via the GitHub API, preview by default, `--open` / `generate --pr` need GITHUB_TOKEN), `learn.py` (tags accepted/minor-edit/rewrite, original vs corrected, library rebuilt every 50 tags, at most 3 examples per question), `weekly.py` (code counts, model suggests). Runs recorded in data/script_runs/runs.jsonl; the two older scripts have no record, so run `generate` before tagging them. Rules R-S23..R-S28; 312 tests. Trial in a scratch copy only. Finding: TC-FR01-01 is unstable (script in 2 of 7 runs, else a question about the "Logout" check), same with the old code. Next: owner creates a token and opens the first real PR; fix the Logout check; mark more test cases.
- 2026-12-25 (harness for client keys): `rag_assistant/providers.py` = one model layer for all agents (Ollama, Claude, OpenAI; JSON schema sent to both cloud APIs), `Guard` (masks logins and keys, stops at LLM_MAX_USD 2.00 / LLM_MAX_CALLS 500 per command, spend line in every command, `data/llm_usage.jsonl`), `RunStopped` (not an LLMError: stops the run, work so far kept), cache key now holds the real model name. `.env.example` is the template. `evals/compare_models.py` runs the same evals per model. Fixed: analysis_eval, verifier_eval and testcase_ragas had been broken since `load_oq_links` was removed. 335 tests; cloud clients tested with the real SDKs against a local fake server, never with a real key. No checkpoints: Agent 1 saves per requirement, Agent 2 replays saved replies. Next: run the comparison with the client's keys; fix the golden set first (FR-24, FR-13, 3 unreviewed).
- 2026-12-25 (Agent 3 speed and prompt caching): 10 cases 410 s -> 255 s, 3 -> 6 passing (scratch copy, gemma). Waits poll the page; one growing conversation per page (`Explorer.news`, `ask_about_page`; `chat(..., history=)` in every client); typing steps checked by code (R-S29); unchanged cases only run again, `--fresh` rewrites (R-S30, graph node `rerun`); steps that do something are never skipped (R-S31). Two false passes fixed (box visible all along; filter never clicked). Caching on Claude (`cache_control`) and OpenAI (breakpoints), cached tokens counted and priced (`PRICES` has a third value). 351 tests. Cloud caching never tried with a real key. Agent 3 has no eval with an answer key yet. Next: that eval; styled checkboxes (click the label); the search step that types but does not search; commit.
- 2026-12-25 (docs cleanup): README cut from 664 to about 130 lines; results and lessons condensed into `docs/findings.md`; `src/README.md` merged into the README; adding a document is now in `docs/agent_flows.md`. Older notes above that name README sections mean the old README (copy in output/history/, local only).
- 2026-12-25 (Agent 3 eval): `evals/script_eval.py` + answer key `evals/script_golden.json` (16 cases: 8 script, 4 question, 4 traps; Claude's draft, all `reviewed: false`). Verdicts by code, plus a sabotage check (key action taken out, script must fail). Runs in a copy of `automation/`. In the eval advisor and `compare_models.py --evals script`. `--runs N` for stability, `--only` records nothing. First run (gemma, 509 s): right 12/16, FALSE PASS 2 (D03, D04: the check follows the page, not the expected result), safe miss 2 (S07 styled checkbox, D01). Next: fix the two false passes, owner checks the key, then `--runs 3`.
- 2026-12-25 (Agent 3 false passes fixed): `src/script_agent/match.py` + `Explorer.differs`: a check must agree with the expected result (R-S32; code for quotes, named pages via `page_words` in conventions.json, numbers; else gemma answers SAME/DIFFERENT), label click for styled checkboxes (R-S33), whole-text check when the new text is part of the old (R-S34, `Check.exact`). `evals/check_match_eval.py`: tuned pairs 42/42, new pairs 54/60. script_eval, 2 runs: right 32/32, FALSE PASS 0, traps 8/8 (same 16 cases it was fixed against; key still a draft). Agent 1 golden key updated from CR-02, CN-001, CN-003: FR-24, FR-29, BR-05 changed, FR-15 replaces FR-13; all `reviewed: no`, so blocked recall 0.00 was an outdated key, not an agent error. 388 tests. Next: owner approves the golden entries (FR-24, FR-15, FR-29, BR-05, FR-23, FR-28) and the 16 script answers; decide FR-24 "accept 100,000" vs CR-02 1-10; add new script cases to the key; fewer Open items (146 open).
- 2026-12-26 (external review of the repo): done: status Incomplete for scripts with an unchecked step (R-S35), every part of an expected result needs a check (R-S36, `match.unchecked`, `COVER`), proof run without the last action (R-S37, graph node `prove`), a move to another site is blocked before the request (R-S38, `stay_on_site.cjs`), `evals/page_injection_eval.py` (21/21 resisted). script_eval has 18 cases (S09, Q05 new, drafts): 35/36, false pass 0, S07 unstable (safe miss). 399 tests. Avoided for now: LangGraph checkpointer and async jobs (1-5 users, pauses already live in the review file and Excel), one output format per provider (first run compare_models with a real key), Jira connectors and OpenTelemetry (no user). Next: owner checks the 18 answers; S07: show gemma what is new on the page in the first question.
- Open: memory is tight on 16 GB (gemma 9.3 GB + torch models).
