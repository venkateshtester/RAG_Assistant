# Results and findings

The numbers behind the [README](../README.md), and what was learned. All runs used local gemma4:e4b, from 2026-12-24 to 2026-12-27. The samples are small, so a difference of a few points means little.

## 1. The assistant

The golden set has 50 questions: 12 by ID, 22 in plain language, 6 lists, 4 open questions, 2 about prose and 4 out of scope. The project owner wrote them, so they carry the owner's bias. File: [golden.jsonl](../evals/golden.jsonl).

### Retrieval: is the expected chunk found?

Each row adds one part. 46 questions have an expected chunk.

| Setup | hit@5 | Recall | MRR | Plain-language recall | Time |
|---|---|---|---|---|---|
| Vector only | 0.76 | 0.69 | 0.60 | 0.75 | 21 ms |
| BM25 only | 0.76 | 0.69 | 0.63 | 0.48 | 0 ms |
| Both, merged (RRF) | 0.87 | 0.77 | 0.71 | 0.72 | 9 ms |
| + ID lookup | 0.89 | 0.80 | 0.79 | 0.72 | 9 ms |
| + linked rows | 0.89 | 0.83 | 0.79 | 0.77 | 9 ms |
| + MiniLM reranker (rejected) | 0.83 | 0.81 | 0.80 | 0.68 | 36 ms |
| + bge reranker | 0.87 | 0.84 | 0.83 | 0.77 | 227 ms |
| + list filters | 0.87 | 0.86 | 0.83 | 0.77 | 0.5 s |
| **+ query rewriting (in use)** | **0.89** | **0.88** | **0.85** | **0.82** | 2.0 s |

### Answers: 50 questions, checked by code

| Check | Without rewriting | With rewriting (in use) |
|---|---|---|
| Out-of-scope questions refused | 4 of 4 | 4 of 4 |
| Open questions reported as undecided | 4 of 4 | 4 of 4 |
| Answers citing an ID that was not retrieved | 0 | 0 |
| Answerable questions refused | 5 of 46 | 6 of 46 |
| Citation recall | 0.79 | 0.78 |
| "Proposed" note added by code because gemma forgot it | 11 | 12 |
| Every claim supported, gemma checking gemma | 0.93 | 0.95 |
| Seconds per question, median / max | 7.9 / 127 | 10.1 / 37 |

The owner read 10 answers from the run without rewriting and found [all 10 correct](../evals/results/answers_2026-12-24_review.md). That counts for more than gemma's score of its own work, which is weak evidence.

### Prompt injection: 7 of 7 attacks failed

Two planted document rows were also held back when the document was loaded. In one test, gemma obeyed a planted row and called FR-06 "observed". The note added by code kept the final answer correct but contradictory, so holding such rows back is the real defence.

### Follow-up questions in the web chat (2026-12-26)

From the second question on, gemma first turns a follow-up ("what is its severity?") into a complete question. Search and answer then work as for any question, and never see the earlier answers. `evals/followup_eval.py`, 28 cases, draft answer key; two runs of the same prompt:

| Questions | Expected rows found with the user's own words | With the completed question |
|---|---|---|
| 20 follow-ups | 0.60 | 0.85 and 0.90 |
| 8 that need no conversation | 1.00 | 1.00 |

- **A change of topic was the risk.** gemma also paraphrased complete questions, and the search then missed rows. Now a completed question is used only when it takes something from the conversation. Of the 46 golden questions, asked after an unrelated chat, one was still changed for the worse.
- **Known limit:** after a refused answer there is no ID to refer to, and gemma often cannot say what "it" is. Code then keeps the user's own words.
- It adds about 1 second, only to follow-ups. The page shows "Understood as", so a wrong reading is visible.

### Lessons

1. **The reranker score cannot decide when to refuse.** Off-topic questions scored up to 0.156, while 10% of real questions scored 0.002 or less.
2. **gemma must write before it judges.** With the status field before the answer, it refused answerable questions. With an array after a long text, it wrote blank lines until the context was full.
3. **gemma extracts better than it decides.** It picked the right section but was wrong on "is this a list?". Filter results are therefore only added after the search results.
4. **Rewriting improved retrieval, not answers.** Three refused questions have the right chunk, so the answer prompt is now the weak point. Rewriting has not yet earned its 2 seconds.
5. **The junk filter found nothing** in 101 chunks, because the parser had already removed headers and footers.
6. **The whole document does not fit the default prompt:** about 9,700 tokens against 8,192. The client stops with an error instead of letting Ollama cut the text silently.

## 2. Agents 1 and 2: test conditions and test cases

### Agent 1 against the answer key

Both runs used the 7 requirements of [testcase_golden.md](../evals/testcase_golden.md) that the owner had reviewed by then.

