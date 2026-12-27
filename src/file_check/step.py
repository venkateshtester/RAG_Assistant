"""What does a test step ask about a file? Code only (R-F14, R-F15): the words of the step decide, no model."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

DOWNLOAD, COMPARE, VAGUE = "download", "compare", "vague"

FILE_NAME = re.compile(r"[\w-]+\.(?:xlsx|xlsm|xls|csv|pdf|docx?|zip|txt)\b", re.I)
FILE = re.compile(r"\.(xlsx|xlsm|csv)\b|\b(files?|workbook|spreadsheet)\b|\b(downloaded|exported)\b", re.I)
SURELY = re.compile(r"\.(xlsx|xlsm|csv)\b|\b(downloaded|exported)\b", re.I)  # a file that came from the application
OTHER = re.compile(r"\b(upload|import|attach)\w*", re.I)  # a file that goes into it
ARRIVES = re.compile(r"\b(download(s|ed)?|saved|exported|generated|created)\b", re.I)
AGREES = re.compile(r"\b(match\w*|equals?|same|compar\w+|agrees?|identical|corresponds?|contains?|includes?|lists?|holds?|has|have)\b", re.I)
NEGATIVE = re.compile(r"\b(not|without|never|except|excluding|only)\b|n't\b|\bno (?=[a-z])")
IN_ORDER = re.compile(r"\b(in )?the same order\b|\bin (that|this) order\b|\bsame (row )?order\b", re.I)
KEY = r"\b(?:by|key(?: column)?(?: is)?|each|per)\s+(?:the\s+|its\s+)?[\"'“‘]?"
LOOKS_AT_FILE = re.compile(r"\W*(open|read|compare|check|verify|validate|confirm|ensure|review|look)\b", re.I)
DOES_MORE = re.compile(r"\b(click|press|tap|select)\b|\band (then )?(export|download|save)\b", re.I)
AN_ID = re.compile(r"\b(id|no|nr|number|code|sku|key)\b\.?$|\w(ID|No)$", re.I)
PLACE = re.compile(r"\bthe (?:(?!(?:on|in|and|or|of|at|with|from|columns?)\b)[\w'-]+ ){0,3}?(?:table|page|list|grid|screen|application|app|website|site)\b", re.I)
ALL_ROWS = re.compile(r"\b(?:all|every|each)(?: of)?(?: the)? ([a-z-]+)", re.I)
# Words that ask for nothing beyond what is compared. Any other word is a part the agent did not check (R-F15).
PLAIN = set("""a an the this that these those it its they them their both and or of in on at to from with as for by per is are was be been
file files workbook spreadsheet excel csv xlsx xlsm sheet export exported download downloaded downloads saved generated created successfully
value values data content contents row rows column columns record records entry entries heading headings key
match matches matching matched equal equals same compare compared comparison agree agrees identical correspond corresponds contain contains
include includes list lists hold holds has have open opened opens read check verify validate confirm ensure review look correctly
page table grid screen application app website site web browser show shows shown display displayed displays visible seen there order one each every
all named called folder starts""".split())


@dataclass
class FileStep:
    kind: str
    names: list[str] = field(default_factory=list)  # file names, or only types such as ".csv", the step gives

    def fits(self, name: str) -> bool:
        name = name.casefold()
        return not self.names or any(name == n or n.startswith(".") and name.endswith(n) for n in map(str.casefold, self.names))


def file_step(action: str, expected: str) -> FileStep | None:
    """None when the step is not about a file that the application gives."""
    text = f"{action}. {expected}"
    if not FILE.search(text) or OTHER.search(text):
        return None
    names = list(dict.fromkeys(FILE_NAME.findall(text) or re.findall(r"(?<!\w)\.(?:xlsx|xlsm|csv)\b", text, re.I)))
    if FILE.search(expected) and AGREES.search(FILE_NAME.sub(" ", expected)) or (
            FILE.search(action) and AGREES.search(FILE_NAME.sub(" ", f"{action}. {expected}")) and only_looks(action)):
        return FileStep(COMPARE, names)
    if FILE.search(expected) and ARRIVES.search(expected):
        return FileStep(DOWNLOAD, names)
    return FileStep(VAGUE, names) if SURELY.search(expected) or (SURELY.search(action) and only_looks(action)) else None


def only_looks(action: str) -> bool:
    """"Open the downloaded file and compare it": nothing to do in the browser."""
    return bool(LOOKS_AT_FILE.match(action) and FILE.search(action) and not DOES_MORE.search(action))


@dataclass
class Asked:
    """What a COMPARE step wants, once the names on the page and in the file are known."""

    columns: list[str]
    key: str = ""
    in_order: bool = False
    named: bool = True  # False: the step names no column, so every column of the page is compared
    unchecked: list[str] = field(default_factory=list)


def used(text: str, names: list[str]) -> tuple[list[str], str]:
    """The names that appear in the text, and the text without them. Longest first: Total is a part of Order Total.
    A one-word name must have its capital letter or quotes, or "the same order" would mean the column Order."""
    found = []
    for name in sorted(dict.fromkeys(n for n in names if n), key=len, reverse=True):
        words = r"\s+".join(map(re.escape, name.split()))
        for pattern, flags in ((rf"[\"'“‘]{words}[\"'”’]", re.I), (rf"(?<![\w.]){words}(?!\w)", re.I if " " in name else 0)):
            text, n = re.subn(pattern, " ; ", text, flags=flags)
            if n and name not in found:
                found.append(name)
    return [n for n in dict.fromkeys(names) if n in found], text  # always in the order of the page


def asked(action: str, expected: str, page_columns: list[str], file_columns: list[str], sheet: str = "",
          about: set[str] = frozenset()) -> Asked:
    """`about`: the words of the page's headings. "All orders" asks for the rows only under the heading Orders."""
    parts = [expected] if DOES_MORE.search(action) or not only_looks(action) else [action, expected]
    text = " . ".join(parts)
    order, text = bool(IN_ORDER.search(text)), IN_ORDER.sub(" ", text)
    names = list(dict.fromkeys([*page_columns, *file_columns]))
    key = next((n for n in sorted(names, key=len, reverse=True) if n and re.search(KEY + re.escape(n) + r"(?!\w)", text, re.I)), "")
    rest = FILE_NAME.sub(" ", text)
    if sheet:
        rest = re.sub(rf"[\"'“‘]?{re.escape(sheet)}[\"'”’]?\s+sheet|sheet\s+(named |called )?[\"'“‘]?{re.escape(sheet)}[\"'”’]?", " ", rest, flags=re.I)
    rest = PLACE.sub(" ", rest)
    columns, rest = used(rest, names)
    rest = ALL_ROWS.sub(lambda m: " " if m[1].lower() in about else m[0], rest)
    left = [w for w in re.findall(r"[\w'’%-]+", rest) if w.casefold() not in PLAIN]
    if m := NEGATIVE.search(text):
        left.insert(0, m[0].strip())
    return Asked(columns or [c for c in page_columns if c], key, order, bool(set(columns) - {key}), list(dict.fromkeys(left)))


def pick_key(columns: list[str], rows: list[list[str]], names: list[str]) -> str:
    """The step names no key: a column like Order ID whose values are all different is a safe one."""
    for n, name in enumerate(columns):
        values = [r[n] for r in rows if n < len(r)]
        if name in names and AN_ID.search(name) and len(rows) > 1 and all(values) and len(set(values)) == len(rows):
            return name
    return ""


def sheet_in(text: str, sheets: list[str]) -> str:
    """The sheet the step names; "" when it names none."""
    for name in sorted(sheets, key=len, reverse=True):
        n = re.escape(name)
        if re.search(rf"\bsheet\s+(named |called )?[\"'“‘]?{n}(?!\w)|(?<!\w){n}[\"'”’]?\s+sheet\b", text, re.I):
            return name
    m = re.search(r"\b[Ss]heet\s+(?:named |called )?(?:[\"'“‘]([^\"'”’]+)[\"'”’]|([A-Z]\w*))", text)
    return (m[1] or m[2]) if m else ""
