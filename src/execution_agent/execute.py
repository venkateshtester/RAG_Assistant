"""Runs one test case in the browser: the step runner of the script agent, with screenshots, and without its
last question ("is there enough proof for a script?"). The verdict itself is made in verdict.py."""

from __future__ import annotations

import re
from pathlib import Path

from execution_agent.files import FileSteps
from execution_agent.setup import set_up
from script_agent.cases import AutoCase, CaseStep
from script_agent.explore import CaseRun, Explorer, StepRun
from script_agent.match import page_differs
from script_agent.mcp import BrowserError, Snapshot

GO_TO = re.compile(r"\s*(navigate to|go to|open|visit) (the )?([\w' -]+ page)\s*\.?\s*", re.I)
SECOND_LOOK = 5.0  # seconds a difference must last before it counts as a Fail


class Executor(FileSteps, Explorer):
    def __init__(self, llm, browser, site, data, trace, folder: Path):
        super().__init__(llm, browser, site, data, trace)
        self.folder = folder
        self.shots: dict[int, list[Path]] = {}  # step number -> its screenshots; 0 is the start of the case
        self.now = 0  # the step the browser is at
        self.difference = ""  # what code saw instead of the expected result; '' when it saw no difference
        self.case: AutoCase | None = None
        self.held: list[str] = []  # preconditions set up and proven
        self.failed: dict[str, str] = {}  # preconditions tried in vain, and why

    def run(self, case: AutoCase) -> CaseRun:
        self.case = case
        return super().run(case)

    def sign_in(self) -> Snapshot:
        """The sign-in, and then the other preconditions that have a recipe (R-E13)."""
        snap = super().sign_in()
        self.held, self.failed = set_up(self.browser, self.case, self.site.conventions.get("setups", []))
        self.failed = {k: self.data.mask(v) for k, v in self.failed.items()}
        if self.held or self.failed:
            self.trace({"event": "set up", "case": self.case.id, "held": self.held, "failed": self.failed})
            snap = self.settled(None, acted=False)  # the start of the test is this page now
        return snap

    def act(self, run: CaseRun, sr: StepRun, problem: str = "") -> bool:
        self.now = sr.step.no
        if self.only_reads_a_file(sr.step):
            return True  # nothing to do in the browser
        if not problem and (address := self.named_page(sr.step.action)):  # R-E10
            self.perform(run, sr, ["OPEN", address], self.browser.snapshot())
            return True
        done = super().act(run, sr, problem)
        if not done:
            self.shoot("stuck")
        elif sr.actions and sr.actions[-1].kind == "fill":
            self.browser.press("Tab")  # R-E15: many pages take a value over only when the field is left
        return done

    def named_page(self, action: str) -> str:
        """The address when the whole step is "go to the X page" and X is one known page, else ''."""
        if not (m := GO_TO.fullmatch(action)):
            return ""
        found = [paths for words, paths in self.names.items() if re.search(words, m[3], re.I)]
        known = [p for p in found[0] if p in self.site.conventions["site_map"]] if len(found) == 1 else []
        return known[0] if len(known) == 1 else ""

    def settled(self, before: Snapshot | None, acted: bool) -> Snapshot:
        """The page is calm: take the screenshot now, not after the questions to the model (R-E07)."""
        snap = super().settled(before, acted)
        self.shoot()
        return snap

    def judge(self, run: CaseRun) -> None:
        """No questions about a script. Only: does code itself see the difference that stopped the case?"""
        if run.outcome == "mismatch" and not self.difference:  # a file was already looked at twice
            self.difference = self.lasting_difference(run.steps[-1].step)
            self.shoot("end")

    def lasting_difference(self, step: CaseStep) -> str:
        """R-E04: '' when code sees no difference, or when it goes away while we wait (a slow page is not a defect)."""
        try:
            for _ in range(int(SECOND_LOOK / 0.5)):
                if not (other := page_differs(step.expected, self.browser.snapshot(), self.names)):
                    return ""
                self.browser.wait(0.5)
        except BrowserError:
            return ""
        return other

    def shoot(self, what: str = "") -> None:
        """A missing picture does not stop the test; the report names it."""
        name = (f"step-{self.now}" if self.now else "start") + (f"-{what}" if what else "") + ".png"
        path = self.folder / name
        try:
            self.browser.screenshot(path)
        except (BrowserError, OSError) as e:
            self.trace({"event": "no screenshot", "step": self.now, "error": self.data.mask(str(e))})
            return
        taken = self.shots.setdefault(self.now, [])
        if path not in taken:
            taken.append(path)