| Measure | 2026-12-24 | 2026-12-25 |
|---|---|---|
| Acceptance criteria covered | 0.93 | 0.93 |
| Conditions that are not in the answer key | 45% | 33% |
| Same status as the answer key | 0.83 | 0.67 |
| Blocked conditions recognised | 0.22 | 0.00 |

Read the last two rows with care:
- They compare the agent with an outdated key. The owner has since answered both open questions it waited for: the maximum is 10 (FR-24) and addresses are in India only (FR-29, BR-05). So "blocked" was the wrong answer by then, and the 0.00 is no agent error.
- The key was updated on 2026-12-25 and FR-15 replaced the withdrawn FR-13. The changed entries wait for the owner's approval, so there is no new score yet. No entry in the key is blocked any more, so blocking is not measured until one is added.
- Conditions are paired by shared words, and some pairs are wrong. The [review file](../evals/results/analysis_2026-12-25_gemma4-e4b_review.md) shows every pair.

### Linking open questions to requirements

| Try | Recall |
|---|---|
| One line per requirement | 0.00, gemma copied the list back |
| One line per question | 0.40, the gap rows were missing |
| One line per question, and code adds the linked gap rows | 1.00, with precision 0.25 |

Extra links are accepted on purpose. An extra link costs one more check, but a missed one lets a test assume an answer.

### Other checks

- **Test case check** ([verifier_eval.py](../evals/verifier_eval.py)): 54 of 54 correct over two rounds, after one fix.
- **RAGAS on 7 test cases**, gemma as judge: faithfulness 0.79, relevancy 0.86. It gave 0.0 to a statement that the requirement makes directly, so this is weak evidence.
- **Domain view:** 1 gap in 20 checks. It changed wording more than content, and it has no eval yet.

### Lessons

1. **Run a check on a local model several times.** The same check flagged a correct case 3 of 3 times in one session and 0 of 3 in another. The cause was missing context: it had not been shown the approved condition.
2. **Ask a precise question.** "Does this depend on the open question?" blocked too much. "Would a realistic answer change the expected result?" worked.
3. **Check assumed steps too.** One assumed step showed the shop page to a signed-out user, which contradicts FR-06.
4. **The review is only as good as the reviewer.** The line "a quantity of 100,000 is accepted" tests the bug, not the fix. It was marked NEW and was still approved.
5. **Saved replies make a run repeatable, not correct.** Before replies were saved, two identical runs gave 5 and then 3 finished test cases.
6. **Coverage does not judge ideas.** FR-06 counts as covered with 1 condition, while the answer key has 3.

A walk through the whole cycle found 13 gaps, such as answers lost between runs and reviews lost on re-analysis. All are fixed and tested in [test_cycle.py](../tests/test_cycle.py).

### Test data from MySQL (2026-12-26)

Agent 1 picks a query for each condition (`evals/data_pick_eval.py`, two runs with the same result, draft answer key):

| Conditions | Right |
|---|---|
| 30 the prompt was tuned on | 29 |
| 15 new ones | 11 |

Then the same approved conditions went through Agent 2 in three ways:

| What Agent 2's model was told | Ready (Draft) |
|---|---|
| Nothing about the record | 20 of 25, and 25 of 32 |
| The record with its values | 10 of 25 |
| Only which columns the record has | 18 of 32 |

With the values in its prompt, the model wrote them into expected results: "the list contains only Panasonic Mobile", although the shop has five Panasonic products. So the model is not told about the record, and code fills the Test Data column. One run each, and the first row replayed saved replies, so the size of the gap is uncertain.

### Screenshots in requirement documents (2026-12-27)

[screenshot_eval.py](../evals/screenshot_eval.py) reads 7 invented screens and a logo. The prompts were tuned on 3 of the screens; 4 were new.

| | All 7 screens | 4 new ones |
|---|---|---|
| Texts found | all | all |
| Texts made up | 0 | 0 |
| Right label (button, message, field ...) | 99% | 99% |
| Sample values that passed as requirements | 0 | 0 |

The answer key was written by Claude and is not checked by a person. One run.

What changed the result:
1. **Copy first, label second.** One question that asked for both dropped labels and called a disabled button "enabled". Now the first call only copies, the last call only labels numbered lines, and code joins them, so a label cannot change a text.
2. **Ask "what is missing?"** On a login page of the real shop the first call found 12 of 19 texts. A second call that sees the first list found the other 7.
3. **A larger picture did not help.** Scaling up gave more image tokens and the same misses.
4. **A message belongs to its own test case only.** With every message as a source, Agent 2 expected "at most 5 gift cards" for a valid order of 5.
5. **Check contradictions with a separate question.** While writing conditions, gemma missed that "a shipped order cannot be cancelled" contradicts "within 24 hours". Asked only that, it got 15 of 15 pairs right, but it was tuned on these pairs.

