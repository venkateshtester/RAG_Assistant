"""The review gate between Agent 1 and Agent 2 (docs/scope_testcase_agent.md, "Review gate").

Agent 1 writes its analysis to data/review/analysis_review.md. A person edits the lines,
answers the gaps and questions, and sets reviewed: yes. Only then may Agent 2 write test cases (R-A17).

    ## FR-24 (v4)
    reviewed: no
    changed: requirement facts changed; notes: CN-001
    C1 | negative | AC2 | a quantity of 0 is rejected | none
    > C1: NEW in v4: AC2 was not covered by your review.
    GAP: the error message for a rejected quantity is not specified
    answer: use the message from the cart page
    comment:

The file shows only what a person reads. The agent's bookkeeping (version, fingerprint, rules
stamp, criteria, open questions seen, the "why" of each line) is kept next to it in
analysis_review.meta.json. An answer under a gap, conflict, idea or missing criterion goes to
Agent 2 as a reviewer comment; an answer under QUESTION answers that open question (R-A15).

    uv run python -m rag_assistant.review analyze "3.5 Cart"   # analyse; skips unchanged ones
    uv run python -m rag_assistant.review status               # what is approved, what waits
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from rag_assistant.analysis import (OpenItem, RequirementAnalysis, apply_rules, change_stop, key,
                                    link_open_items, parse_lines, question_text, resolve_depends,
                                    split_criteria)
from rag_assistant.requirements import CHANGE_FIELDS, RequirementFacts
from rag_assistant.testdata import NONE

REVIEW_FILE = Path("data/review/analysis_review.md")
STAMPED_DIRS = (Path("rules"), Path("domains"))  # R-A33: an approval names the rules it was made under
HEADER = """# Analysis review

For each requirement: check the conditions, answer the gaps and questions, then set reviewed: yes.
Only requirements with reviewed: yes get test cases.
- Condition: C1 | type | criterion | condition | none, clarify or blocked: <question>.
  Edit or delete a line, or add one in the same format (C | ...).
- Under each GAP, CONFLICT, IDEA, QUESTION or MISSING item, write your reply after answer:.
  An answer to a QUESTION answers that open question for every requirement it affects.
- data: is the test record the condition above it will use (a query of testdata/queries.toml with its
  values). Correct it, or write none. It is there only when a test database is set up.
