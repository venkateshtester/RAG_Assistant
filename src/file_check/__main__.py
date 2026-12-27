"""For the Cucumber scripts, which are not Python: one question in as JSON, one answer out as JSON.

  python -m file_check reader          the function that reads the tables in the browser
  python -m file_check compare < {"file", "pages", "columns", "key", ...}

So a script compares a file with exactly the same rules as the agents (rules/files.md).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from file_check.compare import FAIL, compare_file, settle, write_differences, Outcome
from file_check.page import READ_TABLES, page_table, together


def answer(q: dict) -> dict:
    columns, key = q["columns"], q.get("key", "")
    page, why = page_table(together(q["pages"]), " ".join([key, *columns]))
    if page is None:
        out = settle(Outcome(unclear=[why]))
    else:
        out = compare_file(page, Path(q["file"]), columns, key, q.get("sheet", ""), in_order=q.get("inOrder", False),
                           guessed=q.get("fileNames", {}), date_order=q.get("dateOrder", ""))
    if out.result == FAIL and q.get("differencesTo"):
        write_differences(out, Path(q["differencesTo"]))
    return {"result": out.result, "rows": out.compared, "differences": [str(d) for d in out.differences], "unclear": out.unclear}


def main() -> int:
    if sys.argv[1:] == ["reader"]:
        print(READ_TABLES)
    elif sys.argv[1:] == ["compare"]:
        print(json.dumps(answer(json.loads(sys.stdin.buffer.read()))))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
