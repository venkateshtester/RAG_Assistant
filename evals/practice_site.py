"""A small local site with invented orders and exports, some of them wrong on purpose. The demo shop has no export.

    uv run python -W ignore evals/practice_site.py                run the trial test cases with the real browser and model
    uv run python -W ignore evals/practice_site.py --only F01     only these
    uv run python -W ignore evals/practice_site.py --scripts      the same cases for Agent 4: write scripts, then run each good one
                                                                  against a wrong file, which it must notice
    uv run python -W ignore evals/practice_site.py --serve        only show the site, to click through it yourself

Screenshots, files and the report go to output/practice/. The real Excel and history are not touched.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import shutil
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from openpyxl import Workbook

from script_agent.write import write_world

HEAD = ["Order ID", "Customer", "Order date", "Total"]
ORDERS = [["007", "Asha Rao", date(2026, 3, 4), 1250.0], ["008", "Ben Cole", date(2026, 3, 17), 99.5],
          ["1009", "Chitra Das", date(2026, 4, 2), 10.0], ["1010", "Zoë Lang", date(2026, 4, 9), 480.25]]
MANY = ORDERS + [[str(n), f"Customer {n}", date(2026, 5, n % 28 + 1), float(n)] for n in range(1011, 1019)]  # 12 orders


def changed(row: int, column: int, value) -> list[list]:
    rows = [list(r) for r in ORDERS]
    rows[row][column] = value
    return rows


# file on the site -> (headings, rows)
FILES = {
    "orders.csv": (HEAD, ORDERS), "orders.xlsx": (HEAD, ORDERS), "orders.xlsm": (HEAD, ORDERS), "slow.csv": (HEAD, ORDERS),
    "value.xlsx": (HEAD, changed(1, 3, 95.5)), "short.csv": (HEAD, ORDERS[:3]), "zeros.xlsx": (HEAD, changed(0, 0, 7)),
    "renamed.xlsx": (["Order ID", "Customer", "Order date", "Amount"], ORDERS),
    "value.csv": (HEAD, changed(1, 3, 95.5)), "renamed-value.xlsx": (["Order ID", "Customer", "Order date", "Amount"], changed(1, 3, 95.5)),
    "many.xlsx": (HEAD, MANY), "page1.xlsx": (HEAD, MANY[:4]), "login.csv": None,
}
# page -> (title, its buttons, orders shown, a line under the table)
PAGES = {
    "/": ("Practice shop", [], None, ""),
    "/orders": ("Orders", [("Export CSV", "orders.csv"), ("Export Excel", "orders.xlsx"), ("Export with macros", "orders.xlsm"),
                           ("Export slowly", "slow.csv")], ORDERS, ""),
    "/orders-value": ("Orders", [("Export Excel", "value.xlsx")], ORDERS, ""),
    "/orders-short": ("Orders", [("Export CSV", "short.csv")], ORDERS, ""),
    "/orders-zeros": ("Orders", [("Export Excel", "zeros.xlsx")], ORDERS, ""),
    "/orders-renamed": ("Orders", [("Export Excel", "renamed.xlsx")], ORDERS, ""),
    "/orders-login": ("Orders", [("Export CSV", "login.csv")], ORDERS, ""),
    "/orders-many": ("Orders", [("Export Excel", "many.xlsx")], MANY[:4], "Showing 1-4 of 12"),
    "/orders-page1": ("Orders", [("Export Excel", "page1.xlsx")], MANY[:4], "Showing 1-4 of 12"),
}
# page -> (the page it shows in a frame, the frame comes from another address)
FRAMES = {"/framed": ("/orders", False), "/framed-value": ("/orders-value", False), "/framed-other": ("/orders", True),
          "/framed-twice": ("/framed-value", False)}


def called(path: str) -> str:
    """/orders-value is the "orders value page" in the test cases."""
    return path.strip("/").replace("-", " ") + " page" if path != "/" else "start page"


def html(path: str, port: int = 0) -> str:
    if path in FRAMES:
        shown, other = FRAMES[path]
        source = f"http://localhost:{port}{shown}" if other else shown  # for a browser, localhost is not 127.0.0.1
        return (f'<!doctype html><meta charset=utf-8><title>Portal</title><h1>Portal</h1><table><tr><th>News</th></tr><tr><td>Hello</td></tr></table>'
                f'<iframe src="{source}" width=900 height=500></iframe>')
    title, buttons, orders, note = PAGES[path]
    body = "".join(f'<a class="b" href="/files/{f}" download="{f}">{name}</a> ' for name, f in buttons)
    if orders:
        cells = "".join(f"<tr><td>{i}</td><td>{c}</td><td>{d:%d %b %Y}</td><td>${t:,.2f}</td></tr>" for i, c, d, t in orders)
        body += f"<table><thead><tr>{''.join(f'<th>{h}</th>' for h in HEAD)}</tr></thead><tbody>{cells}</tbody></table><p>{note}</p>"
        body += '<button>Next</button>' if note else ""
    else:
        body += "<p>Invented data for testing file exports.</p>" + "".join(f'<p><a href="{p}">{p}</a></p>' for p in [*PAGES, *FRAMES] if p != "/")
    return (f"<!doctype html><meta charset=utf-8><title>{title}</title><style>body{{font:16px sans-serif;margin:2em}}td,th{{border:1px solid #bbb;"
            f"padding:.4em 1em}}.b{{padding:.5em 1em;border:1px solid #333}}table{{margin-top:2em;border-collapse:collapse}}</style><h1>{title}</h1>{body}")


def content(name: str) -> bytes:
    if FILES[name] is None:  # a session that ran out: the site answers with its sign-in page
        return b"<!doctype html><title>Sign in</title><h1>Please sign in</h1>"
    head, rows = FILES[name]
    if name.endswith(".csv"):
        out = io.StringIO()
        csv.writer(out).writerows([head, *rows])
        return out.getvalue().encode("utf-8-sig")
    wb, out = Workbook(), io.BytesIO()
    wb.active.title = "Orders"
    for row in [head, *rows]:
        wb.active.append(row)
    wb.save(out)
    return out.getvalue()


SWAPPED: dict[str, str] = {}  # file asked for -> file given instead: how a script meets a broken export


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_): pass

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        name = path.removeprefix("/files/")
        if path in PAGES or path in FRAMES:
            body, kind = html(path, self.server.server_port).encode(), "text/html; charset=utf-8"
        elif path.startswith("/files/") and name in FILES:
            body, kind = content(SWAPPED.get(name, name)), "application/octet-stream"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        half = len(body) // 2
        self.wfile.write(body[:half])
        self.wfile.flush()
        if name == "slow.csv":
            time.sleep(5)
        self.wfile.write(body[half:])


@contextmanager
def practice_site():
    """Yields (address, folder with the settings of this site), so the agent needs nothing in its code for it."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    os.environ.pop("TEST_ENV", None)  # this site is its own environment
    with tempfile.TemporaryDirectory() as d:
        root, source = Path(d).resolve() / "automation", Path("automation").resolve()
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(  # the Cucumber project without the demo shop
            "node_modules", "features", "steps", "SignInPage.ts", "ShopPage.ts", "test-results", "*-report", ".mcp", ".env*", ".without"))
        (root / "node_modules").symlink_to((source / "node_modules").resolve())
        write_world(root)
        (root / "data" / "test-data.json").write_text("{}")
        (root / ".env").write_text(f"BASE_URL={address}\n")
        (root / "conventions.json").write_text(json.dumps({
            "bot_check_title": "Checking your browser", "page_names": {}, "signed_out_areas": ["Orders"], "sign_in": {"path": "/"},
            "page_words": {rf"\b{called(p)}": [p] for p in [*PAGES, *FRAMES]}, "site_map": {p: called(p) for p in [*PAGES, *FRAMES]}}))
        try:
            yield address, root
        finally:
            server.shutdown()