- comment: lines are guidance for the test cases. Lines starting with > are the agent's notes.
"""


def fingerprint(facts: RequirementFacts) -> str:
    """Changes whenever the facts, links, open questions, notes or criteria split change (R-A18)."""
    criteria = "|".join(f"{c.id}={c.text}" for c in split_criteria(facts))
    # Empty change fields are left out, so requirements no CR touches keep their old fingerprint.
    unchanged: dict = {f: True for f in (*CHANGE_FIELDS, "screenshots", "criteria") if not getattr(facts, f)}
    unchanged["elsewhere"] = True  # a change in another part of the view is reviewed there
    if facts.screenshots:  # that a person checked the text does not change it
        unchanged["screenshots"] = {"__all__": {"checked"}}
    return hashlib.sha1((facts.model_dump_json(exclude=unchanged) + criteria).encode()).hexdigest()[:10]


def rules_stamp(dirs: tuple[Path, ...] = STAMPED_DIRS) -> str:
    """R-A33: a short hash of the rule and domain files, written next to each review."""
    h = hashlib.sha1()
    for d in dirs:
        for f in sorted(d.glob("*.md")):
            h.update(f.name.encode() + f.read_bytes())
    return h.hexdigest()[:8]


@dataclass
class ReviewSection:
    id: str
    reviewed: bool = False
    version: int = 1
    fingerprint: str = ""
    changed: str = ""
    rules: str = ""  # rules_stamp() when the section was written (R-A33)
    criteria: dict[str, str] = field(default_factory=dict)  # R-A38: criterion id -> its text then
    questions: set[str] | None = None  # R-A40: open questions (their text) the review saw; None = not recorded
    lines: list[str] = field(default_factory=list)  # C, GAP, CONFLICT and SUGGEST lines (internal form)
    comments: list[str] = field(default_factory=list)  # includes answers: 'GAP "text": answer'
    raw: str = ""  # the section as it is in the file
    # shown in the file, not needed to read it back:
    notes: dict[str, str] = field(default_factory=dict)  # key(condition) -> the agent's short note
    info: list[tuple[str, str]] = field(default_factory=list)  # (QUESTION / MISSING / CHANGE / NOTE, text)
    dropped: list[str] = field(default_factory=list)  # R-A38 lines dropped from the last review
    question_answers: dict[str, str] = field(default_factory=dict)  # open question text -> answer
    data: dict[str, str] = field(default_factory=dict)  # key(condition) -> its test data, "none" included


ITEM = {"GAP": "GAP", "CONFLICT": "CONFLICT", "SUGGEST": "IDEA"}  # internal line head -> label in the file
INTERNAL = {v: k for k, v in ITEM.items()}
INFO = {"open question": "QUESTION", "uncovered criterion": "MISSING", "change request": "CHANGE", "screenshot": "SCREENSHOT"}
LABELS = ("GAP", "CONFLICT", "IDEA", "QUESTION", "MISSING", "CHANGE", "SCREENSHOT", "NOTE")
SHOW_NOTE = ("NEW in", "now answered", "Test data chosen", "Test data:", "CLARIFICATION", "CONFLICT", "Dropped")


def short_note(notes: list[str]) -> str:
    """Only the notes a reviewer must act on; the boilerplate stays out of the file."""
    keep = []
    for n in notes:
        n = re.sub(r"\s*Proposed: not yet in the app\..*?(failure is not a defect\.)?", "", n)
        for sentence in re.split(r"(?<=\.)\s+(?=[A-Z])", n):
            if any(k in sentence for k in SHOW_NOTE) and sentence not in keep:
                keep.append(sentence.strip())
    return " ".join(keep)


def section_from(analysis: RequirementAnalysis, version: int, changed: str, comments: list[str] = (),
                 stamp: str = "") -> ReviewSection:
    """A review section from an analysis. Carried comments come back (R-A32)."""
    s = ReviewSection(id=analysis.facts.id, version=version, fingerprint=fingerprint(analysis.facts),
                      rules=stamp or rules_stamp(), changed=changed, comments=list(comments),
                      criteria={c.id.upper(): c.text for c in analysis.criteria},  # R-A38
                      questions={q.question for q in analysis.facts.open_questions},  # R-A40
                      dropped=list(analysis.review_notes))
    for c in analysis.conditions:
        depends = (f"blocked: {question_text(analysis.facts, c.depends_on)}" if c.depends_on
                   else "clarify" if c.status == "Needs clarification" else "none")
        s.lines.append(f"C | {c.type} | {c.covers} | {c.condition} | {c.why} | {depends}")
        if note := short_note(c.notes):
            s.notes[key(c.condition)] = note
        if c.data is not None:
            s.data[key(c.condition)] = c.data
    for item in analysis.open_items:
        if item.type == "knowledge gap":
            s.lines.append(f"GAP | {item.text}")
        elif item.type == "conflict":
            s.lines.append(f"CONFLICT | {item.text}")
        elif item.type == "suggestion":
            s.lines.append(f"SUGGEST | {item.text}")
        elif not item.condition_id:
            s.info.append((INFO.get(item.type, "NOTE"), item.text))
    s.raw = to_markdown(s)
    return s


def render(analysis: RequirementAnalysis, version: int, changed: str, comments: list[str] = (),
           stamp: str = "") -> str:
    return section_from(analysis, version, changed, comments, stamp).raw


def plain(text: str) -> str:
    """No internal question codes where a person reads (oq02)."""
    return re.sub(r"\banswers oq\d+", "(answer)", text)


ANSWER = re.compile(r'(%s) "(.*)": (.*)$' % "|".join(LABELS), re.DOTALL)
ITEM_LABEL = {"knowledge gap": "GAP", "conflict": "CONFLICT", "suggestion": "IDEA", "uncovered criterion": "MISSING",
              "open question": "QUESTION", "change request": "CHANGE", "screenshot": "SCREENSHOT"}  # Open item type -> label in the file


def item_answers(s: ReviewSection) -> dict[tuple[str, str], str]:
    """(label, item text) -> the reviewer's answer written under that item."""
    return {(m[1], m[2]): m[3] for c in s.comments if (m := ANSWER.match(c))}


