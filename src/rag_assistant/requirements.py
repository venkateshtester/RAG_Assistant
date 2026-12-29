"""Requirement facts: the code-only first layer of the Requirement Analysis Agent.

Flagship #2, step 1a (docs/scope_testcase_agent.md, "Who does what"). No LLM call.

Given a requirement ID ("FR-24", "fr 24") or a section ("3.5 Cart", "Cart"), return every
requirement row with what a tester needs, copied word for word from the index:
the requirement line, acceptance criteria, Basis, priority, linked rows (GAP/BR/NFR, both
directions) and the open questions that affect it.

The document's open questions name no IDs, so which requirement each one affects is decided by
the agent's link step (oq_links.py, R-A39), for example {"oq02": ["FR-24", "GAP-04"]}.
The step 1b analysis uses these links to mark test conditions Blocked.

Change request files (docs/scope_testcase_agent.md, "Change request files") are applied here,
so everything after this layer sees the updated requirement:
- Modify: the newest approved change replaces the requirement text and criteria (R-A34)
- Remove: the requirement is withdrawn (R-A35)
- Add: the CR row is a requirement of its own, with its CR ID
- a CR row that cannot be applied, or two changes on the same day, is never guessed (R-A37)
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from rag_assistant.answer import Citation, citation_from
from rag_assistant.ids import expand, ids_in, module_of
from rag_assistant.notes import ContextNote, load_notes
from rag_assistant.retrieve import Hit
from rag_assistant.screenshots import READ_MARK

# The line that states the requirement, by row type (FR, BR, NFR, GAP), in order of preference.
REQUIREMENT_FIELDS = ("The system shall:", "Rule:", "Requirement:", "Observation:")
# The line that says how to check it. FR rows have acceptance criteria; NFR rows "How to check".
CHECK_FIELDS = ("Acceptance criteria:", "How to check:")


class UnknownTarget(ValueError):
    """The ID or section is not in the index."""


class OpenQuestion(BaseModel):
    id: str  # "oq02"
    question: str


class Screenshot(BaseModel):
    """A picture of the document that belongs to this requirement or to its section (screenshots.py)."""
    id: str  # "SCR-01"
    caption: str
    about: str  # "this requirement" | "its section"
    lines: list[str]  # "BUTTON: Continue to payment"; EXAMPLE lines are sample values
    checked: bool = False  # a person compared the lines with the picture
    before: str = ""  # the change request that changed the requirement after this picture

    def fixed(self) -> str:
        """What the screen itself says, without the sample values: the only part a result may rest on (R-V03)."""
        return "\n".join(x for x in self.lines if not x.startswith("EXAMPLE:"))


    def messages(self) -> list[str]:
        return [m for x in self.lines if x.startswith("MESSAGE: ") for m in x.removeprefix("MESSAGE: ").split("; ")]


class RequirementFacts(BaseModel):
    """One requirement row and everything linked to it. Every field comes from the index."""

    id: str
    section: str
    requirement: str
    acceptance_criteria: str
    criteria: list[str] = []  # a use case or view: its rules, one per table row or sentence (R-U02)
    elsewhere: str = ""  # the rules of the other parts of a long view: context, tested there (R-U04)
    basis_status: str  # "Observed" | "Proposed" | ""
    basis: str
    priority: str
    source: str
    text: str  # the full chunk, for the LLM prompt in step 1b
    linked: list[Citation]
    open_questions: list[OpenQuestion]  # still undecided: answered ones are removed (R-A15)
    answered: list[OpenQuestion] = []  # linked questions a note has answered (to read review lines)
    notes: list[ContextNote] = []  # context notes from the team for this requirement
    screenshots: list[Screenshot] = []
    # change requests (R-A34, R-A35, R-A37); empty for a requirement no CR touches
    changed_by: list[str] = []  # CR IDs that changed it, oldest first; the text is the newest one's
    withdrawn_by: str = ""  # the CR that removed it
    change_conflict: str = ""  # two CRs change it differently on the same day: the PO decides
    change_issue: str = ""  # this row is a CR that cannot be applied (no or unknown ID, bad Change)


# What "all" analyses: requirement rows. GAP rows are findings, tested through the requirement
# they are linked to (R-A30); Modify/Remove CR rows act through the requirement they change.
REQUIREMENT_TYPES = ("FR", "BR", "NFR", "CR", "UC", "JOB")
ALL_TARGETS = ("all", "*", "everything")
BACKGROUND_CHARS = 2500  # text of screenshots that stand under the use case, not in one of its views
SHARED_CHARS = 1200  # context sentences of a use case, and of a view, in the requirement statement

CHANGE_FIELDS = ("changed_by", "withdrawn_by", "change_conflict", "change_issue", "answered")


def change_day(meta: dict) -> datetime:
    """'Dec 25, 2026' -> a date to sort by. No readable date sorts first; upload order breaks ties."""
    try:
        return datetime.strptime(meta.get("change_date", ""), "%b %d, %Y")
    except ValueError:
        return datetime.min


def field_value(text: str, labels: tuple[str, ...]) -> str:
    """The value after the first label found: 'Priority: Must' -> 'Must'. Empty if none."""
    lines = text.splitlines()
    for label in labels:
        for line in lines:
            if line.startswith(label):
                return line[len(label):].strip()
    return ""


class FactsLookup:
    """Reads the chunks a Retriever already holds. Needs no embedding model and no LLM."""

    def __init__(self, retriever, oq_links: dict[str, list[str]], notes_file: Path | None = None):
        self.r = retriever
        self.notes_file = notes_file  # read on every lookup, so a new note applies at once
        self.questions = {cid.split("::")[-1]: cid for cid, m in retriever.metas.items()
                          if m.get("kind") == "open_question"}
        self.load_screenshots()
        self.load_changes()
        self.use_links(oq_links)

    def use_links(self, oq_links: dict[str, list[str]]) -> None:
        self.check_links(oq_links)
        self.oq_links = oq_links

    def load_screenshots(self) -> None:
        """Chunk metadata and lines per screenshot. A long one is several chunks, in order."""
        self.shots: dict[str, dict] = {}
        for cid in self.r.ids:
            if number := (meta := self.r.metas[cid]).get("screenshot"):
                shot = self.shots.setdefault(number, {**meta, "caption": field_value(self.r.texts[cid], (f"Screenshot {number}:",)), "lines": []})
                shot["lines"] += self.r.texts[cid].split(READ_MARK, 1)[-1].strip().splitlines()

    def screenshots_for(self, req_id: str, meta: dict, changed_by: str = "") -> list[Screenshot]:
        """R-V01: those naming the ID, then those of its section. After a change request: the pictures of
        the change replace the requirement's own; without any, the old ones say that they are older (R-V08)."""
        def about(name: str, before: str = "") -> list[Screenshot]:
            return [Screenshot(id=i, caption=s["caption"], about="this requirement", lines=s["lines"], checked=s["checked"], before=before)
                    for i, s in self.shots.items() if name in s.get("shows", [])]
        own = about(changed_by) if changed_by else []
        own = own or about(req_id, changed_by)
        background = [Screenshot(id=i, caption=s["caption"], about="its section", lines=s["lines"], checked=s["checked"], before=changed_by)
                      for i, s in self.shots.items() if i not in {x.id for x in own} and req_id not in s.get("shows", [])
                      and s["source"] == meta.get("source") and meta.get("section") in s.get("shows_sections", [])]
        if req_id in self.r.members:  # every view of a use case gets these: only as many as the prompt has room for
            size = 0
            background = [b for b in background if (size := size + sum(map(len, b.lines))) <= BACKGROUND_CHARS]
        return own + background

    def load_changes(self) -> None:
        """Read every change request row once, oldest first, so a newer change wins (R-A34)."""
        self.modified: dict[str, list[str]] = {}  # requirement ID -> chunk ids of its changes
        self.withdrawn: dict[str, str] = {}  # requirement ID -> the CR ID that removed it
        self.folded: dict[str, list[str]] = {}  # Modify/Remove CR ID -> the IDs it acts through
        self.change_issues: dict[str, str] = {}  # CR ID -> why it cannot be applied (R-A37)
        rows = [cid for cid in self.r.ids if self.r.metas[cid].get("change")]
        for cid in sorted(rows, key=lambda c: change_day(self.r.metas[c])):  # stable: upload order
            meta = self.r.metas[cid]
            cr, kind, affects = meta["req_id"], meta["change"], list(meta.get("affects", []))
            if kind == "Add":
                continue  # an ordinary requirement with a CR ID
            unknown = [a for a in affects if a not in self.r.by_req]
            issue = (f"Change {kind!r} is not Add, Modify or Remove" if kind not in ("Modify", "Remove")
                     else "Affects names no requirement ID" if not affects
                     else f"Affects names unknown IDs {unknown}" if unknown else "")
            if issue:  # R-A37: never guessed; a person fixes the row
                self.change_issues[cr] = issue
                continue
            self.folded[cr] = affects
            for a in affects:
                if kind == "Modify":
                    self.modified.setdefault(a, []).append(cid)
                    self.withdrawn.pop(a, None)  # a newer change brings it back
                else:
                    self.withdrawn[a] = cr
                    self.modified.pop(a, None)

    def check_links(self, oq_links: dict[str, list[str]]) -> None:
        """Fail at start-up on a typo in the links file, not silently at analysis time."""
        for oq, req_ids in oq_links.items():
            if oq not in self.questions:
                raise ValueError(f"open question links: no open question {oq!r} "
                                 f"(known: {sorted(self.questions)})")
            missing = [r for r in req_ids if r not in self.r.by_req]
            if missing:
                raise ValueError(f"open question links: {oq} names unknown IDs {missing}")

    def resolve(self, target: str) -> list[str]:
        """A target -> requirement IDs, in document order.

        "all": every requirement of every indexed document (FR, BR, NFR, CR-added), so one
        command covers the whole document. IDs win: "FR-24 and FR-25" -> both. Otherwise the
        target must name a section, either in full ("3.5 Cart") or without its number ("cart").
        """
        if target.strip().lower() in ALL_TARGETS:
            return list(dict.fromkeys(
                m["req_id"] for cid in self.r.ids if (m := self.r.metas[cid]).get("req_id")
                and m["req_id"].split("-")[0] in REQUIREMENT_TYPES and m["req_id"] not in self.folded))
        named = ids_in(target)
        if named:
            meant = {i: expand(i, self.r.by_req) for i in named}  # "UC-AB-002" is all its views
            unknown = [i for i in named if not meant[i]]
            if unknown:
                raise UnknownTarget(f"Unknown requirement IDs: {unknown}")
            named = [r for i in named for r in meant[i]]
            # "CR-02" (Modify FR-24) means the requirement it changed: analyse FR-24
            return list(dict.fromkeys(a for i in named for a in self.folded.get(i, [i])))
        wanted = target.strip().lower()
        found = [m["req_id"] for cid in self.r.ids
                 if (m := self.r.metas[cid]).get("req_id") and m["req_id"] not in self.folded
                 and wanted in (m["section"].lower(), module_of(m["section"]).lower())]
        if not found:
            raise UnknownTarget(f"No requirement ID or section matches {target!r}")
        return list(dict.fromkeys(found))

    def put_together(self, req_id: str) -> tuple[str, list[str], str]:
        """R-U02, R-U05: (statement, rules, full text) of a use case or view from its chunks. The context sentences of
        the use case (actor, precondition) go to each of its views: they stand once in the document."""
        metas = [self.r.metas[c] for c in self.r.members[req_id]]
        first = metas[0]
        shared = [m for c in self.r.use_cases[first["source"], first["use_case"]]
                  if (m := self.r.metas[c]).get("req_id", "") in ("", first["use_case"]) and m.get("req_id") != req_id]
        about = " ".join(m["context"] for m in shared if m.get("context"))[:SHARED_CHARS]
        own = " ".join(m["context"] for m in metas if m.get("context"))[:SHARED_CHARS]
        rules = [m["criterion"] for m in metas if m.get("criterion")]
        statement = ". ".join(x.strip(" .") for x in (first["name"], about, own) if x)
        return statement, rules, "\n".join([f"Section: {first['section_path']}", statement, *rules])

    def other_parts(self, req_id: str) -> str:
        """'UC-AB-002-CREATE-P2' -> the rules of UC-AB-002-CREATE, cut to what the prompt has room for."""
        whole = re.sub(r"-P\d+$", "", req_id)
        rules = [self.r.metas[c]["criterion"] for i in self.r.members if i != req_id and re.sub(r"-P\d+$", "", i) == whole
                 for c in self.r.members[i] if self.r.metas[c].get("criterion")] if req_id in self.r.members else []
        return " / ".join(rules)[:SHARED_CHARS]

    def linked_rows(self, req_id: str) -> list[Citation]:
        """Rows linked by ID. A use case has many chunks, on either side of a link: each requirement comes once."""
        found: dict[str, Citation] = {}
        for own in self.r.members.get(req_id) or [self.r.by_req[req_id]]:
            for c in self.r.linked(own):
                other = self.r.metas[c].get("req_id", "")
                if self.r.metas[c].get("change") or other == req_id or other in found:
                    continue  # a change is applied in apply_change, not context
                found[other] = citation_from(Hit(c, self.r.texts[c], self.r.metas[c], 0.0))
                if other in self.r.members:
                    found[other].id = other
        return list(found.values())

    def facts(self, req_id: str) -> RequirementFacts:
        cid = self.r.by_req[req_id]
        meta, text = self.r.metas[cid], self.r.texts[cid]
        requirement, rules = field_value(text, REQUIREMENT_FIELDS), []
        if req_id in self.r.members:
            requirement, rules, text = self.put_together(req_id)
        linked = self.linked_rows(req_id)
        notes = [n for n in (load_notes(self.notes_file) if self.notes_file else [])
                 if req_id in n.requirement_ids]
        answered = {n.answers for n in notes if n.type == "answer"}  # R-A15
        # "Open question for the product owner. ... Question: What is the maximum ...?"
        linked_qs = [OpenQuestion(id=oq, question=self.r.texts[self.questions[oq]].split("Question:", 1)[-1].strip())
                     for oq, req_ids in self.oq_links.items() if req_id in req_ids]
        questions = [q for q in linked_qs if q.id not in answered]
        facts = RequirementFacts(
            id=req_id, section=meta.get("section", ""),
            requirement=requirement, criteria=rules, elsewhere=self.other_parts(req_id),
            acceptance_criteria="; ".join(rules) if rules else field_value(text, CHECK_FIELDS),
            basis_status=meta.get("basis_status", ""), basis=meta.get("basis", ""),
            priority=meta.get("priority", ""), source=meta.get("source", ""), text=text,
            linked=linked, open_questions=questions, notes=notes,
            answered=[q for q in linked_qs if q.id in answered],
            withdrawn_by=self.withdrawn.get(req_id, ""),  # R-A35
            change_issue=self.change_issues.get(meta.get("req_id", ""), ""),  # R-A37
        )
        if changes := self.modified.get(req_id):
            self.apply_change(facts, changes)
        facts.screenshots = self.screenshots_for(req_id, meta, (facts.changed_by or [""])[-1])
        return facts

    def apply_change(self, facts: RequirementFacts, changes: list[str]) -> None:
        """R-A34: the newest change is the requirement now. The section, links and open
        questions stay: a change does not settle an open question (a person confirms, R-A36)."""
        newest = changes[-1]
        meta, text = self.r.metas[newest], self.r.texts[newest]
        facts.changed_by = [self.r.metas[c]["req_id"] for c in changes]
        same_day = [c for c in changes if change_day(self.r.metas[c]) == change_day(meta)]
        if len({field_value(self.r.texts[c], CHECK_FIELDS) for c in same_day}) > 1:  # R-A37
            ids = [self.r.metas[c]["req_id"] for c in same_day]
            facts.change_conflict = (f"{' and '.join(ids)} change {facts.id} differently on the same day "
                                     f"({meta.get('change_date') or 'no date'}). Which one applies?")
        facts.requirement = field_value(text, REQUIREMENT_FIELDS) or facts.requirement
        facts.acceptance_criteria, facts.criteria, facts.elsewhere = field_value(text, CHECK_FIELDS), [], ""
        facts.basis_status, facts.basis = meta.get("basis_status", ""), meta.get("basis", "")
        facts.priority = meta.get("priority") or facts.priority
        facts.source, facts.text = meta.get("source", ""), text

    def lookup(self, target: str) -> list[RequirementFacts]:
        return [self.facts(r) for r in self.resolve(target)]