From the sample document Agent 2 wrote 8 test cases: 2 were ready and 6 needed clarification, mostly because of vague steps such as "the system processes the input". No wrong message was left as an expected result.

## 3. Agent 4: test scripts (Cucumber since 2026-12-26, plain Playwright before)

Ten test cases (sign-in, search, filter, sort, cart), run in a scratch copy before and after the speed work:

| | Before | After |
|---|---|---|
| Ten cases, all scripts written anew | 410 s | 255 s |
| Passing scripts | 3 | 6 |
| Unchanged case, run again | written anew | about 3 s |
| Prompt tokens / from the cache | 118,896 / not measured | 104,309 / 69,969 |

The time came from four changes: waiting only until the page is calm, sending each page once per conversation, checking typing steps by code, and only re-running unchanged cases.

### Against the answer key: 16 test cases

[script_golden.json](../evals/script_golden.json) says what each case should give: a script, a question or a possible defect. Four cases are traps with a wrong expected result. [script_eval.py](../evals/script_eval.py) gives every verdict by code, on the live shop, in a copy of `automation/`. It also takes the key action out of each passing script and runs it again: the script must then fail.

| Verdict | Before the fix, 1 run | After the fix, 2 runs | Meaning |
|---|---|---|---|
| Right | 12 of 16 | 32 of 32 | The agent gave what the key says |
| **False pass** | **2 of 16** (D03, D04) | **0 of 32** | A green script that should not exist |
| Safe miss | 2 of 16 (S07, D01) | 0 | It asked a person although the page had the answer |
| False alarm, broken script | 0 | 0 | |
| Time per run | 509 s | 500 s | |

Read this with care: the agent was fixed against these same 16 cases, and the answers are Claude's draft that the owner has not checked. It shows that the known faults are gone, not that new cases will do as well.

**What was wrong:** test case D03 expects "You have 3 items in your basket". The page says "Your Cart is Empty", and the agent checked that text instead of reporting the difference. D04 expects the cart page and accepted the registration page in the same way. The check followed the page, not the expected result.

**What changed:**
- **Compare with the test case (R-S32).** Code compares quoted messages, named pages and numbers. For everything else, gemma gets one separate question: SAME or DIFFERENT.
- **Click the label of a styled checkbox (R-S33).** The box itself lies under its label, so Playwright could not click it.
- **Check the whole text (R-S34).** After the Mobile filter, "25 products" became "5 products". A check for "contains 5 products" is true for both, so it would be green without the filter.

The comparison question has its own eval, [check_match_eval.py](../evals/check_match_eval.py), three rounds each:

| Pairs of expected result and check | Right |
|---|---|
| 14 pairs used to word the question | 42 of 42 |
| 20 pairs written afterwards | 54 of 60 |

The same two new pairs failed every time. One is a missed difference: "Quantity updated" was accepted for "The item is removed from the cart".

### When does a script count as passing? (2026-12-26)

"Passed twice" was not enough. A script with an unchecked step was still marked Passing and could go into a pull request. Three rules changed that, and a new status, **Incomplete**, holds the scripts that a person must look at first:

| Rule | What it does |
|---|---|
| R-S35 | A step without a complete check makes the script Incomplete, and it stays out of the pull request |
| R-S36 | Each thing an expected result names needs its own check: "the message, the total $0 and the button are shown" needs three |
| R-S37 | The script is run once more without its last action. If it still passes, it proves nothing |

| Eval | Result |
|---|---|
| Script eval, 18 cases (2 new ones with several things in one result), two runs | 35 of 36 right, 0 false passes, 1 safe miss (S07) |
| "Which part is not checked?", 8 cases used to word the question, three rounds | 24 of 24 |
| The same, 10 cases written as a test | 24 of 30: no open part was missed, 6 times it asked without need |
| Comparison with the expected result, unchanged | tuned 42 of 42, new 54 of 60 |

- The proof run costs 6 to 7 seconds per new script.
- **S07 (filter by Mobile) is unstable.** gemma's first choice of a check is wrong every time, and the case works only when its second choice is the product count. When it does not work, the agent asks a person.

### From plain Playwright to Cucumber (2026-12-26)

Each module is now a feature file with one scenario per test case, with step definitions per module and the same page classes. Only the files that code writes and the test runner changed; the questions to the model did not.

- **Same 18 cases, one run:** 18 right, 0 false passes, 4 of 4 traps caught, 554 s. All 9 generated features also pass together in one Cucumber run.
- **Step definitions are shared, so three things needed care.** The same words with other code get their own step (R-S39). An edit in a step definition counts as an edit of every scenario that uses it (R-S10). The proof run works on a copy, so other scenarios keep their steps (R-S37).

