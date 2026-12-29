# Scope: documents whose requirements are use cases (all agents)

Asked for by the owner on 2026-12-29, for a client whose documents have headings such as `UC-AB-002: Account Settings` instead of table rows with an ID. The assumptions are Claude's, made without seeing the client's files, and need a check on a real one. Code: `src/rag_assistant/usecases.py`, `src/rag_assistant/ids.py`. Rules: `rules/use_cases.md`. This is a new kind of input for existing agents, not a new agent.

## Layer 1: scope
| Question | Answer |
|---|---|
| Who is the user, and what is their problem? | A tester whose documents describe use cases. Agent 1 found no requirement in them, so it could not start. |
| Which outcome improves? | The same flow works for these documents: analysis, test cases, coverage, retest, chat. |
| Which part of the work does the AI handle? | Nothing new. Code finds the use cases, views, rules and pictures. |
| How much may it do on its own? | Decide which heading is a requirement. It prints the list, and a person checks it. |

## Assumptions
- **U1.** A use case is a Word heading that starts with a number such as `UC-AB-002`, `UC-CD-06` or `UC-01`.
- **U2.** Its views are headings below it with the word "view", or an action such as create, delete or approve.
- **U3.** A rule is a table row, a list item, or a sentence with a word such as must, only or maximum. Other sentences are context.
- **U4.** A batch job document has "batch" or "job" in its file name or title, and one top heading per job.
- **U5.** An ID is used in one loaded document only.
- **U6.** Client documents are confidential: git ignores them, and nothing goes to a cloud model unless that is switched on.
- **U7. Worst harm:** a rule that is missed without a word. So every load says what it could not read, and a clash of IDs stops the load.

## Layer 2: architecture (KARC)
- **Know:** one chunk per rule, as before. The chunks of a view carry its ID, and Agent 1 gets them together. A view with more than 6 rules becomes several requirements. (U3, U7)
- **Act, Remember, Coordinate:** no change. No new model call and no new graph node.

## Observe
- `uv run python -m rag_assistant.ingest <file>` lists what became a requirement.
- `tests/test_usecases.py`. To try it by hand, `evals/usecase_sample.py` writes two invented documents.
- First run with gemma on the invented documents (2026-12-29): all 7 requirements found and both pictures linked. Most conditions were right. Wrong ones that a reviewer must catch: "a Phone number with 16 digits is accepted" (the limit is 15), and an error for an empty optional field.
- The check that compares a screen message with the rules: 29 of 30 invented pairs right, 12 of them new.

## Left out on purpose
- **A second version of the same document next to the first** (Phase 1 and Phase 2 with the same IDs): the load stops and says so. Which one counts is a person's decision.
- **Links from one use case to another:** the text is there, but the other use case is not pulled in.
- **Text boxes, drawings, tracked changes and content controls:** reported, not read.
- **An eval with an answer key:** needs a real document and a tester's own list for one use case.
