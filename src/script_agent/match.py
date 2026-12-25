"""Does the page show what the TEST CASE expects? The page alone cannot tell (R-S32).

A check that is true on the page can still be the wrong one: "the registration link opens the cart" once
passed because the script checked the registration page it really got. Code decides what it can: a quoted
message, a page with a known name, a number. Everything else is one question to the model (COMPARE).
"""

from __future__ import annotations

import re

from script_agent.mcp import Snapshot

COMPARE = """You compare the EXPECTED result of one test step with what was FOUND on the page after the step.
Write three lines:
EXPECTED: <what should be there, in a few words>
FOUND: <what is there, in a few words>
VERDICT: SAME or DIFFERENT

DIFFERENT only when FOUND contradicts EXPECTED: another page, another message, another number, or the opposite.
SAME when FOUND is the expected result, an example of it, or a sign of it. A message such as "Wrong code!" is an
example of "an error is shown". Being on the sign-in page is a sign of "the user is signed out". A new product
count is a sign of "the list is filtered". A result that is only partly proven is still SAME."""

QUOTED = re.compile(r"\"([^\"]{3,})\"|“([^”]{3,})”|(?<!\w)'([^']{3,})'(?!\w)")
SHOWS = re.compile(r"\b(shown|shows?|display(s|ed)?|visible|appears?|says?|reads?|message|error)\b", re.I)
# A quote inside "only 'Laptop' items are shown" names a kind of product, not a text to look for.
A_LIST = re.compile(r"\b(items?|products?|only|types?|filter\w*|sort\w*|order\w*)\b", re.I)
NOT = re.compile(r"\b(not|no|never|without|disappears?|hidden|gone|removed|cleared|\w+n't)\b", re.I)
ON_A_PAGE = re.compile(r"\b(open(s|ed)?|display(s|ed)?|shown|shows?|redirected|returned|remains?|still on|stays?|lands?|loaded)\b", re.I)
A_NUMBER = re.compile(r"\b(shows?|display(s|ed)?|count|total|price|holds?)\b", re.I)


def norm(text: str) -> str:
    """Letters, digits and $ only, but 5.00 stays different from 500."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.casefold())
    return re.sub(r"(?<!\d)\.|\.(?!\d)|[^\w$.]|_", "", text)


def messages(expected: str) -> list[str]:
    """The texts the expected result quotes and says are shown."""
    rest = QUOTED.sub(" ", expected)
    if not SHOWS.search(rest) or A_LIST.search(rest) or NOT.search(rest):
        return []
    return [next(filter(None, m.groups())) for m in QUOTED.finditer(expected)]


def readable(line: str) -> str:
    """What a person can read in a snapshot line: the name in quotes and the text after the colon."""
    name = re.match(r"\s*- '?\w+ \"((?:[^\"\\]|\\.)*)\"", line)
    text = re.search(r"(?:\]|text|paragraph|\"): (.+)$", line)
    return " ".join(m[1] for m in (name, text) if m)


def page_words(snap: Snapshot) -> str:
    return norm(" ".join(readable(line) for line in snap.lines))


def pages_named(expected: str, page_names: dict[str, list[str]]) -> list[str]:
    """Addresses of the page the expected result names, or [] when it names none, or more than one."""
    rest = QUOTED.sub(" ", expected)
    if NOT.search(rest) or not ON_A_PAGE.search(rest):
        return []
    found = [paths for words, paths in page_names.items() if re.search(words, rest, re.I)]
    return found[0] if len(found) == 1 else []


def page_differs(expected: str, snap: Snapshot, page_names: dict[str, list[str]]) -> str:
    """Why this page cannot be the expected result, or ''. Certain enough to call a possible defect (R-S08)."""
    words = page_words(snap)
    if missing := [m for m in messages(expected) if norm(m) not in words]:
        return f'the page does not show "{missing[0]}"'
    paths = pages_named(expected, page_names)
    if paths and snap.path.partition("?")[0] not in paths:
        return f"the browser is on {snap.path} ({snap.title}), which is another page"
    return ""


def numbers(text: str) -> set[float]:
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3})", "", text))}


def checks_differ(expected: str, checks: list, page_names: dict[str, list[str]]) -> str | None:
    """'' when the checks surely prove the expected result, a reason when they do not, None when code cannot tell."""
    made = [norm(f"{c.locator} {c.value}") for c in checks]
    wanted = messages(expected)
    if missing := [m for m in wanted if not any(norm(m) in x for x in made)]:
        return f'the expected text "{missing[0]}" is not checked'
    if wanted:
        return ""
    rest = QUOTED.sub(" ", expected)
    if (asked := numbers(rest)) and A_NUMBER.search(rest) and not NOT.search(rest):
        got = [n for c in checks if c.kind in ("text", "value") if (n := numbers(c.value))]
        if got and not any(asked & n for n in got):
            return f"the check has another number than the expected result ({expected})"
    paths = pages_named(expected, page_names)
    if paths and any(c.kind == "url" and c.value.partition("?")[0] in paths for c in checks):
        return ""
    return None
