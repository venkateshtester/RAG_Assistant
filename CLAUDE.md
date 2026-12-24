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
- LLM: **gemma4:e4b through Ollama, running locally.** It does every LLM job in the app. Do not add a paid or cloud LLM API.
- Put all model calls behind one `LLMClient` class, with the model name in config, so it can be swapped later.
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
- Open: memory is tight on 16 GB (gemma 9.3 GB + torch models).
