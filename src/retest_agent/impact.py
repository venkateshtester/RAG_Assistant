"""Which test cases a fixed bug touches, levels 1 to 3. Code only: every choice has a reason a person can check."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from rag_assistant.ids import expand, ids_in, module_of
from retest_agent.bugs import Bug

CASE_ID = re.compile(r"\bTC-[A-Z0-9]+(?:-[A-Z0-9]+)*\b", re.I)
# Words of module names that say too little on their own.
COMMON = {"and", "home", "order", "details", "product", "products", "session", "tools", "practice"}


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    requirement: str
    module: str
    defects: tuple[str, ...] = ()  # the Excel's Defect ID column


@dataclass(frozen=True)
class Requirement:
    id: str
    text: str
    section: str  # "3.5 Cart"
    linked: tuple[str, ...] = ()

    @property
    def module(self) -> str:
        return module_of(self.section)


@dataclass
class Choice:
    case: Case
    level: int
    why: str
    own: bool = False  # the test case that proves this very bug


@dataclass
class Impact:
    bug: Bug
    requirements: list[str] = field(default_factory=list)
    choices: list[Choice] = field(default_factory=list)
    uncovered: dict[str, str] = field(default_factory=dict)  # requirement -> why it matters; it has no test case
    notes: list[str] = field(default_factory=list)

    @property
    def matched(self) -> bool:
        return bool(self.requirements)


def words_of(module: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", module.lower()) if w not in COMMON}


def named_modules(bug: Bug, modules: list[str]) -> dict[str, str]:
    """Module -> where the list names it."""
    out = {}
    for m in modules:
        name = bug.module.lower()
        if name and (name == m.lower() or words_of(m) & set(re.findall(r"[a-z]{4,}", name))):
            out[m] = f'the list gives the module "{bug.module}"'
        elif hit := sorted(words_of(m) & set(re.findall(r"[a-z]{4,}", bug.words.lower()))):
            out[m] = f'the bug text says "{hit[0]}"'
    return out


def find(bug: Bug, cases: list[Case], requirements: dict[str, Requirement]) -> Impact:
    out, by_id = Impact(bug, notes=list(bug.notes)), {c.id.upper(): c for c in cases}
    taken: set[str] = set()

    def choose(some: list[Case], level: int, why: str | Callable[[Case], str], own: bool = False) -> None:
        for c in some:
            if c.id not in taken:
                taken.add(c.id)
                out.choices.append(Choice(c, level, why if isinstance(why, str) else why(c), own))

    # Level 1: the bug's own test case, then the others of its requirement.
    named = [i.upper() for i in dict.fromkeys(CASE_ID.findall(f"{bug.case} {bug.words}"))]
    out.notes += [f"{i} is not in the Excel" for i in named if i not in by_id]
    choose([by_id[i] for i in named if i in by_id], 1, "The list names this test case for the bug", own=True)
    choose([c for c in cases if bug.id.upper() in (d.upper() for d in c.defects)], 1, "The Excel has this bug in its Defect ID", own=True)
    said = {i: expand(i, requirements) for i in ids_in(f"{bug.requirement} {bug.words}")}  # "UC-AB-002" is all its views
    out.notes += [f"{i} is not in the requirements" for i, meant in said.items() if not meant]
    reqs = [r for meant in said.values() for r in meant]
    out.requirements = list(dict.fromkeys([c.case.requirement for c in out.choices] + [i for i in reqs if i in requirements]))
    if out.requirements and not any(c.own for c in out.choices):
        out.notes.append("no test case is named for this bug, so its fix cannot be proven yet. Name the one that shows it, or write one")
    for r in out.requirements:
        choose([c for c in cases if c.requirement == r], 1, f"Same requirement as the bug ({r})")

    # Level 2: linked rows, also through one row in between (FR-31 and FR-33 share GAP-03).
    linked: dict[str, str] = {}
    for r in out.requirements:
        for a in requirements[r].linked if r in requirements else ():
            linked.setdefault(a, f"{a} is linked to {r}")
            for b in requirements[a].linked if a in requirements else ():
                linked.setdefault(b, f"{b} is linked to {r} through {a}")
    linked = {r: why for r, why in linked.items() if r not in out.requirements}
    for r, why in linked.items():
        choose([c for c in cases if c.requirement == r], 2, f"Linked requirement: {why}")

    # Level 3: the rest of the module.
    modules = {requirements[r].module: f"it is the module of {r}" for r in reversed(out.requirements) if r in requirements}
    for c in out.choices:
        if c.level == 1:
            modules.setdefault(c.case.module, f"it is the module of {c.case.id}")
    known = list(dict.fromkeys([c.module for c in cases] + [r.module for r in requirements.values() if r.id.startswith(("FR-", "UC-", "JOB-"))]))
    for m, why in named_modules(bug, known).items():
        modules.setdefault(m, why)
    for m, why in modules.items():
        choose([c for c in cases if c.module == m], 3, f"Same module, {m}: {why}")

    # What cannot be tested: impacted requirements without a test case.
    have = {c.requirement for c in cases}
    for r in out.requirements:
        out.uncovered[r] = "the bug's own requirement"
    for r, why in linked.items():
        if r.startswith(("FR-", "BR-", "NFR-", "UC-", "JOB-")):  # a GAP is tested through its requirement
            out.uncovered.setdefault(r, why)
    for r in requirements.values():
        if r.id.startswith(("FR-", "UC-", "JOB-")) and r.module in modules:
            out.uncovered.setdefault(r.id, f"same module, {r.module}")
    out.uncovered = {r: why for r, why in out.uncovered.items() if r not in have}
    if not out.matched:
        out.notes.append("the list does not say which test case or requirement this bug belongs to. Add one of them and run again"
                         + ("" if modules else "; no module is named either, so nothing was selected"))
    return out


@dataclass
class Selected:
    """One test case over all bugs: listed once, at its lowest level."""

    case: Case
    level: int
    bugs: list[str]
    why: list[str]
    own: bool


def together(impacts: list[Impact]) -> list[Selected]:
    out: dict[str, Selected] = {}
    for i in impacts:
        for c in i.choices:
            s = out.setdefault(c.case.id, Selected(c.case, c.level, [], [], False))
            s.level, s.own = min(s.level, c.level), s.own or c.own
            s.bugs.append(i.bug.id)
            s.why.append(f"{i.bug.id}: {c.why}")
    return sorted(out.values(), key=lambda s: (s.level, not s.own, s.case.id))
