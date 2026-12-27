# Scope: validating downloaded files (Agents 3 and 4)

Agreed by the owner on 2026-12-27. Build steps 1, 2 and 4 are built (`src/file_check/`, `src/execution_agent/files.py`, `automation/support/files.ts`). Rules: `rules/files.md`. Design framework: `Design_System.md`. This is a new capability of two existing agents, not a new agent.

## Layer 1: scope
| Question | Answer |
|---|---|
| Who is the user, and what is their problem? | A tester whose application exports files. Today they download each file, open it and compare it with the screen by eye. |
| Which outcome improves? | A test step such as "Export the orders and verify the file" gets a result, with the file and a list of differences as evidence. |
| Which part of the work does the AI handle? | Finding the export button, and matching a column to a page heading when the names differ. Code does the download, reading and comparing. |
| How much may it do on its own? | Download, read and compare. It never edits a file, runs a macro or decides that a difference is acceptable. |

## Assumptions
- **F1. Formats** (owner): `.xlsx`, `.xlsm` and `.csv`. Any other type gives Pending, with the reason.
- **F2. Comparison** (owner): the file against the application it came from. No comparison with an expected document.
- **F3. Any application** (owner): the client's application may be a different one. Nothing about one application is written in the code; its address, sign-in and pages are settings.
- **F4. The step names what to compare:** the file or export, the page, and the columns. A sheet name is needed when the workbook has several. "Verify the file is correct" is not enough and gives Pending. A step that says the values match the page without naming columns compares all columns of the page.
- **F5. What the page shows is the reference.** A page may show only some rows (paging, filters).
- **F6. Untrusted content:** the file's text is data, never an instruction. Macros are never run.
- **F7. Client data:** a file may hold personal data. It stays in `output/`, which is not in Git. Only the file's column names go to a model, never its cell values. (The page itself is shown to the model, as for every step.)
- **F8. Worst harm:** a Pass for a wrong file. When in doubt the result is Pending.

## Comparison rules
| Topic | Rule |
|---|---|
| Rows | Matched by a key column the step names (for example Order ID), not by position. Without a key, by position, and then a difference is Pending, because another row may be meant. A repeated key gives Pending |
| Order of rows | Checked only when the step asks for it |
| Text | Extra spaces ignored; upper and lower case count |
| Numbers | Compared as numbers: `1,250.00` equals `1250`. No rounding |
| IDs such as `007` | Compared as text, so a lost leading zero is a difference |
| Dates | Compared as dates. `03/04/2026` has two readings: Pending unless the date format is in the settings |
| Hidden rows, columns and sheets | Read, and named in the report |
| Formulas | The last saved result is compared. No saved result: Pending |
| CSV | Comma, semicolon or tab, and the text encoding, are detected; an unreadable file gives Pending |

## Results
| Result | When |
|---|---|
| Pass | The file arrived, has the right type, and every named column and row agrees with the page |
| Fail | Code sees a difference: a wrong value, a missing column, or a row on the page that is missing in the file. It must still be there after a second look at the page |
| Pending | The step is too vague, the type is not supported, the model matched the columns and a value differs, or the page shows only part of the data |
| Not run | The browser or the site did not work |

- **Paging:** the rows shown are compared, but "all records are exported" is not proven, so the result is Pending. If the page shows a total ("125 orders"), code compares it with the number of rows in the file: when the count and the rows shown agree, the result is Pass with a note that the other rows were only counted; another count is a Fail.
- **No file after the click:** Pending. The wrong button may have been clicked.
- **Pass with columns matched by the model:** marked in the report, so the reviewer looks there first.

## Layer 2: architecture (KARC)
```
step names a file -> click export (as today) -> file arrives (code) -> keep it as evidence
  -> read sheet and columns (code) -> read the table on the page (code)
  -> match columns (code; LLM only when the names differ) -> compare (code) -> differences -> verdict (code)
```
- **Know:** the test step, the file, the table on the page. (F2, F4)
- **Act:** one new action, taking a finished download. The site block stays in force. Limits: 20 MB unpacked size checked before opening, 50,000 rows, 60 seconds. (F6, F8)
- **Remember:** the run history, plus the file name and its hash. (F7)
- **Coordinate:** the same fixed graph and limits as today.

**One comparison, two users.** Agent 3 runs it directly. Agent 4's Cucumber step calls the same Python code with the file and the table from the page, so both always judge the same way (owner). Price: the machine that runs the scripts needs Python as well as Node.js. The other way, a second version in TypeScript, can drift from the first.

**Evidence**
```
output/execution/<run time>/TC-.../step-3-orders.xlsx
output/execution/<run time>/TC-.../step-3-differences.csv     row key, column, on the page, in the file
```

## Layer 3: observe
| Component | What can go wrong | Check |
|---|---|---|
| Download | No file, a cut file, an old file | File taken only from this step; type and size checked |
| Column match (LLM) | Wrong pair | Answer key with similar names (Total / Subtotal) |
| Comparison (code) | False Pass | Files with one planted error each: value, missing row, extra row, lost zero, swapped columns |
| Whole agent | Too many Pending | Share of Pending per run |

The demo shop has no known export, so the eval uses a small local practice page with invented orders and files.

## Layer 4: production
- **Now:** limits, evidence, no values to a model.
- **Left out on purpose:** Word and PDF, comparison with an expected document, charts, colours and cell formats, running macros, password-protected files, uploads, several files in one step, reading all pages of a long list.

## Layer 5: optimize (only when earned)
Going through all pages of a list, when real cases often end as Pending because of paging.

## Build order
1. Read and compare: the three formats and the rules above, with tests. No browser. **(built)**
2. Practice page (`evals/practice_site.py`), and Agent 3: download, compare, verdict, evidence. **(built)** Trial with gemma, 2026-12-27: 18 of 18 right, 4 of them with the table in a frame. The same cases were used while building, so this is not an answer key yet.
3. Eval with planted errors. **(postponed on 2026-12-27: more useful with real test steps from a client's application)**
4. Agent 4: the same check in a Cucumber step. **(built)** `evals/practice_site.py --scripts` writes the scripts and then runs each good one against a wrong file, which it must notice. With gemma, 2026-12-27: 18 of 18, after a fix for opening known pages (R-S42; 14 of 18 before).
5. Settings per application, tried on a second application (F3).

## Success measures
- 0 false passes on the files with planted errors.
- Every Fail names the row, the column and both values.

## Checked so far (2026-12-27)
Playwright MCP 0.0.88, already installed, saves a downloaded file to its own folder and names it in its reply. Tried on a local page with a linked `.csv` and with files the page builds itself (`.csv`, `.xlsm` by name only). A second download with the same name gets a new name. A slow download (5 seconds) works too.

## Decided by the owner (2026-12-27)
- Agent 4's scripts may need Python for this check.
- No Word files.
- When the page shows only part of the data, the values shown are compared and a stated total is checked.

## How to write the test step
```
Click "Export"          The file orders.xlsx is downloaded
Open orders.xlsx        The columns Order ID, Customer and Total match the table on the page, matched by Order ID
```
Other wording is fine as long as every part can be checked; a part that cannot is named in the result (Pending).

## Known limits
- Only a real table on the page can be read, not cards or charts. Tables inside frames are read, also in frames within frames and frames from another address.
- A file that comes from another web address than the application is blocked, like any other site (R-S38).
- A script that compares a file needs `uv` on the machine that runs it. A doubt fails the script with the words "a person must look".
