"""Preconditions the agent sets up itself, such as "A product is in the cart" (R-E13, R-E14).

The recipes are settings (`setups` in automation/conventions.json), so another application needs other settings and no
other code. Code runs them, no model. A recipe:
  when   patterns for the WHOLE precondition: "A product over $500 is in the cart" must not get just any product
  do     open <path> | click <data-testid> | fill <data-testid> <value> | press <key>
  proof  what must then be true: the path, and per data-testid a pattern for its text or value
"""

from __future__ import annotations

import re
import time

from script_agent.cases import AutoCase
from script_agent.mcp import Browser, BrowserError

PROOF_SECONDS = 8.0  # the page may be slow


def preconditions(case: AutoCase) -> list[str]:
    lines = (re.sub(r"^\s*\d+\.\s*", "", p).strip() for p in case.preconditions.splitlines())
    return [p for p in lines if p]


def recipe_for(line: str, setups: list[dict]) -> dict | None:
    text = " ".join(line.split()).rstrip(".")
    return next((s for s in setups if any(re.fullmatch(w, text, re.I) for w in s["when"])), None)


def element(testid: str) -> str:
    return f'[data-testid="{testid}"]'


def do(browser: Browser, step: list[str]) -> None:
    kind, *rest = step
    if kind == "open":
        browser.open(rest[0])
        browser.snapshot()  # waits out the site's own bot check
    elif kind == "click":
        browser.click(element(rest[0]))
    elif kind == "fill":
        browser.fill(element(rest[0]), rest[1])
    elif kind == "press":
        browser.press(rest[0])
    else:
        raise ValueError(f"conventions.json: a setup cannot {kind!r}")


def wrong(browser: Browser, proof: dict) -> str:
    """What is not as the precondition says, or ''."""
    path = browser.snapshot().path
    if path != proof["path"]:
        return f"the page is {path}, not {proof['path']}"
    for testid, pattern in proof.get("shows", {}).items():
        try:
            shows = browser.inspect(element(testid))[1]
        except BrowserError:
            return f"{testid} is not on the page"
        if not shows["visible"] or not any(re.search(pattern, shows[k]) for k in ("text", "value")):
            return f"{testid} shows {(shows['text'] or shows['value'])[:60]!r}"
    return ""


def proven(browser: Browser, proof: dict) -> str:
    """Waits for the proof. '' when it holds, else what is missing."""
    until = time.monotonic() + PROOF_SECONDS
    while (problem := wrong(browser, proof)) and time.monotonic() < until:
        browser.wait(0.5)
    return problem


def set_up(browser: Browser, case: AutoCase, setups: list[dict]) -> tuple[list[str], dict[str, str]]:
    """Returns the preconditions that now hold, and for the ones that were tried in vain what went wrong.
    A precondition without a recipe is in neither."""
    held: list[tuple[str, dict]] = []
    failed: dict[str, str] = {}
    for line in preconditions(case):
        if (recipe := recipe_for(line, setups)) is None:
            continue
        try:
            for step in recipe["do"]:
                do(browser, step)
            problem = proven(browser, recipe["proof"])
        except BrowserError as e:
            problem = str(e)
        if problem:
            failed[line] = problem
        else:
            held.append((line, recipe))
    if len({id(r) for _, r in held}) > 1:  # the test starts where the last one ended, so the others are not certain any more
        last = held[-1][1]
        for line, _ in [h for h in held if h[1] is not last]:
            failed[line] = "another precondition of this test case was set up after it"
        held = [h for h in held if h[1] is last]
    return [line for line, _ in held], failed