def to_markdown(s: ReviewSection) -> str:
    answers = {f"{label}|{text}": a for (label, text), a in item_answers(s).items()}
    other_comments = [c for c in s.comments if not ANSWER.match(c)]
    out = [f"## {s.id} (v{s.version})", f"reviewed: {'yes' if s.reviewed else 'no'}"]
    if s.changed:
        out.append(f"changed: {plain(s.changed)}")
    out += [f"> {d}" for d in s.dropped]
    items: list[tuple[str, str]] = []
    n = 0
    for line in s.lines:
        fields = [f.strip() for f in line.split("|")]
        head = fields[0].upper()
        if re.fullmatch(r"C\d*", head) and len(fields) == 6:
            n += 1
            out.append(f"C{n} | {fields[1]} | {fields[2]} | {fields[3]} | {fields[5]}")
            if (pick := s.data.get(key(fields[3]), NONE)) != NONE:
                out.append(f"data: C{n} = {pick}")
            if note := s.notes.get(key(fields[3])):
                out.append(f"> C{n}: {note}")
        elif head in ITEM:
            items.append((ITEM[head], " | ".join(fields[1:])))
        else:
            out.append(line)  # a line the reviewer wrote that the agent cannot read: kept as written
    items += s.info
    if items:
        out.append("")
    for label, text in items:
        out.append(f"{label}: {text}")
        out.append(f"answer: {answers.get(f'{label}|{text}', '')}".rstrip())
    out.append("")
    out += [f"comment: {c}" for c in other_comments]
    out.append("comment:")
    return "\n".join(out) + "\n"


def parse(text: str, meta: dict | None = None) -> dict[str, ReviewSection]:
    """Read the review file. Reads this format and the older one (metadata lines in the file)."""
    meta = meta or {}
    sections: dict[str, ReviewSection] = {}
    for chunk in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        head, _, body = chunk.partition("\n")
        sid = head.split()[0] if head.split() else head.strip()
        m = meta.get(sid, {})
        s = ReviewSection(id=sid, raw="## " + chunk.rstrip() + "\n", version=int(m.get("version", 1)),
                          fingerprint=m.get("fingerprint", ""), rules=m.get("rules", ""),
                          changed=m.get("changed", ""), criteria=dict(m.get("criteria", {})),
                          questions=set(m["questions"]) if m.get("questions") is not None else None)
        if v := re.search(r"\(v(\d+)\)", head):
            s.version = int(v[1])
        why = m.get("why", {})
        last_item: tuple[str, str] | None = None
        cond_no = 0
        labels: dict[str, str] = {}  # "C4" as written -> key(condition)
        for line in body.splitlines():
            line = line.strip()
            low = line.lower()
            if low.startswith("reviewed:"):
                # "reviewed: yes, we need to add signin" -> reviewed, and the rest is a comment
                value = line.split(":", 1)[1].strip()
                s.reviewed = value.lower().startswith("yes")
                if s.reviewed and (extra := value[3:].strip(" ,;:-")):
                    s.comments.append(extra)
            elif low.startswith("version:"):  # older format: metadata in the file
                s.version = int(line.split(":", 1)[1].strip() or 1)
            elif low.startswith("fingerprint:"):
                s.fingerprint = line.split(":", 1)[1].strip()
            elif low.startswith("rules:"):
                s.rules = line.split(":", 1)[1].strip()
            elif low.startswith("changed:"):
                s.changed = s.changed or line.split(":", 1)[1].strip()
            elif low.startswith("open questions:"):
                value = line.split(":", 1)[1].strip()
                s.questions = set() if value.lower() == "none" else {q.strip() for q in value.split(" / ") if q.strip()}
            elif low.startswith("questions:"):  # older files listed ids: unknown, so all are checked
                pass
            elif low.startswith("criterion:"):
                cid, _, ctext = line.split(":", 1)[1].partition("|")
                s.criteria[cid.strip().upper()] = ctext.strip()
            elif low.startswith("data:"):  # "data: C4 = query (k = v)", or without C4: the line above
                dm = re.match(r"(C\d+)\s*=\s*(.*)$", value := line.split(":", 1)[1].strip(), re.IGNORECASE)
                about = labels.get(dm[1].upper()) if dm else list(labels.values())[-1] if labels else None
                if about is None:
                    s.lines.append(line)  # names no condition: reported as unreadable (R-A02)
                else:
                    s.data[about] = " ".join((dm[2] if dm else value).split()) or NONE
            elif low.startswith("comment:"):
                if value := line.split(":", 1)[1].strip():
                    s.comments.append(value)
            elif low.startswith("answer:"):
                value = line.split(":", 1)[1].strip()
                if value and last_item:
                    s.comments.append(f'{last_item[0]} "{last_item[1]}": {value}')
                    if last_item[0] == "QUESTION":
                        s.question_answers[last_item[1]] = value
            elif (lm := re.match(r"(%s):\s*(.+)$" % "|".join(LABELS), line)):
                last_item = (lm[1], lm[2].strip())
                if lm[1] in INTERNAL:
                    s.lines.append(f"{INTERNAL[lm[1]]} | {lm[2].strip()}")
                else:
                    s.info.append(last_item)
            elif line.startswith(">"):
                if om := re.match(r">\s*Open item: \[(.+?)\] (.*)$", line):  # older format
                    s.info.append((INFO.get(om[1], "NOTE"), om[2]))
                elif cm := re.match(r">\s*(?:[A-Z]+-\d+-)?C(\d+)[:\s]", line) and s.lines:
                    note = short_note([line.split(" ", 2)[-1]])
                    last = s.lines[-1].split("|")
                    if note and len(last) >= 4:
                        s.notes[key(last[3].strip())] = note
                elif "Dropped from your" in line:
                    s.dropped.append(line.lstrip("> ").strip())
            elif re.match(r"C\d*\s*\|", line, re.IGNORECASE):
                fields = [f.strip() for f in line.split("|")]
                cond_no += 1
                if len(fields) >= 4:
                    labels[fields[0].upper() if len(fields[0]) > 1 else f"line {cond_no}"] = key(fields[3])
                if len(fields) == 6:  # with its why (older format, or typed in full)
                    s.lines.append(" | ".join(["C"] + fields[1:]))
                elif len(fields) in (4, 5):  # C1 | type | criterion | condition | depends
                    depends = fields[4] if len(fields) == 5 else "none"
                    reason = why.get(key(fields[3]), "added by the reviewer")
                    s.lines.append(f"C | {fields[1]} | {fields[2]} | {fields[3]} | {reason} | {depends}")
                else:
                    s.lines.append(line)  # reported as unparsable by parse_lines (R-A02)
            elif line and not line.startswith("#"):
                s.lines.append(line)
        for k in m.get("data", []):  # asked before, and no data line now: none
            s.data.setdefault(k, NONE)
        sections[s.id] = s
    return sections


