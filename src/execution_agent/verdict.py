"""Pass, Fail or Pending: plain rules over what happened in the browser. No model, no browser."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from execution_agent.setup import preconditions
from script_agent.cases import AutoCase
from script_agent.explore import LOOKS, CaseRun, StepRun, found
from script_agent.match import checks_differ, names_several

PASS, FAIL, PENDING, NOT_RUN = "Pass", "Fail", "Pending Result Verification", "Not run"  # the template's own words

# Preconditions that hold without any work, or that the agent sets up itself (sign-in) ...
READY = re.compile(r"\b(signed|logged)[ -](in|out)\b|\b(account|credentials)\b|\b(available|accessible|published)\b", re.I)
# ... unless they also ask for something that must be prepared first.
PREPARED = re.compile(r"\b(cart|added|applied|results?|selected|entered)\b", re.I)


@dataclass
class FileFound:
    saw: str
    proven: bool = False
    evidence: list[Path] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class StepResult:
    no: int
    action: str
    expected: str
    status: str
    did: str = ""
    saw: str = ""
    reason: str = ""
    shots: list[Path] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)  # a downloaded file and its list of differences


@dataclass
class CaseResult:
    case: AutoCase
    status: str = ""
    reason: str = ""  # why it is not a Pass
    steps: list[StepResult] = field(default_factory=list)
    look: list[str] = field(default_factory=list)  # what the reviewer should look at first
    start: list[Path] = field(default_factory=list)  # screenshot after the sign-in, before step 1
    prepared: list[str] = field(default_factory=list)  # preconditions the agent set up and proved
    seconds: float = 0.0


def not_set_up(case: AutoCase, held: list[str] = ()) -> list[str]:
    """Preconditions that are not known to hold (R-E05). `held`: the ones the agent set up and proved (R-E13)."""
    return [p for p in preconditions(case) if p not in held and (not READY.search(p) or PREPARED.search(p))]


def matched_by_model(sr: StepRun, names: dict) -> bool:
    """The checks are true on the page, but only the model says that they are what the test case expects."""
    if sr.typed and len(sr.checks) == len(sr.typed) and all(c.kind == "value" for c in sr.checks):
        return False  # the fields hold what was typed
    return names_several(sr.step.expected) or checks_differ(sr.step.expected, sr.checks, names) != ""


def decide(run: CaseRun, difference: str, shots: dict[int, list[Path]], names: dict, assumed: set[int],
           files: dict[int, FileFound] | None = None, held: list[str] = (), failed: dict[str, str] | None = None) -> CaseResult:
    """`difference`: what code itself saw instead of the expected result at the last step, or ''.
    `files`: what was found out about downloaded files, per step.
    `held`, `failed`: the preconditions the agent set up, and the ones it tried in vain with the reason."""
    case, out = run.case, CaseResult(run.case, start=shots.get(0, []), prepared=list(held), seconds=run.seconds)
    asked = {}  # step number -> why it is not settled
    for d in run.doubts:
        no = int(m[1]) if (m := re.match(r"step (\d+)\b", d.key)) else 0
        asked.setdefault(no, d.text)
    missing = [f"{p} (tried: {failed[p]})" if p in (failed or {}) else p for p in not_set_up(case, held)]
    ran = {sr.step.no: sr for sr in run.steps}
    for step in case.steps:
        r = StepResult(step.no, step.action, step.expected, NOT_RUN, shots=shots.get(step.no, []))
        out.steps.append(r)
        if (sr := ran.get(step.no)) is None:  # R-E08
            r.reason = "an earlier step stopped the test case"
            continue
        r.did = "; ".join(f"{a.kind} {a.locator} {a.value}".strip() for a in sr.actions) or ("looked at the page" if LOOKS.match(step.action) else "nothing")
        r.saw = "; ".join(found(c, c.title) for c in sr.checks)
        about_file = (files or {}).get(step.no)
        if about_file:
            r.saw, r.files = about_file.saw, about_file.evidence
            r.did = "read the downloaded file" if r.did == "nothing" else r.did
            out.look += [f"Step {step.no}: {n}" for n in about_file.notes]
        if difference and sr is run.steps[-1]:
            r.status, r.saw = FAIL, difference
            if missing:
                r.status = PENDING
                r.reason = f"{difference}. This may come from a precondition that was not set up: {'; '.join(missing)}"
        elif about_file and about_file.proven and step.no not in asked:  # R-F12
            r.status = PASS
        elif sr.checks and not sr.missing and step.no not in asked:  # R-E03
            r.status = PASS
            if matched_by_model(sr, names):
                out.look.append(f"Step {step.no}: the model judged that this is the expected result ({r.saw})")
        else:  # R-E06
            r.status = PENDING
            r.reason = f"not confirmed: {', '.join(sr.missing)}" if sr.missing else asked.get(step.no, "nothing on the page confirms it")
        if r.status != PASS and step.no in assumed:
            out.look.append(f"Step {step.no} is not in the requirement (Agent 2 assumed it), so the test case may be wrong")
        if not r.shots:
            out.look.append(f"Step {step.no} has no screenshot")

    statuses = [s.status for s in out.steps]
    if FAIL in statuses:
        out.status = FAIL
    elif statuses and all(s == PASS for s in statuses) and not run.doubts:
        out.status = PASS
    else:
        out.status = PENDING
    if out.status != PASS:
        first = next((s for s in out.steps if s.status in (FAIL, PENDING)), None)
        out.reason = asked.get(0, "") or (f"Step {first.no}: expected \"{first.expected}\", but {first.saw}" if first and first.status == FAIL
                                          else first.reason if first and first.reason.startswith("Step ")
                                          else f"Step {first.no}: {first.reason}" if first else "the test case did not finish")
    if failed:  # R-E14: a feature that cannot even be prepared may itself be broken
        out.look.append(f"Could not be set up, please check this by hand: {'; '.join(f'{p}: {why}' for p, why in failed.items())}")
    if missing and out.status == PASS:
        out.look.append(f"The agent did not set up: {'; '.join(missing)}")
    if out.status == FAIL and case.basis == "Proposed":
        out.look.append("The requirement is Proposed: the feature may not be in the app yet")
    out.look += run.notes
    return out
