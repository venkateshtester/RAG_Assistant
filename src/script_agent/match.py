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

COVER = """An automated test step has an EXPECTED RESULT that names several things, and numbered CHECKS.
Is every thing checked? First split the expected result into the things it names. Then write one line per thing:
<the thing, in the words of the expected result> | <number of the check that proves it>
<the thing, in the words of the expected result> | NONE

A check proves a thing when it looks at that thing or at a clear sign of it. A check of one thing says nothing about
another thing: a check of the name does not prove the price. NONE when no check looks at it.
Write only these lines."""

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
    said = re.sub(r'^"(.*)"$', r"\1", text[1]) if text else ""  # a bare number is written as "1": the quotes are not on the page
    return " ".join(x for x in (name[1] if name else "", said) if x)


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
    if wanted and not any(norm(m) in x for m in wanted for x in made):  # only some of them: see unchecked()
        return f'the expected text "{wanted[0]}" is not checked'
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


# ---- is EVERY part of the expected result checked? (R-S36) ---------------------------------------------

SEVERAL = re.compile(r"[,;/]|\.\s+\w|\b(and|with|plus)\b", re.I)
WORD = re.compile(r"[^\W_]+")


def asserted(c) -> str:
    """The words the script really compares; of an element that must only be visible, the ones that find it."""
    if c.kind != "visible":
        return c.value
    return " ".join(a or b for a, b in re.findall(r"(?:getByText|name:)\W*(?:'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\")", c.locator))


def unchecked(expected: str, checks: list) -> list[str]:
    """Quoted messages and numbers of the expected result that no check compares. Code can be sure of these."""
    made = [norm(f"{c.locator} {c.value}") for c in checks]
    out = [f'"{m}"' for m in messages(expected) if not any(norm(m) in x for x in made)]
    rest = QUOTED.sub(" ", expected)
    if A_NUMBER.search(rest) and not NOT.search(rest):
        have = set().union(*(numbers(asserted(c)) for c in checks))
        out += [n for n in re.findall(r"\$?\d[\d,]*(?:\.\d+)?", rest) if not numbers(n) <= have]
    return out


def names_several(expected: str) -> bool:
    """Does it name more than one thing? Only then is the model asked (COVER)."""
    return bool(SEVERAL.search(re.sub(r"(?<=\d),(?=\d{3})", "", QUOTED.sub("Q", expected))))


def not_covered(reply: str, expected: str, checks: list) -> list[str] | None:
    """The things the model found no check for. None when the reply has no usable line. A thing that is not in
    the expected result is dropped, and so is one whose number or quoted text code has already found."""
    known, said, out = set(WORD.findall(expected.lower())), 0, []
    made = [norm(f"{c.locator} {c.value}") for c in checks]
    for thing, answer in re.findall(r"^\W*(.+?)\s*\|\s*(NONE|\d+)\b", reply, re.M | re.I):
        words = set(WORD.findall(thing.lower()))
        if not words or len(words & known) < len(words) / 2:
            continue
        said += 1
        proven = answer.isdigit() and 1 <= int(answer) <= len(checks)
        quotes = [norm(m) for m in messages(thing)]
        if not proven and not (quotes and all(any(q in x for x in made) for q in quotes)):
            out.append(thing.strip().strip("<>"))
    return out if said else None