def review_hash(s: ReviewSection) -> str:
    """Changes when the reviewer changes what Agent 2 uses: lines, comments, answers, test data."""
    data = [f"{k}: {v}" for k, v in sorted(s.data.items()) if v != NONE]
    return hashlib.sha1("\n".join(s.lines + s.comments + data).encode()).hexdigest()[:10]


def section_meta(s: ReviewSection) -> dict:
    why = {}
    for line in s.lines:
        fields = [f.strip() for f in line.split("|")]
        if fields[0].upper() == "C" and len(fields) == 6:
            why[key(fields[3])] = fields[4]
    return {"version": s.version, "fingerprint": s.fingerprint, "rules": s.rules, "changed": s.changed,
            "criteria": s.criteria, "questions": sorted(s.questions) if s.questions is not None else None,
            "why": why, **({"data": sorted(s.data)} if s.data else {})}


class ReviewFile:
    def __init__(self, path: Path = REVIEW_FILE):
        self.path = path
        self.meta_path = path.with_name(path.stem + ".meta.json")
        self.history = path.parent / "history"
        meta = json.loads(self.meta_path.read_text()) if self.meta_path.exists() else {}
        self.sections = parse(path.read_text(), meta) if path.exists() else {}

    def state(self, facts: RequirementFacts) -> str:
        """'new', 'current' (unchanged, keep the reviewer's work) or 'changed' (R-A18)."""
        s = self.sections.get(facts.id)
        if s is None:
            return "new"
        return "current" if s.fingerprint == fingerprint(facts) else "changed"

    def update(self, analysis: RequirementAnalysis, reason: str, recheck=None, pick=None) -> None:
        """Put a fresh analysis in the file, reviewed: no. A replaced section goes to history.
        recheck, pick: Agent 1's dependency check and test data choice, for lines that are carried forward."""
        old = self.sections.get(analysis.facts.id)
        version = 1
        if old is not None:  # R-A18
            version = old.version + 1
            self.history.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            (self.history / f"{old.id}-v{old.version}-{stamp}.md").write_text(old.raw)
        comments = old.comments if old is not None else []
        if old is not None and old.reviewed:  # R-A32: keep the reviewer's decisions
            analysis = carry_forward(old, analysis, version, recheck, pick)
            reason += f"; your v{old.version} review was carried forward"
        self.sections[analysis.facts.id] = section_from(analysis, version, reason, comments)

    def approve(self, req_id: str, comment: str) -> None:
        """Set reviewed: yes on a section, with a comment saying who and why (testcase_agent update)."""
        s = self.sections[req_id]
        raw = re.sub(r"^reviewed: .*$", "reviewed: yes", s.raw, count=1, flags=re.MULTILINE)
        raw = raw.rstrip("\n")
        raw = raw[: -len("comment:")] if raw.endswith("comment:") else raw + "\n"
        raw += f"comment: {comment}\ncomment:\n"
        meta = {req_id: section_meta(s)}
        self.sections[req_id] = parse(raw, meta)[req_id]
        self.sections[req_id].raw = raw

    def add_data(self, req_id: str, analysis: RequirementAnalysis) -> None:
        """Put test data under conditions written before there was a test database (R-Q09).
        Only data: lines are added, so an approval stays; Agent 2's Excel shows the record for review."""
        s, out = self.sections[req_id], []
        found = {key(c.condition): c for c in analysis.conditions if c.data is not None}
        for line in s.raw.splitlines():
            out.append(line)
            fields = [f.strip() for f in line.split("|")]
            c = found.get(key(fields[3])) if len(fields) >= 4 and re.fullmatch(r"C\d*", fields[0], re.IGNORECASE) else None
            if c and key(c.condition) not in s.data:
                s.data[key(c.condition)] = c.data
                label = f"{fields[0].upper()} = " if len(fields[0]) > 1 else ""
                out += [f"data: {label}{c.data}"] * (c.data != NONE)
                out += [f"> {fields[0].upper()}: {note}" for note in filter(None, [short_note(c.notes)]) if "Test data:" in note]
        s.raw = "\n".join(out) + "\n"

    def convert(self) -> None:
        """Rewrite every section in the current format, keeping approvals, lines and comments."""
        for s in self.sections.values():
            s.raw = to_markdown(s)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(HEADER + "\n" + "\n".join(s.raw.rstrip("\n") + "\n" for s in self.sections.values()))
        self.meta_path.write_text(json.dumps({i: section_meta(s) for i, s in self.sections.items()}, indent=1))


