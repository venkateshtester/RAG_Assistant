"""Do two values mean the same? One comes from the page (always text), one from the file (R-F05..R-F07)."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from decimal import Decimal

from file_check.read import NoResult

SAME, DIFFERENT, UNCLEAR = "same", "different", "unclear"
MONEY = re.compile(r"[$€£¥₹]|\b(USD|EUR|GBP|INR|Rs)\b\.?")
# 1250, 1250.00, 1,250.00 and the Indian 1,25,000. Not 007: that is an ID, and its zeros count.
NUMBER = re.compile(r"[-+]?(0|[1-9]\d*|[1-9]\d{0,2}(,\d{2,3})*,\d{3})(\.\d+)?")
DECIMAL_COMMA = re.compile(r"[-+]?(\d+|\d{1,3}(\.\d{3})+),\d{1,2}")  # 1250,50 or 1.250,50
NOTHING = {"-", "–", "—", "n/a", "na", "none", "null"}
CLOCK = re.compile(r"[ T,]+(\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?\s*(am|pm)?$", re.I)
NAMED_MONTH = ("%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%d-%b-%Y", "%d-%B-%Y", "%d %b %y", "%d-%b-%y")


def tidy(value) -> str:
    """The value as text, with single spaces."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, float):
        return format(Decimal(format(value, ".15g")), "f")  # Excel keeps 15 digits: 0.1+0.2 is 0.3
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, time):
        return value.strftime("%H:%M")
    return " ".join(str(value).split())


def number(text: str) -> tuple[Decimal, str] | None:
    """The number and its currency; None when the text is not a number."""
    money = MONEY.search(text)
    bare = MONEY.sub("", text).strip()
    percent = bare.endswith("%")
    bare = bare.rstrip("% ")
    if bare.startswith("(") and bare.endswith(")"):
        bare = "-" + bare[1:-1]  # the bookkeeping way to write -50
    bare = re.sub(r"^([-+]) +", r"\1", bare)
    if not NUMBER.fullmatch(bare):
        return None
    n = Decimal(bare.replace(",", ""))
    return (n / 100 if percent else n), (money[0].rstrip(".") if money else "")


def moments(text: str, order: str) -> list[tuple[date, time | None]]:
    """Every date the text can mean: 03/04/2026 has two unless the settings say DMY or MDY."""
    clock, at = CLOCK.search(text), None
    if clock:
        hour = int(clock[1])
        if clock[3]:
            hour = hour % 12 + (12 if clock[3].lower() == "pm" else 0)
        if hour > 23 or int(clock[2]) > 59:
            return []
        at, text = time(hour, int(clock[2])), text[:clock.start()]
    if m := re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text):
        tries = [(int(m[1]), int(m[2]), int(m[3]))]
    elif m := re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})", text):
        a, b, y = int(m[1]), int(m[2]), int(m[3]) + (2000 if len(m[3]) == 2 else 0)
        tries = [t for name, t in (("DMY", (y, b, a)), ("MDY", (y, a, b))) if order in ("", name)]
    else:
        plain = " ".join(text.replace(",", " ").split())
        for form in NAMED_MONTH:
            try:
                return [(datetime.strptime(plain, form).date(), at)]
            except ValueError:
                continue
        return []
    found = []
    for y, month, d in tries:
        try:
            if (day := date(y, month, d)) not in found:
                found.append(day)
        except ValueError:
            continue
    return [(day, at) for day in found]


def compare_values(page: str, value, date_order: str = "") -> tuple[str, str]:
    """(SAME, DIFFERENT or UNCLEAR, why). UNCLEAR when an honest tester could read it both ways."""
    if isinstance(value, NoResult):
        return UNCLEAR, "the formula has no saved result"
    shown, filed = tidy(page), tidy(value)
    if shown == filed or (isinstance(value, bool) and shown.upper() == filed):
        return SAME, ""
    if not filed and shown.casefold() in NOTHING:
        return UNCLEAR, "the page shows a mark for nothing and the file cell is empty"

    a, b = number(shown), number(filed)
    if a and b:  # R-F05
        if a[1] and b[1] and a[1] != b[1]:
            return DIFFERENT, "another currency"
        return (SAME, "") if a[0] == b[0] else (DIFFERENT, "")
    commas = [bool(DECIMAL_COMMA.fullmatch(t)) for t in (shown, filed)]
    if any(commas) and all(c or n for c, n in zip(commas, (a, b))):
        return UNCLEAR, "a comma may be the decimal sign"

    ours, theirs = moments(shown, date_order), moments(filed, date_order)
    if ours and theirs:  # R-F07
        if not (pairs := [(p, f) for p in ours for f in theirs if p[0] == f[0]]):
            return DIFFERENT, ""
        if len(ours) > 1 or len(theirs) > 1:
            return UNCLEAR, "day and month can be read both ways; set the date order"
        (_, t1), (_, t2) = pairs[0]
        if t1 and t2:
            return (SAME, "") if t1 == t2 else (DIFFERENT, "")
        return (UNCLEAR, "the page shows a time and the file does not") if t1 else (SAME, "")
    return DIFFERENT, ""  # R-F06: anything else is text, and every letter and zero counts
