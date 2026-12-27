"""What is kept of a run: one history line per test case, and a report with the screenshots."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from execution_agent.verdict import CaseResult
from rag_assistant.providers import spent
from script_agent.cases import AutoCase
from script_agent.config import Site, TestData, digest

HISTORY = Path("data/execution/runs.jsonl")


def steps_hash(case: AutoCase) -> str:
    """Changes when what was tested changes: a Pass for older steps is out of date."""
    return digest(json.dumps([case.preconditions, case.test_data, *([s.action, s.expected] for s in case.steps)]))


def record(r: CaseResult, stamp: str, xlsx: Path, folder: Path, site: Site) -> dict:
    return {"at": datetime.now().isoformat(timespec="seconds"), "run": stamp, "env": site.label, "site": site.base_url, "xlsx": str(xlsx), "case": r.case.id,
            "requirement": r.case.requirement_id, "steps_hash": steps_hash(r.case), "status": r.status, "reason": r.reason,
            "look": r.look, "prepared": r.prepared, "seconds": r.seconds,
            "steps": [{"no": s.no, "action": s.action, "expected": s.expected, "status": s.status, "did": s.did, "saw": s.saw,
                       "reason": s.reason, "shots": [str(p.relative_to(folder)) for p in s.shots],
                       "files": [{"file": str(p.relative_to(folder)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in s.files]} for s in r.steps]}


def cell(text: str) -> str:
    """Page text may hold | or line breaks, which would break the table."""
    return " ".join(text.split()).replace("|", "\\|") or "-"


def report(results: list[CaseResult], warnings: list[str], xlsx: Path, model: str, folder: Path, where: str = "") -> str:
    count = {s: sum(r.status == s for r in results) for s in dict.fromkeys(r.status for r in results)}
    out = [f"# Test execution {datetime.now():%Y-%m-%d %H:%M}", "", f"- Test cases: {xlsx}", *([f"- Environment: {where}"] if where else []), f"- Model: {model}", f"- {spent()}",
           "- Result: " + (", ".join(f"{n} {s}" for s, n in count.items()) or "no test case is marked in Functional_Execution"), "",
           "| Test case | Result | Why | Seconds |", "|---|---|---|---|"]
    out += [f"| {r.case.id} {cell(r.case.title)} | **{r.status}** | {cell(r.reason)} | {r.seconds:.0f} |" for r in results]
    for r in results:
        out += ["", f"## {r.case.id} {r.case.title}: {r.status}", ""]
        if r.reason:
            out.append(f"- **Why:** {r.reason}")
        out += [f"- **Look here first:** {x}" for x in r.look]
        out += [f"- **Set up by the agent before step 1:** {x}" for x in r.prepared]
        out += [f"- Start of the test, signed in: [{p.stem}]({p.relative_to(folder)})" for p in r.start]
        if r.steps:
            out += ["", "| Step | Action | Expected | Result | What the agent did | What it saw | Evidence |", "|---|---|---|---|---|---|---|"]
        for s in r.steps:
            links = " ".join(f"[{p.stem}]({p.relative_to(folder)})" for p in s.shots)
            links += "".join(f" [{p.name}](<{p.relative_to(folder)}>)" for p in s.files)
            out.append(f"| {s.no} | {cell(s.action)} | {cell(s.expected)} | {s.status} | {cell(s.did)} | {cell(s.saw or s.reason)} | {links or '-'} |")
    if warnings:
        out += ["", "## Warnings", ""] + [f"- {w}" for w in warnings]
    return "\n".join(out) + "\n"


def save(results: list[CaseResult], warnings: list[str], xlsx: Path, model: str, folder: Path, data: TestData, where: str = "") -> Path:
    path = folder / "report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data.mask(report(results, warnings, xlsx, model, folder, where)))
    return path