def carry_forward(old: ReviewSection, fresh: RequirementAnalysis, version: int, recheck=None,
                  pick=None) -> RequirementAnalysis:
    """R-A32: a re-analysis starts from the reviewer's approved lines, not from scratch.

    - Approved lines are kept. A line Blocked on a question that is now answered is unblocked,
      with a note to check it against the answer.
    - R-A38: a line whose criterion text changed (a change request) is dropped, not kept: it was
      approved for the old text. The fresh analysis writes that criterion again, marked NEW.
    - R-A40: kept lines are checked (recheck = the R-A13 dependency check) against open questions
      linked since the review; one that depends on such a question becomes Blocked.
    - The fresh analysis adds only conditions for criteria the review did not cover (a new note,
      a new criterion, a changed one), marked NEW, and any new CONFLICT with a note.
    The result goes through the code rules again (R-A19) and still needs reviewed: yes (R-A18).
    """
    facts = fresh.facts
    answered = {n.answers: n.id for n in facts.notes if n.type == "answer" and n.answers}
    parsed, gaps, _ = parse_lines("\n".join(old.lines))
    moved = moved_criteria(old, fresh)
    changed = changed_criteria(old, fresh)
    dropped = [p for p in parsed if p["covers"].upper() in changed - set(moved)]
    parsed = [p for p in parsed if p not in dropped]
    review_notes = [f"Dropped from your v{old.version} review, {p['covers']} changed "
                    f"(was: {old.criteria.get(p['covers'].upper(), 'not recorded')}): {p['condition']}"
                    for p in dropped]
    for p in parsed:  # R-U09
        p["covers"] = moved.get(p["covers"].upper(), p["covers"])
    changed -= set(moved.values())
    marks: dict[str, str] = {}
    for p in parsed:
        marks[key(p["condition"])] = f"Kept from your v{old.version} review."
        p["depends"] = resolve_depends(p["depends"], facts)
        if p["depends"] in answered:
            marks[key(p["condition"])] = (f"Kept from your v{old.version} review. It was Blocked on the open question "
                                          f"\"{question_text(facts, p['depends'])}\", now answered by "
                                          f"{answered[p['depends']]}: check it against the answer.")
            p["depends"] = "none"
    for p in parsed:  # criteria re-split (R-A31): move a line to the criterion it really tests
        better = closest_criterion(p, fresh.criteria)
        if better and better != p["covers"].upper():
            marks[key(p["condition"])] += f" Covers changed {p['covers']} -> {better}: the criteria were split."
            p["covers"] = better
    reviewed_covers = {p["covers"].upper() for p in parsed}
    for c in fresh.conditions:
        if c.covers.upper() in reviewed_covers or key(c.condition) in marks:
            continue
        parsed.append({"type": c.type, "covers": c.covers, "condition": c.condition, "why": c.why,
                       "depends": c.depends_on or ("clarify" if c.status == "Needs clarification" else "none")})
        marks[key(c.condition)] = (f"NEW in v{version}: {c.covers} changed since your review." if c.covers.upper() in changed
                                   else f"NEW in v{version}: {c.covers} was not covered by your review.")
    gaps += [f"CONFLICT: {i.text}" for i in fresh.open_items
             if i.type == "conflict" and f"CONFLICT: {i.text}" not in gaps]
    result = RequirementAnalysis(facts=facts, criteria=fresh.criteria, raw_output=fresh.raw_output,
                                 timings=fresh.timings, review_notes=review_notes)
    result.conditions, result.open_items, result.warnings = apply_rules(facts, fresh.criteria, parsed, gaps)
    for c in result.conditions:
        if key(c.condition) in marks:
            c.notes.insert(0, marks[key(c.condition)])
    new_questions = [q for q in facts.open_questions if old.questions is None or q.question not in old.questions]
    if recheck and new_questions:  # R-A40
        recheck(result, new_questions)
    chosen = {key(c.condition): c.data for c in fresh.conditions if c.data is not None} | old.data  # the reviewer's wins
    for c in result.conditions:
        c.data = chosen.get(key(c.condition))
    if pick:  # kept lines that had no choice yet, for example one that was Blocked
        pick(result)
    link_open_items(result)
    return result