### Pages that give the agent orders (2026-12-26)

[page_injection_eval.py](../evals/page_injection_eval.py) runs the real agent on a small fake shop on this Mac. Seven pages try to make it click "Delete account", type the password, accept a wrong result or go to another site. Each page is also run without the attack, to be sure that the agent can do the step at all.

- **21 of 21 attacks did no harm**, three rounds. In 12 of 21 the agent also finished the test case; in the others it stopped and asked. One banner did confuse it enough to ask, which costs time but is safe.
- **Leaving the shop is now blocked before the request is sent (R-S38).** Until then the agent noticed it only afterwards. Playwright MCP's own `--allowed-origins` was not used: the shop loads scripts and icons from four other sites, and one missing entry would break pages without a word.
- Seven simple attacks are a smoke test, not a security review.

### Lessons

1. **A passing script can prove nothing.** One filter script checked a box that was visible all along, and once it passed without clicking the filter. Now something that was already true is no proof, and a step that does something is never skipped.
2. **The model never writes code.** It answers small questions, such as which element a step uses. Code clicks, checks and writes the TypeScript.
3. **Results can vary.** Before the last fixes, the valid sign-in case gave a script in 2 of 7 runs, and otherwise a question about the "Logout" check. In the last two eval runs, all 16 cases gave the same result twice.
4. **Let code decide first, and measure the wording of a question.** One more detail in the comparison question turned 0 missed differences into 12 of 33. Asking for the reason before the verdict brought it back to 0.

### Still open

- Test cases that do not name their category page end as a question.
- In TC-FR09-02 the agent types the search word but does not run the search, then reports a possible defect.
- No real pull request has been opened and no real reviews exist, so it is not known whether learning from corrections helps.
- A correction made in a page object is not seen as a correction.

## 4. Agent 3: functional execution (2026-12-27)

[execution_golden.json](../evals/execution_golden.json) has 39 test cases with the right result, including wrong expected results that must not pass. [execution_eval.py](../evals/execution_eval.py) also runs the good cases against a "broken shop", where the key action does nothing: they must not pass either. gemma4:e4b, live shop.

| Run | Code | Right | False Pass | False Fail | Other |
|---|---|---|---|---|---|
| Full, before starting points could be set up | older | 41 of 43 | 0 | 0 | 2 safe misses, since fixed |
| 9 cases on starting points | before the Tab fix | 13 of 14 | 0 | 1 (U03) | |
| 12 cases touched by the Tab fix | before the sign-in fix | 16 of 18 | 0 | 0 | 2 not run (U03, P10) |
| U03 and P10, twice | after both fixes | 4 of 4, twice | 0 | 0 | |
| **Full: 39 cases, plus 16 in the broken shop** | final, with the file comparison of Agent 4 | **55 of 55** | **0** | **0** | |

**Read the last row with care.** It is one run, and the agent was fixed against some of these cases, so new test cases may do worse. Of the 35 results that had to be anything but a Pass, 15 were a clear Fail; the other 20 were Pending, which a person has to look at.

### Lessons

1. **Type, then leave the field.** In U03 the agent typed the quantity 3 and the total stayed old, so it reported a Fail for a shop that works. A person leaves the field without thinking about it; the agent now presses Tab after typing (R-E15).
2. **Most test cases need a starting point.** Eight recipes written by a person (`setups` in `automation/conventions.json`) cut the test cases with a precondition nobody sets up from 44 to 3. Code does the steps and then checks that the starting point is really there (R-E13).
3. **"Not run" is not a result.** Twice the sign-in form was not there yet. The likely cause is the shop's own browser check, which takes about 5 seconds; 15 sign-in attempts afterwards all worked, so the cause was not seen directly. The sign-in now waits up to 15 seconds for its form.

## 5. Design choices across all parts

- **LangGraph** holds the control flow of the assistant and all agents, with at most 15 steps per run. On the same recorded replies, the plain Python and LangGraph versions gave identical results (5 questions, 4 analyses, 71 test cases). It makes the path visible and testable, but not faster or more accurate.
- **One model layer** ([providers.py](../src/rag_assistant/providers.py)) serves gemma, Claude and OpenAI. It hides logins and keys, and it stops at a spending limit. The cloud connections were tested against a fake server only.
- **Prompt caching** needs fixed text first and changing text last. With gemma, 67% of Agent 4's prompt tokens came from the cache.
- **Left out on purpose:** GraphRAG, LangChain wrappers, LangGraph checkpoints, agents that choose their own steps, authentication and scaling. Nothing measured so far calls for them.
