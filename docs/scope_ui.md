# Scope: the workbench (web UI for the three agents)

Written 2026-12-26 from the owner's request. Design framework: `Design_System.md`. Where the owner said "decide yourself", the choice is marked *(chosen)*.

## Layer 1: scope
| Question | Answer |
|---|---|
| Who is the user, and what is their problem? | Testers and product owners. The agents work, but only from a terminal, a Markdown file and an Excel. |
| Which outcome improves? | A person can ask, review, generate, download and check without a command or a file path. |
| Which part of the work does the AI handle? | Nothing new. The page shows and starts what the agents already do. |
| How much may it do on its own? | Nothing starts by itself. Every run, approval and answer is a click by a person, and is logged. |

## Assumptions
- **U1. One source of truth:** the files the agents already use (review file, Excel, notes, scripts). The UI has no database, so the terminal and the UI can be mixed.
- **U2. Same commands:** a button runs the same command as `docs/agent_flows.md`. No agent logic is written twice.
- **U3. Agent 1 is a chat** (owner). Its requirement analysis is the first tab of the test case page, because Agent 2 needs that approval.
- **U4. Agent 2's result is the team's Excel** (owner): generate, look through, download. Reviews and answers typed in the page are written into the same Excel.
- **U5. Agent 3's result** *(chosen)*: per test case a status, what each step did and checked, the open questions and the code. A tester decides from the first three; the code is for whoever maintains it.
- **U6. Mismatches** (owner): the review file and the Excel hold the same decisions twice, so they can disagree. Code compares them. A person picks the right side.
- **U7. Evals can be started from the page** (owner).
- **U8. Few users, one computer:** one local model, so one run at a time.
- **U9. Easy to maintain** (owner): Python and plain JavaScript modules, no npm, no build step, no new dependency.
- **U10. No login in v1:** the name and role in the page are labels for the notes, not proof of who it is. So the server listens on this computer only, unless started otherwise.

## Layer 2: architecture (KARC)
```
browser (static/) -> app.py -> reads files:  board, reviews, sheet, mismatch, scripts, evals
                            -> starts runs:  jobs.py -> the same terminal command -> log
                            -> chat:         rag_assistant.Assistant
```
- **Know:** the files of U1, read fresh. Nothing is copied.
- **Act:** a fixed list of commands (`jobs.py`), started without a shell. File names and requirement IDs are checked against what exists. Opening a pull request is not in the list: it stays a terminal command.
- **Remember:** `data/ui/` holds run logs and `audit.jsonl` (who did what, when). The chat remembers its last 5 questions, until "New chat" or until the browser tab is closed. The browser keeps them and sends them along; the server keeps none. They are used only to complete a follow-up question, never as a source.
- **Coordinate:** one run at a time. While a run writes the review file or the Excel, the page does not edit it.

## Layer 3: observe
| Component | What can go wrong | Check |
|---|---|---|
| Run | Hangs or fails unseen | Live log, time, exit code, Stop button |
| Review form | Damages the review file | The saved section is parsed back and compared before it is written |
| Excel edits | Overwrites a colleague's open file | Refused while Excel has it open; first edit of a day makes a backup |
| Two people on one requirement | Last save wins silently | The save is refused when the section changed since it was opened |
| Mismatch check | Misses or invents one | Unit tests per kind; "possible" ones are labelled so |

## Layer 4: production
- **Now:** local only, requests from other websites refused, all text shown as text (never as HTML), secrets never sent to the page.
- **Left out:** login and roles, several servers, a queue. Needed before anyone outside the team's network uses it.

## Layer 5: optimize
- **To add a page:** one file in `static/js/pages/` and one line in `PAGES` (`static/js/app.js`). **A run:** one entry in `KINDS` (`jobs.py`). **A mismatch check:** one function in `CHECKS` (`mismatch.py`). **Colours and type:** the first block of `static/css/app.css`.
- First bottleneck expected: the model, shared by the chat and a run. Measure before adding a queue.