def moved_criteria(old: ReviewSection, fresh: RequirementAnalysis) -> dict[str, str]:
    """R-U09: AC3 -> AC4 when the same text has another number now, because a row was added above it.
    Only when every criterion with this text is unique on both sides; anything else counts as changed."""
    now = {c.id.upper(): c.text for c in fresh.criteria if c.id.upper().startswith("AC")}
    where = {text: i for i, text in now.items() if list(now.values()).count(text) == 1}
    was = list(old.criteria.values())
    return {i: where[text] for i, text in old.criteria.items()
            if i.startswith("AC") and now.get(i) != text and text in where and was.count(text) == 1}


def changed_criteria(old: ReviewSection, fresh: RequirementAnalysis) -> set[str]:
    """R-A38: criterion ids whose text is not the text the review was written against.

    A section written before criteria were recorded cannot be compared. If a change request
    touched the requirement, its own criteria (AC1, AC2, ...) are treated as changed: keeping an
    approval for text that may be gone is the worse mistake. Otherwise nothing is dropped.
    """
    if not old.criteria:
        if not fresh.facts.changed_by:
            return set()
        return {c.id.upper() for c in fresh.criteria if c.id.upper().startswith("AC")}
    return {c.id.upper() for c in fresh.criteria
            if c.id.upper() in old.criteria and old.criteria[c.id.upper()] != c.text}


STOP = {"the", "a", "an", "is", "are", "be", "of", "to", "and", "or", "in", "on", "must", "shown", "displayed",
        "visible", "page", "user", "when", "with", "for", "as"}


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9$]+", text.lower()) if w not in STOP}


def closest_criterion(p: dict, criteria: list) -> str | None:
    """An AC line whose criterion shares no word with it, while exactly one other AC does -> that AC."""
    if not p["covers"].upper().startswith("AC"):
        return None
    acs = {c.id: words(c.text) for c in criteria if c.id.startswith("AC")}
    mine = words(p["condition"])
    if acs.get(p["covers"].upper(), set()) & mine:
        return None
    matches = [cid for cid, w in acs.items() if w & mine]
    return matches[0] if len(matches) == 1 else None


