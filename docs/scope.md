# Scope: RAG Knowledge Assistant (Flagship #1)

Written 2026-12-24 from the owner's Step 0 answers. Design framework: `Design_System.md`, Layer 1.

## Why this exists
The aim is a faster software testing life cycle (STLC): a more productive testing team that ships sooner. This project covers **requirement analysis**. Its structured output is the input for the test-case creation agent (Flagship #2). Flagship #4 tests both.

## Scoping questions
| Question | Answer |
|---|---|
| Who is the user, and what is their problem? | The whole delivery team: testers, developers and the product owner. They need exact answers from the requirements document and today they search a long Word file by hand. |
| Which outcome improves? | Faster correct answers. The time to a correct, cited answer drops from minutes to seconds, with no invented answers. |
| Which part of the work does the AI handle? | It answers questions and writes summaries from the requirements, with ID and section citations. |
| How much may it do on its own? | It reads and logs feedback. It answers, and it records user feedback and unanswered questions. It changes no documents and takes no other actions. |

## Assumptions
**A1. Users:** testers, developers and the product owner. Each group asks a different kind of question, and the golden question set must cover all three.

**A2. Data:** version 1 holds only `docs/Shop_demo_app_software_requirements.docx`. It is in English, mostly tables, and changes rarely. Later documents number in the tens, not thousands. Word files come first; PDF and Markdown come afterwards.

**A3. Input types:**
- exact IDs ("What is FR-24?")
- lists and summaries ("Which checkout items are only Proposed?")
- follow-up questions that rely on the previous turn
- plain-language questions ("Can I check out with an empty cart?")
- requirement-analysis requests whose output feeds Flagship #2

**A4. Output contract:** every answer is also returned as structured data that a program can read. It holds the answer text, a status (answered, undecided or out of scope), and citations. Each citation has the ID, section, Basis, acceptance criteria, priority and related GAP IDs. Flagship #2 and #4 depend on this contract.

**A5. Operating limits:**
- runs locally on a 16 GB Mac with gemma4:e4b through Ollama
- 1–5 users, served one at a time
- an answer within 30 seconds is acceptable
- no cost per question and no cloud LLM by default (changed 2026-12-25: a client may switch on Claude or OpenAI with their own key, see README)

**A6. Action risk:**
- The worst harm is a wrong answer:
  - stating a Proposed item as observed fact
  - inventing an answer to an open question
  - citing the wrong ID
  Any of these leads to a wrong test or a wrong build.
- Logging feedback is low risk.
- Never allowed: editing or deleting documents, calling external services, or following instructions found inside documents or questions.

## Success measures
- **Retrieval:** the expected ID is in the top 5 results for at least 90% of the golden questions (the target is to be confirmed after the first baseline).
- **Answer rules:**
  - 100% of answers about Proposed items say they are proposed.
  - 100% of open questions are reported as undecided.
  - No cited ID is missing from the retrieved chunks.
- **Speed:** the median answer arrives within 30 s on this Mac.
- **Human check:** the owner checks a sample of answers by hand. LLM-judge scores count only as weak evidence.

## Out of scope for version 1
Taking actions; authentication; multiple users at the same time; cloud LLMs; GraphRAG; agent loops; generating test cases (that is Flagship #2).

## Approval
The owner approved this scope and the architecture on 2026-12-24. Plain-language questions are in scope, so vector search stays.
