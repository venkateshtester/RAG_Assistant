"""Agent 1's review file as a form. Reads and writes data/review/analysis_review.md through review.py,
so the file stays exactly what a person would have typed, and both ways of working can be mixed."""

from __future__ import annotations

from rag_assistant.analysis import key, split_criteria
from rag_assistant.review import (ANSWER, INTERNAL, ITEM, ReviewFile, ReviewSection, item_answers, parse, plain,
                                  review_hash, rules_stamp, section_meta, to_markdown)
from workbench import store
from workbench.store import Problem, one_line

TYPES = ("positive", "negative", "boundary")


def stamp(s: ReviewSection) -> str:
    """Names the state a person saw. A save with an older stamp is refused."""
    return f"{s.version}-{int(s.reviewed)}-{review_hash(s)}"


def items_of(s: ReviewSection) -> list[tuple[str, str]]:
    """(label, text) of everything that asks for an answer, in file order."""
    found = []
    for line in s.lines:
        head, _, text = line.partition("|")
        if head.strip().upper() in ITEM:
            found.append((ITEM[head.strip().upper()], text.strip()))
    return found + list(s.info)


def is_condition(line: str) -> bool:
    fields = line.split("|")
    return fields[0].strip().upper() == "C" and len(fields) == 6


def conditions_of(s: ReviewSection) -> list[dict]:
    out = []
    for line in filter(is_condition, s.lines):
        _, type_, covers, condition, why, depends = (f.strip() for f in line.split("|"))
        out.append({"type": type_, "covers": covers, "condition": condition, "why": why, "depends": depends,
                    "note": s.notes.get(key(condition), "")})
    return out


def state_of(facts, s: ReviewSection | None, review: ReviewFile, rid: str) -> str:
    """withdrawn | not analysed | changed | waiting | approved"""
    if facts.withdrawn.get(rid):
        return "withdrawn"
    if s is None:
        return "not analysed"
    if review.state(facts.facts(rid)) == "changed":
        return "changed"
    return "approved" if s.reviewed else "waiting"


def show(rid: str) -> dict:
    lookup, review = store.facts(), ReviewFile()
    if rid not in lookup.r.by_req:
        raise Problem(f"{rid} is not in the loaded documents.", 404)
    f, s = lookup.facts(rid), review.sections.get(rid)
    out = {"id": rid, "state": state_of(lookup, s, review, rid), "types": TYPES,
           "facts": {"section": f.section, "requirement": f.requirement, "acceptance_criteria": f.acceptance_criteria,
                     "basis": f.basis_status, "priority": f.priority, "source": f.source, "changed_by": f.changed_by,
                     "withdrawn_by": f.withdrawn_by,
                     "linked": [{"id": c.id, "text": c.text.split("\n", 2)[-1]} for c in f.linked],
                     "screenshots": [{"id": x.id, "caption": x.caption, "about": x.about, "checked": x.checked, "before": x.before,
                                      "text": "\n".join(x.lines)} for x in f.screenshots],
                     "notes": [{"id": n.id, "by": f"{n.author}, {n.role}, {n.date}", "text": n.text} for n in f.notes]},
           "criteria": [{"id": c.id, "text": c.text} for c in split_criteria(f)],
           "questions": [q.question for q in f.open_questions]}
    if s is None:
        return out
    answers = item_answers(s)
    return {**out, "version": s.version, "reviewed": s.reviewed, "changed": plain(s.changed), "stamp": stamp(s),
            "old_rules": s.rules != rules_stamp(), "dropped": s.dropped, "conditions": conditions_of(s),
            "items": [{"label": lab, "text": t, "answer": answers.get((lab, t), "")} for lab, t in items_of(s)],
            "comments": [c for c in s.comments if not ANSWER.match(c)],
            "unreadable": [x for x in s.lines if not is_condition(x) and x.partition("|")[0].strip().upper() not in ITEM]}


def _condition_line(c: dict, criteria: set[str], questions: set[str]) -> str:
    text, covers = one_line(c.get("condition"), 400).replace("|", "/"), one_line(c.get("covers"), 40)
    why = one_line(c.get("why"), 400).replace("|", "/") or "added by the reviewer"
    depends = one_line(c.get("depends"), 400) or "none"
    if c.get("type") not in TYPES:
        raise Problem(f"\"{text}\" needs a type: {', '.join(TYPES)}.")
    if covers not in criteria:
        raise Problem(f"\"{text}\" must name the criterion it tests.")
    if depends not in ("none", "clarify") and depends not in questions:
        raise Problem(f"\"{text}\" is blocked by a question that is not open for this requirement.")
    return f"C | {c['type']} | {covers} | {text} | {why} | {depends}"


def save(rid: str, form: dict, who: dict) -> dict:
    """Write one section. The old one is replaced only when the new one reads back exactly as meant."""
    with store.FILES:
        lookup, review = store.facts(), ReviewFile()
        s = review.sections.get(rid)
        if s is None:
            raise Problem(f"{rid} has no analysis yet.", 404)
        if form.get("stamp") != stamp(s):
            raise Problem(f"{rid} was changed by someone else since you opened it. Reload it, then make your changes again.", 409)
        facts = lookup.facts(rid)
        if form.get("reviewed") and review.state(facts) == "changed":
            raise Problem(f"The requirement {rid} has changed since this analysis. Analyse it again before you approve it.", 409)
        old = conditions_of(s)
        allowed = {c["depends"] for c in old} | {f"blocked: {q.question}" for q in facts.open_questions}
        criteria = {c.id for c in split_criteria(facts)} | {c["covers"] for c in old}
        wanted = [_condition_line(c, criteria, allowed) for c in form.get("conditions", []) if one_line(c.get("condition"))]
        answers = {(i["label"], i["text"]): one_line(i.get("answer")) for i in form.get("items", [])}
        known = items_of(s)
        s.lines = wanted + [x for x in s.lines if not is_condition(x)]
        s.comments = [f'{lab} "{text}": {answers[lab, text]}' for lab, text in known if answers.get((lab, text))] + \
                     [c for c in map(one_line, form.get("comments", [])) if c]
        s.reviewed = bool(form.get("reviewed"))
        review.sections[rid] = _reread(s)
        review.save()
    store.audit(who, "approved" if s.reviewed else "saved review", requirement=rid, version=s.version)
    return show(rid)


def answer(rid: str, label: str, text: str, value: str, who: dict) -> None:
    """Set the answer under one item, and leave everything else as it is (used by the mismatch page)."""
    with store.FILES:
        review = ReviewFile()
        s = review.sections.get(rid)
        if s is None or (label, text) not in items_of(s):
            raise Problem(f"{rid} has no such item in the review file any more. Reload the page.", 409)
        prefix = f'{label} "{text}": '
        s.comments = [c for c in s.comments if not c.startswith(prefix)] + ([prefix + one_line(value)] if one_line(value) else [])
        review.sections[rid] = _reread(s)
        review.save()
    store.audit(who, "answered in review file", requirement=rid, item=text[:200], answer=one_line(value))


def _reread(s: ReviewSection) -> ReviewSection:
    raw = to_markdown(s)
    again = parse(raw, {s.id: section_meta(s)}).get(s.id)
    if again is None or (again.lines, set(again.comments), again.reviewed) != (s.lines, set(s.comments), s.reviewed):
        raise Problem("This text cannot be stored in the review file. Remove special characters such as | or line starts "
                      "like \"GAP:\", then save again.")
    again.raw = raw
    return again


assert set(INTERNAL) <= {"GAP", "CONFLICT", "IDEA"}  # a new item kind in review.py needs a look at items_of