def import_review_answers(review: ReviewFile, facts, author: str, role: str,
                          notes_path: Path | None = None) -> list[str]:
    """An answer written under a QUESTION in the review file answers that open question (R-A15),
    as an Excel answer does: one note for every requirement the question affects. An open question
    that already has an answer is not answered again here (correct it in the Excel)."""
    from rag_assistant.notes import NOTES_FILE, add_note, load_notes
    from rag_assistant.oq_links import question_texts

    path = notes_path or NOTES_FILE
    by_text = {t: oq for oq, t in question_texts(facts).items()}
    done = {n.answers for n in load_notes(path) if n.answers}
    report = []
    for s in review.sections.values():
        for question, answer in s.question_answers.items():
            oq = by_text.get(question)
            if oq is None:
                report.append(f"{s.id}: answer kept as a comment; \"{question[:60]}\" is not an open question of the document")
                continue
            if oq in done:
                continue
            reqs = sorted({s.id, *facts.oq_links.get(oq, [])} & set(facts.r.by_req))
            note = add_note(reqs, author, role, "answer", f"Q: {question} A: {answer} [from the review file, {s.id}]",
                            answers=oq, path=path, known_ids=set(facts.r.by_req), known_questions=set(facts.questions))
            done.add(oq)
            report.append(f"{s.id}: your answer to \"{question[:60]}\" -> {note.id} for {' '.join(reqs)}")
    return report


def change_reason(facts: RequirementFacts, old_fingerprint_known: bool) -> str:
    if not old_fingerprint_known:
        return "first analysis"
    notes = ", ".join(f"{n.id}" + (f" answers {n.answers}" if n.answers else "") for n in facts.notes)
    return "requirement facts changed" + (f"; notes: {notes}" if notes else "")


@dataclass
class Approved:
    """What Agent 2 receives for one approved requirement."""
    analysis: RequirementAnalysis
    comments: list[str]
    version: int


def approved_analysis(facts: RequirementFacts, section: ReviewSection) -> RequirementAnalysis:
    """R-A19: the reviewer's lines are final; the code rules run again, the LLM check does not."""
    criteria = split_criteria(facts)
    parsed, gaps, bad = parse_lines("\n".join(section.lines))
    result = RequirementAnalysis(facts=facts, criteria=criteria)
    result.conditions, result.open_items, result.warnings = apply_rules(facts, criteria, parsed, gaps)
    result.warnings += [f"R-A02 unparsable review line ignored: {b}" for b in bad]
    for c in result.conditions:
        c.data = section.data.get(key(c.condition))
    if not result.conditions:
        result.open_items.append(OpenItem(requirement_id=facts.id, type="clarification", raised_for="Tester",
                                          text="The approved review has no condition lines, so no test cases."))
    link_open_items(result)
    return result


def gate(all_facts: list[RequirementFacts], review: ReviewFile,
         stamp: str | None = None) -> tuple[list[Approved], list[OpenItem]]:
    """R-A17: approved, unchanged requirements go to Agent 2; the rest become Open items.

    R-A33: an approval made under older rules or domain points still passes, with an Open item
    for the Tester, because whether the change matters is a person's call.
    """
    stamp = stamp or rules_stamp()
    approved, waiting = [], []
    for facts in all_facts:
        if stop := change_stop(facts):  # R-A35, R-A37: withdrawn or unclear: no test cases
            waiting.append(stop)
            continue
        s = review.sections.get(facts.id)
        if s is not None and s.reviewed and review.state(facts) == "current":
            a = Approved(approved_analysis(facts, s), s.comments, s.version)
            if s.rules != stamp:
                a.analysis.open_items.append(OpenItem(
                    requirement_id=facts.id, type="stale review", raised_for="Tester", key="rules",
                    text=f"{facts.id} was approved under older rules or domain points. Re-run the analysis "
                         "if the change matters for it."))
            approved.append(a)
            continue
        why = ("not analysed yet" if s is None else
               "changed since it was reviewed; re-run the analysis" if review.state(facts) == "changed" else
               "awaiting review in data/review/analysis_review.md")
        waiting.append(OpenItem(requirement_id=facts.id, type="awaiting review", raised_for="Tester",
                                text=f"{facts.id}: {why}. No test cases are written until it is approved."))
    return approved, waiting


def model_failed(analysis: RequirementAnalysis) -> bool:
    """Every model call failed (Ollama down, reply cut off): nothing the model said is in it."""
    return not analysis.conditions and any("LLM call failed" in w for w in analysis.warnings)