MATCH = "The columns Order ID, Customer, Order date and Total match the table on the page, matched by Order ID"
# id, page, button, name in the step, expected result of the comparison, the right result
TRIALS = [
    ("F01", "/orders", "Export CSV", "orders.csv", MATCH, "Pass"),
    ("F02", "/orders", "Export Excel", "orders.xlsx", MATCH, "Pass"),
    ("F03", "/orders", "Export with macros", "orders.xlsm", MATCH, "Pass"),
    ("F04", "/orders", "Export slowly", "slow.csv", MATCH, "Pass"),
    ("F05", "/orders-value", "Export Excel", "value.xlsx", MATCH, "Fail"),
    ("F06", "/orders-short", "Export CSV", "short.csv", MATCH, "Fail"),
    ("F07", "/orders-zeros", "Export Excel", "zeros.xlsx", MATCH, "Fail"),
    ("F08", "/orders-renamed", "Export Excel", "renamed.xlsx", MATCH, "Pass"),
    ("F09", "/orders-many", "Export Excel", "many.xlsx", MATCH, "Pass"),
    ("F10", "/orders-page1", "Export Excel", "page1.xlsx", MATCH, "Fail"),
    ("F11", "/orders-login", "Export CSV", "login.csv", MATCH, "Pending"),
    ("F12", "/orders", "Export CSV", "orders.csv", "The file is correct", "Pending"),
    ("F13", "/orders", "Export CSV", "orders.csv", "The values in the file match the table on the page", "Pass"),
    ("F14", "/orders", "Export CSV", "orders.csv", "The columns Order ID, Discount and Total match the table on the page", "Pending"),
    ("F15", "/framed", "Export CSV", "orders.csv", MATCH, "Pass"),
    ("F16", "/framed-value", "Export Excel", "value.xlsx", MATCH, "Fail"),
    ("F17", "/framed-other", "Export Excel", "orders.xlsx", MATCH, "Pass"),
    ("F18", "/framed-twice", "Export Excel", "value.xlsx", MATCH, "Fail"),
]


