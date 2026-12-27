# Scope: Retest and Impact Agent (Agent 5)

Written 2026-12-27. The owner asked to start building on 2026-12-27; build steps 1 and 2 are built (`src/retest_agent/`). Items marked (owner) are the owner's decisions. Design framework: `Design_System.md`.

## Where it sits
```
Agent 1  Requirement analysis
Agent 2  Test cases
Agent 3  Functional execution
Agent 4  Automation scripts
Agent 5  Retest and impact: bug fixed -> choose the test cases -> Agents 3 and 4 run them -> report
```

## Layer 1: scope
| Question | Answer |
|---|---|
| Who is the user, and what is their problem? | A tester who receives a list of fixed bugs and must retest them and check what else the fixes could have broken. |
| Which outcome improves? | Every fixed bug gets a retest result, and the related areas are tested with a written reason for each test case. |
| Which part of the work does the AI handle? | Matching a bug to a requirement when the list gives no ID, and suggesting further impacted areas. Code does the rest. |
| How much may it do on its own? | Run the retest and the directly linked test cases. It never closes or reopens a bug and never changes a test case. |

## Assumptions
- **B1. Input** (owner): the client shares a list of fixed bugs or release notes, including what changed in each fix.
- **B2. Format:** not known yet; a sample is needed. Until then `.xlsx`, `.csv`, `.docx`, `.txt` and `.md` are read, with the usual column names. The least we need per bug is an ID and a description. A test case ID, requirement ID or module makes the match exact.
- **B3. Untrusted text:** the list comes from outside, so its text is data and never an instruction to the agent.
- **B4. Changed files:** a file name only helps when someone tells us which module it belongs to. We do not have the shop's source code.
- **B5. Only existing test cases run.** An impacted area without one is reported as not covered.
- **B6. Functional_Execution stays in force:** Agent 3 runs only cases marked Yes (R-E01). A selected case that is not marked is listed, not run.
- **B7. Worst harm:** saying a bug is fixed when it is not, or missing a broken area without saying so.

## Choosing the test cases
The requirements document links few rows to each other (nearly always a requirement and its known gap), so level 2 is often empty. Levels 3 and 4 matter more than their numbers suggest.

| Level | What is selected | Found by | Runs |
|---|---|---|---|
| 1. Direct | The bug's test case and the others of its requirement | Code | Straight away (owner) |
| 2. Linked | Test cases of linked FR, BR, GAP and CR rows | Code | Straight away (owner) |
| 3. Same module | The other test cases of that module, or of a module named in the release notes | Code | After a person says Yes (owner) |
| 4. Possible | Areas the model suggests, each with a reason | LLM | After a person says Yes (owner) |

- Each case is listed once, at its lowest level, with the reason it was chosen.
- The model can add cases. It can never remove one that code found.
- When the model had to match the bug to a requirement, a person confirms the match before anything runs.

## Results per bug
| Result | When |
|---|---|
| Retest passed | The bug's own test case passed. A person closes the bug |
| Still failing | The bug's own test case failed. A person reopens the bug |
| Not proven | No test case covers the bug, or its result is Pending or Not run |

When the bug's test case may itself be wrong, the bug stays Not proven whatever the test gives: it is marked Needs clarification and nobody has accepted a Pass of the same steps, or the review file and the Excel disagree about its requirement.

A script that fails alone is no proof, because the fix may have changed the page. Agent 3 takes a second look, and only a Fail from both counts.

Failures in the other selected cases are listed separately as possible side effects. They do not change the bug's own result.

## Layer 2: architecture (KARC)
```
bug list -> read (code) -> match to requirement (code; LLM without an ID -> person confirms)
  -> levels 1-3 (code) -> level 4 (LLM) -> run levels 1-2 -> person approves levels 3-4 -> run
  -> report per bug (code)
```
- **Know:** the bug list, the Excel, requirement links and modules from the index. (B1, B5)
- **Act:** start Agent 3, or an existing script from Agent 4. No browser code of its own. (B6)
- **Remember:** a history of which bugs were retested, when, and with which cases.
- **Coordinate:** one fixed graph with step and time limits, as in the other agents.

## Layer 3: observe
| Component | What can go wrong | Check |
|---|---|---|
| Matching a bug to a requirement | Wrong requirement | Sample bugs with a known requirement |
| Impact selection | A missed area | About 10 sample bugs with known impacted areas; recall counts more than precision |
| Bug result | A false "Retest passed" | Traps: bugs that are not fixed |

## Layer 4: production
- **Left out on purpose:** Jira, reading source code, finding the cause of a bug, starting by itself on a new release.

## Layer 5: optimize (only when earned)
Use the history of side effects to rank which areas to test first.

## Needed first
1. Done: Agent 3 sets up more preconditions, such as a product in the cart.
2. Done: Agent 3's answer key and eval.
3. A check that the bug's test case expects the right thing. Today TC-FR24-01 expects a quantity of 100,000 to be accepted, while the recorded answer says the maximum is 10. A correct fix would fail that retest. The selection now warns about such a case (column Check first); the owner still has to decide which number is right.

## Build order
1. Read the bug list, levels 1 to 3, and the selection as an Excel. Nothing runs yet. **(built)**
2. Run the selection through Agents 3 and 4, and report per bug (`src/retest_agent/run.py`). **(built)**
3. Level 4 and the match without an ID, with their eval.

## Open
1. A sample bug list or release note.