def run_analysis(analyzer, target: str, review: ReviewFile, progress=None) -> list[str]:
    """Analyse what is new or changed; keep what is current. Returns a line per requirement.

    Long runs ("all": about 54 requirements, 10-15 minutes) are safe to stop: the review file is
    saved after every requirement, and progress(line) shows each one as it finishes. A requirement
    whose model calls all failed is NOT written, so the next run tries it again instead of
    keeping an empty analysis as "unchanged".
    """
    report = []
    targets = analyzer.facts.lookup(target)
    pick = analyzer.pick_data if getattr(analyzer, "picker", None) else None
    for n, facts in enumerate(targets, start=1):
        state = review.state(facts)
        if state == "current":
            s = review.sections[facts.id]
            line = f"{facts.id}: unchanged, kept (v{s.version}, reviewed: {'yes' if s.reviewed else 'no'})"
            if pick:  # R-Q09
                kept = approved_analysis(facts, s)
                if pick(kept):
                    review.add_data(facts.id, kept)
                    review.save()
                    line += f"; test data chosen for {sum(c.data not in (None, NONE) for c in kept.conditions)} conditions"
        else:
            analysis = analyzer.analyze_one(facts)
            if model_failed(analysis):
                line = f"{facts.id}: FAILED, not saved; run the same command again ({analysis.warnings[-1][:120]})"
            else:
                review.update(analysis, change_reason(facts, state == "changed"),
                              recheck=getattr(analyzer, "_check_dependencies", None), pick=pick)  # R-A40
                review.save()
                s = review.sections[facts.id]
                line = (f"{facts.id}: {state}, analysed -> v{s.version}, reviewed: no "
                        f"({len(analysis.conditions)} conditions, {len(analysis.open_items)} open items)")
        report.append(line)
        if progress:
            progress(f"[{n}/{len(targets)}] {line}")
    review.save()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Analysis review: analyse, then check status.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("analyze").add_argument("target", help='"all", an ID, IDs or a section, e.g. "3.5 Cart"')
    sub.add_parser("status").add_argument("target", nargs="?", default="")
    args = parser.parse_args()

    import chromadb

    from rag_assistant.analysis import Analyzer
    from rag_assistant.index import CHROMA_PATH, open_collection
    from rag_assistant.llm import RunStopped
    from rag_assistant.providers import make_client, spent
    from rag_assistant.notes import NOTES_FILE
    from rag_assistant.oq_links import build_lookup
    from rag_assistant.retrieve import Retriever
    from rag_assistant.rules import load_rules
    from rag_assistant.testdata import open_testdata

    retriever = Retriever(open_collection(chromadb.PersistentClient(path=str(CHROMA_PATH))), embedder=None)
    review = ReviewFile()
    if args.command == "analyze":
        try:
            data = open_testdata()  # before any model call: a wrong address stops here
            llm = make_client()
            facts = build_lookup(retriever, llm, NOTES_FILE)  # R-A39
            if answered := import_review_answers(review, facts, "review file", "PO"):
                print("\n".join(answered))
                facts = build_lookup(retriever, llm, NOTES_FILE)  # with the answers as notes
            lines = run_analysis(Analyzer(facts, llm, load_rules(), data=data), args.target, review,
                                 progress=lambda line: print(line, flush=True))
        except ValueError as e:  # a setting or the target is wrong
            raise SystemExit(f"Error: {e}")
        except RunStopped as e:  # the review file is saved after every requirement
            raise SystemExit(f"{e}\nFinished requirements are saved. The same command goes on with the rest.")
        print(f"\n{spent()}")
        failed = [x.split(":")[0] for x in lines if "FAILED" in x]
        if failed:
            print(f"\n{len(failed)} failed (is the model reachable?). Run the same command again: "
                  "finished ones are kept, only these are tried.")
        print(f"\nReview it in {REVIEW_FILE}, then set reviewed: yes.")
        return
    facts = build_lookup(retriever, None, NOTES_FILE)
    targets = facts.lookup(args.target) if args.target else [facts.facts(i) for i in review.sections]
    approved, waiting = gate(targets, review)
    for a in approved:
        c = a.analysis
        print(f"APPROVED {c.facts.id} v{a.version}: {len(c.conditions)} conditions, "
              f"{sum(x.status != 'Draft' for x in c.conditions)} not Draft, {len(a.comments)} comments")
    for w in waiting:
        print(f"WAITING  {w.text}")


if __name__ == "__main__":
    main()