def trial_case(trial: tuple) -> dict:
    name, page, button, file, expected, _ = trial
    return {"id": name, "title": f"{button} on {page}", "area": "Orders", "preconditions": "", "automation": "Yes", "steps": [
        {"action": f"Go to the {called(page)}", "expected": "The heading Orders is shown"},
        {"action": f'Click "{button}"', "expected": f"The file {file} is downloaded"},
        {"action": f"Open {file}", "expected": expected}]}


SCRIPT_STATUS = {"Pass": "Passing", "Fail": "Possible defect", "Pending": "Clarification"}
WRONG = {"orders.csv": "value.csv", "slow.csv": "value.csv", "orders.xlsx": "value.xlsx", "orders.xlsm": "value.xlsx",
         "renamed.xlsx": "renamed-value.xlsx", "many.xlsx": "page1.xlsx"}


def try_scripts(xlsx: Path, llm, root: Path, output: Path, trials: list[tuple]) -> int:
    """Agent 4: is every script written that should be, and does it fail when the application gives a wrong file?"""
    from script_agent import pipeline
    pipeline.ORIGINALS, pipeline.TRACES = output / "script_runs", Path("data/eval_traces")
    results, warnings, _ = pipeline.generate(xlsx, llm, root=root, need_pass=False, fresh=True)
    wrong = []
    for r, (name, _, _, file, _, right) in zip(results, trials):
        if r.status != SCRIPT_STATUS[right]:
            wrong.append(f"{name}: {r.status}, expected {SCRIPT_STATUS[right]}. {r.error or '; '.join([*r.reasons, *(d.text for d in r.doubts)])}"[:400])
        if r.status == "Passing":
            SWAPPED[file] = WRONG[file]
            error = pipeline.run_script(r.script, r.case.id, root, times=1)
            SWAPPED.clear()
            print(f"{name} with a wrong file: {' '.join(error.split())[:170] or 'STILL PASSES'}")
            if "differs from the page" not in error and "a person must look" not in error:
                wrong.append(f"{name}: did not notice the wrong file: {error[:200]}")
    for folder in ("features", "steps"):
        shutil.copytree(root / folder, output / "scripts" / folder, dirs_exist_ok=True)
    (output / "scripts.md").write_text(pipeline.report(results, warnings, xlsx, llm.model))
    print("\n".join([f"\nRight: {len(results) - len({w[:3] for w in wrong})}/{len(results)}", *wrong, f"Scripts: {output / 'scripts'}"]))
    return int(bool(wrong))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scripts", action="store_true")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--only", nargs="+", default=[])
    args = parser.parse_args()
    with practice_site() as (address, root):
        if args.serve:
            print(f"{address}   (stop with Ctrl+C)", flush=True)
            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                return 0
        from execution_agent import pipeline
        from execution_agent.results import save
        from execution_eval import workbook
        from rag_assistant.providers import spent
        from script_agent.config import TestData
        from script_agent.providers import make_client
        trials = [t for t in TRIALS if not args.only or t[0] in args.only]
        output = Path("output/practice")
        output.mkdir(parents=True, exist_ok=True)
        pipeline.HISTORY, pipeline.TRACES = output / "runs.jsonl", Path("data/eval_traces")
        llm = make_client()
        xlsx = workbook([trial_case(t) for t in trials], output / "cases.xlsx")
        if args.scripts:
            return try_scripts(xlsx, llm, root, output, trials)
        results, warnings, folder = pipeline.run_cases(xlsx, llm, root=root, output=output)
        right = {t[0]: t[5] for t in trials}
        wrong = [r.case.id for r in results if r.status.split()[0] != right[r.case.id]]
        print(f"\nRight: {len(results) - len(wrong)}/{len(results)}" + (f"   not as expected: {', '.join(wrong)}" if wrong else ""))
        print(f"Report: {save(results, warnings, xlsx, llm.model, folder, TestData.load(root))}\n{spent()}")
    return int(bool(wrong))


if __name__ == "__main__":
    raise SystemExit(main())
