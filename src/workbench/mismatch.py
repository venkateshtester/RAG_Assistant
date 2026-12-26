"""Where the review file (analysis_review.md) and the Excel (Test cases, Open items) do not agree.

Plain code, no model. It never picks a side: it shows both texts and what a person can do.
To add a check, write a function that yields Mismatch objects and add it to CHECKS.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path

from rag_assistant.analysis import numbers_in
from rag_assistant.review import ANSWER, ITEM_LABEL, ReviewFile, ReviewSection, item_answers
from rag_assistant.review import words as topic_words
from testcase_agent.update import out_of_date
from workbench import sheet, store
from workbench.reviews import conditions_of, items_of, state_of
from workbench.store import words

LEVELS = ("contradiction", "out of date", "one side only")


@dataclass
class Mismatch:
    requirement: str
    level: str  # one of LEVELS
    title: str
    review: str  # what the review file says
    excel: str  # what the Excel says
    todo: str
    fix: str = ""  # "answer": both sides can be copied to the other; "update"; "review"; "analyse"
    label: str = ""  # for fix = answer: which item in the review file
    text: str = ""
    item: str = ""  # Open item ID in the Excel
    review_answer: str = ""
    excel_answer: str = ""


@dataclass
class Both:
    """The two sides, read once."""
    path: Path
    cases: list[dict]
    items: list[dict]
    review: ReviewFile
    states: dict[str, str] = field(default_factory=dict)
    behind: set[str] = field(default_factory=set)  # requirements whose Excel rows come from an older review

    def pairs(self, rid: str, s: ReviewSection) -> Iterator[tuple[str, str, str, dict | None]]:
        """(label, text, answer, its row in the Excel or None) for every item of a section."""
        answers = item_answers(s)
        rows = [i for i in self.items if rid in i["requirements"] and i["type"] in ITEM_LABEL]
        for label, text in items_of(s):
            row = next((i for i in rows if ITEM_LABEL[i["type"]] == label and
                        (words(i["text"]) == words(text) or words(i["text"]).startswith(words(text)))), None)
            yield label, text, answers.get((label, text), ""), row


def own_words(answer: str) -> str:
    """Without the note that says an answer was copied from the review file."""
    return sheet.FROM_REVIEW.sub("", answer).strip()


def different_answers(b: Both) -> Iterator[Mismatch]:
    """The same item has two answers, or an answer on one side only."""
    for rid, s in b.review.sections.items():
        for label, text, mine, row in b.pairs(rid, s):
            if row is None:
                continue
            theirs = own_words(row["answer"]) if row["status"] == "Resolved" else ""
            if words(mine) == words(theirs):
                continue
            both = bool(mine and theirs)
            yield Mismatch(rid, LEVELS[0] if both else LEVELS[2],
                           "Two different answers" if both else
                           "Answered only in the review file" if mine else "Answered only in the Excel",
                           mine or "No answer", theirs or "No answer (still open)",
                           "Choose which answer is right." if both else "Copy the answer to the other side, or remove it.",
                           "answer", label, text, row["id"], mine, theirs)


def topics(text: str) -> set[str]:
    """Word beginnings, so "quantities" and "quantity" are the same subject."""
    return {w[:6] for w in topic_words(text) if len(w) > 3 and not w.isdigit()}


def different_numbers(b: Both) -> Iterator[Mismatch]:
    """Two decisions about the same subject that name different numbers ("10 items" and "accept 100,000")."""
    for rid, s in b.review.sections.items():
        mine = [(f"{m[2]}\nAnswer: {m[3]}", m[3]) if (m := ANSWER.match(c)) else (f"Comment: {c}", c) for c in s.comments
                if not c.startswith("approved by update")]
        rows = [i for i in b.items if rid in i["requirements"] and i["status"] == "Resolved" and i["answer"]
                and not sheet.FROM_REVIEW.search(i["answer"])]
        for row in rows:
            said = [full for full, answer in mine
                    if numbers_in(answer) and numbers_in(row["answer"]) and numbers_in(answer).isdisjoint(numbers_in(row["answer"]))]
            if any(topics(x) & topics(row["text"]) for x in said):
                yield Mismatch(rid, LEVELS[0], "Possible contradiction: different numbers", "\n".join(said),
                               f"{row['text']}\nAnswer: {row['answer']}",
                               "Decide which number is right. Correct the review, or the answer in Open items.", "review",
                               item=row["id"], excel_answer=row["answer"])


def test_cases_without_approval(b: Both) -> Iterator[Mismatch]:
    why = {"waiting": "Not approved yet", "changed": "The requirement changed after the review",
           "withdrawn": "Withdrawn by a change request", "not analysed": "No analysis"}
    for rid in dict.fromkeys(c["requirement"] for c in b.cases):
        if (state := b.states.get(rid, "not analysed")) in why:
            n = sum(c["requirement"] == rid for c in b.cases)
            yield Mismatch(rid, LEVELS[1], "Test cases without a valid approval", why[state], f"{n} test case{'s' * (n > 1)}",
                           {"withdrawn": "Do not run these test cases any more.",
                            "waiting": "Review the analysis. The test cases may come from an older version."}
                           .get(state, "Analyse the requirement again, then review it."),
                           {"waiting": "review", "withdrawn": ""}.get(state, "analyse"))


def excel_behind_review(b: Both) -> Iterator[Mismatch]:
    for rid in sorted(b.behind):
        s = b.review.sections[rid]
        rows = [c for c in b.cases if c["requirement"] == rid]
        yield Mismatch(rid, LEVELS[1], "The Excel is older than the review", f"Version {s.version}, approved",
                       f"Test cases from version {rows[0]['version']}" if rows else "Listed as awaiting review",
                       "Update the Excel to bring in the approved review.", "update")


def different_conditions(b: Both) -> Iterator[Mismatch]:
    """An approved condition without a test case, or a test case for a condition that is gone."""
    listed = {c["requirement"] for c in b.cases}
    unnecessary = {words(c["condition"]) for c in b.cases if c["review"].lower() == "unnecessary"}
    for rid, s in b.review.sections.items():
        if rid not in listed or rid in b.behind or b.states.get(rid) != "approved":
            continue
        mine = {words(c["condition"]): c["condition"] for c in conditions_of(s)}
        theirs = {words(c["condition"]): c for c in b.cases if c["requirement"] == rid}
        for k in mine.keys() - theirs.keys() - unnecessary:
            yield Mismatch(rid, LEVELS[2], "Condition without a test case", mine[k], "No test case",
                           "Generate this requirement again, or remove the condition.", "review")
        for k in theirs.keys() - mine.keys():
            yield Mismatch(rid, LEVELS[2], "Test case without a condition", "Not in the approved review",
                           f"{theirs[k]['id']}: {theirs[k]['condition']}", "Mark it Unnecessary, or add the condition to the review.",
                           "review")


def missing_items(b: Both) -> Iterator[Mismatch]:
    """A gap or conflict that only one side lists, for approved requirements the Excel is up to date with."""
    listed = {c["requirement"] for c in b.cases}
    for rid, s in b.review.sections.items():
        if rid not in listed or rid in b.behind or b.states.get(rid) != "approved":
            continue
        found = set()
        for label, text, _, row in b.pairs(rid, s):
            if row:
                found.add(row["id"])
            elif label in ("GAP", "CONFLICT", "QUESTION", "MISSING"):
                yield Mismatch(rid, LEVELS[2], f"{label.capitalize()} is not in Open items", text, "Not listed",
                               "Generate this requirement again, so the question reaches the product owner.", "review")
        for i in b.items:
            if i["requirements"] == [rid] and i["type"] in ("knowledge gap", "conflict") and i["status"] == "Open" and i["id"] not in found:
                yield Mismatch(rid, LEVELS[2], "Open item is not in the review", "Not listed", i["text"],
                               "Answer it in Open items, or add it to the review.", "review", item=i["id"])


CHECKS = (different_answers, different_numbers, test_cases_without_approval, excel_behind_review, different_conditions,
          missing_items)


def find(name: str = "") -> dict:
    path = sheet.pick(name)
    data, lookup, review = sheet.read(path), store.facts(), ReviewFile()
    ids = set(review.sections) | {c["requirement"] for c in data["cases"]}
    states = {i: state_of(lookup, review.sections.get(i), review, i) for i in ids if i in lookup.r.by_req}
    both = Both(path, data["cases"], data["items"], review, states, out_of_date(path, review))
    found = [m for check in CHECKS for m in check(both)]
    found.sort(key=lambda m: (LEVELS.index(m.level), m.requirement))
    unused = sheet.unused_answers(data["items"])
    return {"workbook": path.name, "mismatches": [asdict(m) for m in found], "levels": LEVELS,
            "compared": len(review.sections), "unused_answers": [{"id": i["id"], "text": i["text"], "answer": i["answer"]} for i in unused]}
