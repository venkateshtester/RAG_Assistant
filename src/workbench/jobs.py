"""Runs: a button in the page starts the same command a person would type in the terminal.

To add a run, add one entry to KINDS. The command is a list, never a shell string, and every value
in it is checked first. One run at a time: the agents share one local model and the same files.

  data/ui/jobs/<id>.json   what was started, by whom, and how it ended
  data/ui/jobs/<id>.log    everything the command printed
"""

from __future__ import annotations

import json
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from rag_assistant import environment
from rag_assistant.providers import without_keys
from workbench import store
from workbench.store import Problem, one_line, output_file

JOBS = store.UI / "jobs"
PY = [sys.executable, "-W", "ignore"]
ROLES = ("PO", "Developer", "Tester")
LOG_CHUNK = 200_000


# ---- checked values --------------------------------------------------------------------------------------

def target(p: dict) -> str:
    """'all', IDs or a section, known to the index."""
    from rag_assistant.requirements import UnknownTarget
    text = one_line(p.get("target"), 600)
    if not re.fullmatch(r"[A-Za-z0-9][\w .,&/()-]*", text):
        raise Problem("Choose at least one requirement.")
    try:
        store.facts().resolve(text)
    except UnknownTarget as e:
        raise Problem(str(e))
    return text


def workbook(p: dict) -> str:
    return str(output_file(str(p.get("workbook")), r"testcases-[\w.-]+\.xlsx"))


def cases(p: dict) -> list[str]:
    found = [str(c) for c in p.get("cases") or []]
    if bad := [c for c in found if not re.fullmatch(r"TC-[\w-]+", c)]:
        raise Problem(f"Not a test case ID: {bad}")
    return found


def script_file(p: dict) -> str:
    from workbench.scripts import script_of
    return script_of(cases({"cases": [p.get("case")]})[0]).relative_to("automation").as_posix()


def tag(p: dict) -> str:
    from script_agent.bdd import tag_of
    return tag_of(cases({"cases": [p.get("case")]})[0])


def person(p: dict) -> list[str]:
    who = p["who"]
    if not who["name"] or who["role"] not in ROLES:
        raise Problem("Set your name and role first (top right). They are stored with your answers.")
    return [f"--author={who['name']}", f"--role={who['role']}"]


def eval_command(p: dict) -> list[str]:
    from rag_assistant.eval_advisor import EVALS
    if p.get("name") not in EVALS:
        raise Problem("Unknown eval.", 404)
    command = shlex.split(EVALS[p["name"]].command)
    return [sys.executable, *command[3:]] if command[:3] == ["uv", "run", "python"] else command


def document(p: dict) -> str:
    name = str(p.get("document"))
    if name not in {d.name for d in store.DOCS.glob("*.docx")}:
        raise Problem(f"There is no document {name!r} in the docs folder.", 404)
    return str(store.DOCS / name)


def tag_command(p: dict) -> list[str]:
    from script_agent.learn import TAGS
    if p.get("tag") not in TAGS:
        raise Problem(f"The review must be one of {', '.join(TAGS)}.")
    return [*PY, "-m", "script_agent", "review", *cases({"cases": [p.get("case")]}), p["tag"],
            f"--reason={one_line(p.get('reason'))}"]


# ---- the list ----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Kind:
    title: str
    command: Callable[[dict], list[str]]
    writes: tuple[str, ...] = ()  # "review", "excel": not editable in the page during the run
    cwd: str = "."
    ok: tuple[int, ...] = (0,)  # exit codes that mean: the run did its job
    opens_app: bool = False  # works in the application, so the page may choose the environment


def environment_of(k: Kind, p: dict) -> str:
    """The chosen environment, or '' for the usual one."""
    name = p.get("env") or ""
    if name and (not k.opens_app or name not in environment.available()[1]):
        raise Problem(f"There is no environment {name!r}: it needs a file automation/.env.<name>.")
    return name


def flags(p: dict, *names: str) -> list[str]:
    return [f"--{n}" for n in names if p.get(n) is True]


KINDS: dict[str, Kind] = {
    "analyse": Kind("Analyse requirements", lambda p: [*PY, "-m", "rag_assistant.review", "analyze", target(p)], ("review",)),
    "generate": Kind("Generate test cases", lambda p: [*PY, "-m", "testcase_agent", "generate", target(p), *flags(p, "fresh")]),
    "update": Kind("Update test cases", lambda p: [*PY, "-m", "testcase_agent", "update", workbook(p), *person(p)],
                   ("review", "excel")),
    "execute": Kind("Execute test cases", lambda p: [*PY, "-m", "execution_agent", "run", workbook(p),
                                                     *(["--cases", *cases(p)] if p.get("cases") else []),
                                                     *flags(p, "headed")], ("excel",), ok=(0, 1), opens_app=True),  # 1: a case could not run
    "scripts": Kind("Generate scripts", lambda p: [*PY, "-m", "script_agent", "generate", workbook(p),
                                                   *(["--cases", *cases(p)] if p.get("cases") else []),
                                                   *flags(p, "headed", "force", "fresh")], ("excel",), ok=(0, 1), opens_app=True),  # 1: a script fails
    "run_script": Kind("Run script", lambda p: ["npx", "--no-install", "cucumber-js", script_file(p), "--tags", tag(p), "-p", "default",
                                                *(["-p", "headed"] if p.get("headed") is True else [])], cwd="automation", opens_app=True),
    "tag": Kind("Store script review", tag_command, opens_app=True),
    "weekly": Kind("Weekly script report", lambda p: [*PY, "-m", "script_agent", "report"]),
    "pr_preview": Kind("Preview pull request", lambda p: [*PY, "-m", "script_agent", "pr", workbook(p)]),
    "eval": Kind("Run eval", eval_command),
    "index": Kind("Load document", lambda p: [*PY, "-m", "rag_assistant.index", document(p)], ("review",)),
}


