"""Agent 4's results: per test case a status, what each step did and checked, the questions and the code.

Sources: data/script_runs/runs.jsonl (one line per run), output/scripts-*.md (the words for each step)
and the script itself: a scenario in automation/features/ with its step definitions in automation/steps/."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from script_agent.bdd import edited_by_person, scenario_of, script_text, statements
from script_agent.cases import AutoCase, read_cases
from script_agent.config import AUTOMATION
from script_agent.learn import FEEDBACK, RUNS, TAGS, last_runs, read_lines
from script_agent.passed import not_passed
from script_agent.pipeline import case_hash
from script_agent.write import feature_path
from workbench import sheet
from workbench.store import OUTPUT, Problem

ZIP = ("pages/*.ts", "features/*.feature", "steps/*.ts", "support/*.ts", "data/*.ts", "data/*.json", "*.json", "*.js", "*.md", ".env.example")


def script_of(case_id: str) -> Path:
    """The feature file that has the scenario of a test case."""
    found = [f for f in sorted((AUTOMATION / "features").glob("*.feature")) if scenario_of(f, case_id)]
    if not found:
        raise Problem(f"{case_id} has no script yet.", 404)
    return found[0]


def _records() -> tuple[dict, dict, dict]:
    runs = {r["case"]: r for r in read_lines(RUNS)}
    return runs, last_runs(RUNS), {e["case"]: e for e in read_lines(FEEDBACK)}


def _row(c: AutoCase, marked: bool, not_ready: str, runs: dict, tags: dict, reports: dict) -> dict:
    path, run = feature_path(AUTOMATION, c), runs.get(c.id)
    report = reports.get(c.id, {})
    return {"id": c.id, "title": c.title, "requirement": c.requirement_id, "area": c.area, "type": c.type,
            "case_status": c.status or "Draft", "marked": marked, "not_ready": not_ready, "has_script": bool(scenario_of(path, c.id)),
            "edited": edited_by_person(path, c.id), "result": run["status"] if run else report.get("status", ""),
            "confidence": run["confidence"] if run else report.get("confidence"),
            "at": run["at"] if run else report.get("at", ""),
            "outdated": bool(run and run["case_hash"] != case_hash(c)),
            "tag": tags[c.id]["tag"] if c.id in tags else ""}


def overview(name: str = "") -> dict:
    path = sheet.pick(name)
    marked = {c["id"] for c in sheet.read(path)["cases"] if c["automate"]}
    cases = _cases(path)
    runs, _, tags = _records()
    reports = _reports()
    refused = not_passed(path) if cases else {}
    rows = [_row(c, c.id in marked, "; ".join(d.text for d in sheet.doubts(c)), runs, tags, reports) | {"waiting": refused.get(c.id, "")} for c in cases]
    return {"workbook": path.name, "all": sheet.names(), "cases": rows, "has_report": (AUTOMATION / "cucumber-report/index.html").exists()}


def _reports() -> dict[str, dict]:
    """Test case -> its part of the newest run report that has one."""
    found: dict[str, dict] = {}
    for f in sorted(OUTPUT.glob("scripts-2*.md")):  # oldest first, so the newest wins
        text = f.read_text()
        made = re.search(r"^# Script run (.+)$", text, re.M)
        table = {m[1]: (m[2], m[3]) for m in re.finditer(r"^\| (TC-[\w-]+) .*? \| ([^|]+) \| ([^|]+) \| [^|]+ \|$", text, re.M)}
        for part in re.split(r"^## (?=TC-)", text, flags=re.M)[1:]:
            case = part.split(maxsplit=1)[0]
            status, sure = table.get(case, ("", ""))
            found[case] = {"text": part.partition("\n")[2], "file": f.name, "at": made[1] if made else "", "status": status.strip(),
                           "confidence": int(sure) if sure.strip().isdigit() else None}
    return found


def _steps(case: AutoCase, report: str, code: str) -> list[dict]:
    """Per step: the test case's words, what the script does, what it checks. The report has plain words;
    without one, the lines of code stand in."""
    lines = {int(m[1]): m[2] for m in re.finditer(r"^- Step (\d+) (.*)$", report, re.M)}
    coded = statements(code)
    out = []
    for s in case.steps:
        words = lines.get(s.no, "").removeprefix(f"{s.action}: ") if lines.get(s.no, "").startswith(f"{s.action}: ") else ""
        did, _, checked = words.partition(". Check: ")
        code_lines = coded.get(s.no, [])
        out.append({"no": s.no, "action": s.action, "expected": s.expected,
                    "did": did or "\n".join(x for x in code_lines if not x.startswith("await expect")),
                    "checked": checked or "\n".join(x for x in code_lines if x.startswith("await expect"))})
    return out


def _cases(path: Path) -> list[AutoCase]:
    try:
        return read_cases(path, marked_only=False)[0]
    except ValueError:  # an Excel from before Agent 4 has no Automation column
        return []


def _find(case_id: str, name: str) -> tuple[Path, AutoCase]:
    """The test case in the named Excel. Without a name: in the newest one that has it."""
    for n in [name] if name else sheet.names():
        path = sheet.pick(n)
        if case := next((c for c in _cases(path) if c.id == case_id), None):
            return path, case
    raise Problem(f"{case_id} is not in {name or 'any test case Excel'}.", 404)


def show(case_id: str, name: str = "") -> dict:
    path, case = _find(case_id, name)
    row = next(r for r in overview(path.name)["cases"] if r["id"] == case_id)
    report = _reports().get(case_id, {"text": "", "file": "", "at": ""})
    try:
        file = script_of(case_id)
        code = script_text(file, case_id)
    except Problem:
        file, code = None, ""
    run = _records()[0].get(case_id)
    text = report["text"]
    error = re.search(r"^- Error:\n\n```\n(.*?)\n```", text, re.M | re.S)
    return {**row, "workbook": path.name, "path": str(file) if file else "", "code": code,
            "steps": _steps(case, text, code), "report": report["file"], "tags": TAGS, "error": error[1] if error else "",
            "reasons": run["reasons"] if run else re.findall(r"^- (?:Lower confidence|Note): (.+)$", text, re.M),
            "questions": [i for i in sheet.read(path)["items"] if i["cases"] == case_id and i["type"] == "automation"],
            "can_tag": case_id in _records()[1], "on_record": run is not None}


def project_zip() -> bytes:
    """The Cucumber project to run elsewhere: no login details, no installed packages, no run output."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted({f for pattern in ZIP for f in AUTOMATION.glob(pattern) if f.is_file()}):
            z.write(f, f"automation/{f.relative_to(AUTOMATION)}")
    return buffer.getvalue()