# ---- running them -------------------------------------------------------------------------------------------

class Runner:
    def __init__(self, on_done: Callable[[dict], None] | None = None):
        self.lock = threading.Lock()
        self.process: subprocess.Popen | None = None
        self.current: dict | None = None
        self.on_done = on_done or (lambda job: None)

    def start(self, kind: str, params: dict, who: dict) -> dict:
        if kind not in KINDS:
            raise Problem("Unknown run.", 404)
        k = KINDS[kind]
        command, site = k.command({**params, "who": who}), environment_of(k, params)
        with self.lock:
            if self.current:
                raise Problem(f"\"{self.current['title']}\" is still running. Wait for it or stop it first.", 409)
            JOBS.mkdir(parents=True, exist_ok=True)
            job = {"id": f"{datetime.now():%Y%m%d-%H%M%S-%f}", "kind": kind, "title": k.title, "params": params, "by": who,
                   "command": (f"{environment.NAME}={site} " if site else "") + shlex.join(["python" if c == sys.executable else c for c in command if c not in ("-W", "ignore")]),
                   "started": datetime.now().isoformat(timespec="seconds"), "status": "running", "seconds": 0}
            log = open(JOBS / f"{job['id']}.log", "wb")
            env = without_keys(dict(os.environ)) if command[0] == "npx" else dict(os.environ)
            if site:
                env[environment.NAME] = site
            try:
                # its own process group, so Stop also reaches the browser it opened
                self.process = subprocess.Popen(command, cwd=k.cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                                start_new_session=True, env={**env, "PYTHONUNBUFFERED": "1", "FORCE_COLOR": "0"})
            except FileNotFoundError:
                raise Problem(f"The program {command[0]!r} is not installed on this computer.")
            finally:
                log.close()
            self.current = job
            self._save(job)
        store.audit(who, "started", run=kind, params=params)  # nested: an eval has a "name" too
        threading.Thread(target=self._wait, args=(job, self.process, time.monotonic()), daemon=True).start()
        return job

    def _wait(self, job: dict, process: subprocess.Popen, started: float) -> None:
        code = process.wait()
        job.update(seconds=round(time.monotonic() - started), exit_code=code,
                   status="stopped" if job.get("stopped_by") else "done" if code in KINDS[job["kind"]].ok else "failed")
        try:
            self.on_done(job)
        finally:
            self._save(job)
            with self.lock:
                self.process = self.current = None

    def stop(self, who: dict) -> None:
        """Ctrl+C first: the agents then keep finished work and clean up. Harder only if that does not help."""
        with self.lock:
            process, job = self.process, self.current
            if not process or not job:
                raise Problem("Nothing is running.", 409)
            job["stopped_by"] = who["name"] or "someone"
        store.audit(who, "stopped", run=job["kind"])

        def end() -> None:
            for sig, wait in ((signal.SIGINT, 10), (signal.SIGTERM, 5), (signal.SIGKILL, 5)):
                try:
                    os.killpg(process.pid, sig)
                    process.wait(wait)
                    return
                except subprocess.TimeoutExpired:
                    continue
                except ProcessLookupError:
                    return
        threading.Thread(target=end, daemon=True).start()

    def busy_with(self, what: str) -> None:
        """Refuse an edit of a file that the current run is going to write."""
        current = self.current
        if current and what in KINDS[current["kind"]].writes:
            raise Problem(f"\"{current['title']}\" is using this file. Save again when it has finished.", 409)

    def _save(self, job: dict) -> None:
        (JOBS / f"{job['id']}.json").write_text(json.dumps(job, indent=1))

    def get(self, job_id: str, offset: int = 0) -> dict:
        """The job and the part of its log after `offset`."""
        if not re.fullmatch(r"[\d-]+", job_id) or not (JOBS / f"{job_id}.json").exists():
            raise Problem("This run is not on record.", 404)
        current = self.current
        job = dict(current) if current and current["id"] == job_id else json.loads((JOBS / f"{job_id}.json").read_text())
        with open(JOBS / f"{job_id}.log", "rb") as f:
            f.seek(max(0, offset))
            data = f.read(LOG_CHUNK)
        if job["status"] == "running":
            data = data[:data.rfind(b"\n") + 1]  # whole lines only
            job["seconds"] = round((datetime.now() - datetime.fromisoformat(job["started"])).total_seconds())
        text = re.sub(r"\x1b\[[\d;]*[A-Za-z]", "", data.decode(errors="replace"))
        if job["kind"] in ("scripts", "run_script", "tag"):  # Playwright prints what it typed when a check fails
            from script_agent.config import TestData
            try:
                text = TestData.load(env_name=job["params"].get("env")).mask(text)
            except (ValueError, OSError) as e:  # without the login details nothing can be masked, so show the reason only
                text = f"{e}\n" if data else ""
        steps = re.findall(r"^\[(\d+)/(\d+)\]", text, re.M)
        return {**job, "log": text, "offset": max(0, offset) + len(data), "progress": [int(n) for n in steps[-1]] if steps else None}

    def recent(self, limit: int = 30, kind: str = "") -> list[dict]:
        files = sorted(JOBS.glob("*.json"), reverse=True) if JOBS.exists() else []
        jobs = (json.loads(f.read_text()) for f in files)
        return [j for j in jobs if not kind or j["kind"] == kind][:limit]

    def tidy(self) -> None:
        """At start-up: a run that was going when the server ended did not finish under our eyes."""
        for job in self.recent(1000):
            if job["status"] == "running":
                self._save({**job, "status": "interrupted"})
