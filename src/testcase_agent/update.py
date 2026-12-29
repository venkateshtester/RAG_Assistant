"""testcase_agent update: one command from a resolved Excel to updated test cases in that Excel.

  uv run python -W ignore -m testcase_agent update output/testcases-....xlsx --author "Asha" --role PO

What it does, in order:
1. Reads the Review column (as import does) and the Open items rows whose Status is Resolved and
   that have an Answer. Each answer becomes a context note for every requirement on its row (R-A15).
   An answer on a row still marked Open is not used yet.
2. Re-analyses the requirements those answers touch (Agent 1, R-A18), plus any requirement in the
   sheet whose approved analysis is newer than its test cases there.
3. Approval (R-A17 still holds: no test cases from an analysis nobody approved):
   - a requirement whose previous version was approved is approved again by this command, because
     its changes come from the answers a person just gave; a comment in the review file says so;
   - NOT when the re-analysis found a new CONFLICT (the answer contradicts the requirement or a
     change request): a person decides that in data/review/analysis_review.md (R-A16);
   - NOT when it was never approved: it waits for its first review, as before.
4. Writes the updated test cases INTO the same Excel, in place of the old rows of those
   requirements; every other row stays as the team left it. A copy of the file from before the
   update is kept in output/history/. New and changed test cases still get the review in the Excel.
"""

from __future__ import annotations

import json
import shutil
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from rag_assistant.ids import is_id
from rag_assistant.llm import RunStopped
from rag_assistant.review import (REVIEW_FILE, ReviewFile, ReviewSection, gate, import_review_answers,
                                  review_hash, run_analysis)
from testcase_agent import feedback, register
from testcase_agent.export import norm, update_excel, update_json
from testcase_agent.generate import number_open_items, one_entry_per_question

HISTORY = Path("output/history")


def lock_file(xlsx: Path) -> Path:
    """The file Excel keeps next to a workbook while it is open (~$name.xlsx)."""
    return xlsx.parent / f"~${xlsx.name}"


def _rows(ws) -> list[dict]:
    header = [norm(c.value) for c in ws[1]]
    return [dict(zip(header, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]


def _ids(cell) -> list[str]:
    return [x.strip() for x in str(cell or "").split(",") if is_id(x.strip()) and not x.strip().startswith("GAP-")]  # GAP rows come with their requirement


def resolved_requirements(xlsx: Path) -> set[str]:
    """Requirements on Open items rows that are Resolved and have an Answer."""
    out: set[str] = set()
    for r in _rows(load_workbook(xlsx)["Open items"]):
        if str(r.get("status") or "").strip().lower() == "resolved" and str(r.get("answer") or "").strip():
            out.update(_ids(r.get("requirement id")))
    return out


def out_of_date(xlsx: Path, review: ReviewFile) -> set[str]:
    """Requirements in the sheet whose approved analysis is not the one their rows came from:
    a version the sheet does not have, approved after the sheet listed it as awaiting review, or
    edited by the reviewer since its test cases were written (lines, comments, answers)."""
    js = xlsx.with_suffix(".json")
    hashes = json.loads(js.read_text()).get("review_hashes", {}) if js.exists() else {}
    wb = load_workbook(xlsx)
    versions: dict[str, set[int]] = {}
    for r in _rows(wb.worksheets[0]):
        if r.get("test case no") and r.get("requirement id"):
            versions.setdefault(str(r["requirement id"]), set()).add(int(r.get("version") or 0))
    awaiting = {i for r in _rows(wb["Open items"]) if r.get("type") == "awaiting review"
                for i in _ids(r.get("requirement id"))}
    out = set()
    for rid, s in review.sections.items():
        if not s.reviewed:
            continue
        if (rid in versions and s.version not in versions[rid]) or rid in awaiting:
            out.add(rid)
        elif rid in hashes and hashes[rid] != review_hash(s):
            out.add(rid)
    return out


def coverage_path(xlsx: Path) -> Path:
    """output/testcases-<stamp>.xlsx -> output/coverage-<stamp>.xlsx: the report written with it."""
    name = xlsx.name
    return xlsx.with_name(name.replace("testcases-", "coverage-", 1) if name.startswith("testcases-")
                          else f"coverage-{name}")


def refresh_coverage(xlsx: Path, facts, review: ReviewFile, history: Path = HISTORY, today: str = "") -> Path:
    """Rebuild the coverage report from everything now in the test case file (after an update),
    so it never lags behind the Excel. The previous report is kept in output/history/."""
    from testcase_agent import coverage
    from testcase_agent.generate import GenerationResult

    js = xlsx.with_suffix(".json")
    full = GenerationResult(**json.loads(js.read_text()))
    ids = sorted({tc.requirement_id for tc in full.test_cases})
    approved, _ = gate(facts.lookup(" ".join(ids)), review) if ids else ([], [])
    approved = [a for a in approved if a.analysis.facts.id in ids]
    req_rows, crit_rows = coverage.build(coverage.requirement_metadata(facts), review.sections, approved, full)
    path = coverage_path(xlsx)
    if path.exists():
        history.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, history / f"{path.stem}-before-update-{datetime.now().strftime('%Y-%m-%d-%H%M%S')}.xlsx")
    coverage.write(path, req_rows, crit_rows, full, {
        "Run": f"updated {today or date.today().isoformat()} by testcase_agent update",
        "Target": f"everything in {xlsx.name}", "Test cases file": xlsx.name})
    return path


def apply_review_answers(items, review: ReviewFile, register_path: Path | None = None) -> int:
    """An item answered in the review file is Resolved in the Open items sheet, with that answer.
    The person answered it once, in the review file; they are not asked again in the Excel."""
    from rag_assistant.review import ITEM_LABEL, item_answers
    from testcase_agent.generate import item_requirements

    done = 0
    for item in items:
        label = ITEM_LABEL.get(item.type)
        if label is None or item.status == "Resolved":
            continue
        for rid in item_requirements(item):
            s = review.sections.get(rid)
            if s is None:
                continue
            answer = next((a for (lab, text), a in item_answers(s).items()
                           if lab == label and (text.strip() == item.text.strip() or item.text.startswith(text.strip()))),
                          None)
            if answer:
                item.status, item.answer = "Resolved", f"{answer} (review file, {rid})"
                register.record(item.id, "Resolved", item.answer, **({"path": register_path} if register_path else {}))
                done += 1
                break
    return done


def approve_after_answers(review: ReviewFile, before: dict[str, ReviewSection | None], analysed: list[str],
                          author: str, role: str, today: str) -> tuple[list[str], list[str]]:
    """Step 3 of the module docstring. Returns (approved by this command, held for a person)."""
    approved, held = [], []
    for rid in analysed:
        old, new = before.get(rid), review.sections.get(rid)
        if new is None or new.reviewed:
            continue
        if old is None or not old.reviewed:
            held.append(f"{rid}: not approved before; review v{new.version} in {REVIEW_FILE}, then run update again")
            continue
        conflicts = [x for x in new.lines if x.startswith("CONFLICT") and x not in old.lines]
        if conflicts:
            held.append(f"{rid}: the answer conflicts with the requirement ({conflicts[0].split('|', 1)[-1].strip()}). "
                        f"Decide in {REVIEW_FILE} (fix the line or the answer), set reviewed: yes, run update again")
            continue
        review.approve(rid, f"approved by update ({author}, {role}, {today}): v{old.version} was approved and the "
                            "changes come from answered Open items; check the new test cases in the Excel")
        approved.append(rid)
    return approved, held


def run_update(xlsx: Path, author: str, role: str, *, build_facts, make_analyzer, make_agent,
               review: ReviewFile | None = None, application: str = "", notes_path: Path | None = None,
               register_path: Path | None = None, feedback_file: Path | None = None,
               decisions_file: Path | None = None, history: Path = HISTORY, today: str | None = None,
               say=print) -> dict:
    """The whole update. build_facts() reads the facts (called again after the answers are stored),
    make_analyzer(facts) is Agent 1, make_agent() is Agent 2; tests pass fakes."""
    today = today or date.today().isoformat()
    js = xlsx.with_suffix(".json")
    if lock_file(xlsx).exists():
        raise RuntimeError(f"{xlsx.name} is open in Excel. Save and close it, then run update again.")
    if not js.exists():
        raise FileNotFoundError(f"{js} not found: update needs the JSON that generate wrote next to the Excel")
    review = review or ReviewFile()
    kw = lambda **k: {n: v for n, v in k.items() if v is not None}  # noqa: E731  (keep module defaults)

    history.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    backup = history / f"{xlsx.stem}-before-update-{stamp}.xlsx"
    shutil.copy2(xlsx, backup)
    shutil.copy2(js, backup.with_suffix(".json"))

    # 1. reviews and answers
    n = feedback.store_reviews(feedback.read_reviews(xlsx), **kw(path=feedback_file))
    feedback.store_decisions(xlsx, **kw(path=decisions_file))
    facts = build_facts()
    answers = feedback.import_answers(xlsx, author, role, known_ids=set(facts.r.by_req),
                                      known_questions=set(facts.questions), resolved_only=True,
                                      **kw(notes_path=notes_path, register_path=register_path or register.REGISTER_FILE))
    say(f"Read {n} reviews and {sum('->' in a for a in answers)} new answers from {xlsx.name}")
    for a in answers:
        say(f"  {a}")

    for a in import_review_answers(review, facts, author, role, **kw(notes_path=notes_path)):
        say(f"  {a}")

    # 2. what to update
    facts = build_facts()  # now with the answers as context notes
    known = set(facts.r.by_req)
    targets = sorted((resolved_requirements(xlsx) | out_of_date(xlsx, review)) & known)
    if not targets:
        say("Nothing to update: no Resolved answers touch a requirement, and the sheet is up to date.")
        return {"targets": [], "approved": [], "held": [], "backup": backup}
    say(f"Requirements to update: {' '.join(targets)}")
    before = dict(review.sections)
    lines: list[str] = []

    def progress(line: str) -> None:
        lines.append(line.partition("] ")[2])  # "[1/8] FR-24: ..." -> "FR-24: ..."
        say(line)
    try:
        run_analysis(make_analyzer(facts), " ".join(targets), review, progress=progress)
    except RunStopped:  # keep the approvals of what was finished, or the next run would not know of them
        approve_after_answers(review, before, [x.split(":")[0] for x in lines if "analysed ->" in x], author, role, today)
        review.save()
        raise
    failed = [x.split(":")[0] for x in lines if "FAILED" in x]
    analysed = [x.split(":")[0] for x in lines if "analysed ->" in x]

    # 3. approval
    approved, held = approve_after_answers(review, before, analysed, author, role, today)
    review.save()

    # 4. test cases into the same Excel
    ready, waiting = gate(facts.lookup(" ".join(targets)), review)
    result = make_agent().generate(ready)
    result.review_hashes = {a.analysis.facts.id: review_hash(review.sections[a.analysis.facts.id]) for a in ready}
    for tc in result.test_cases:
        if tc.requirement_id in approved:
            tc.notes.insert(0, f"Updated {today} from answered Open items (analysis v{tc.version}); review it again.")
    result.open_items = one_entry_per_question(result.open_items + waiting, facts)  # R-T19
    number_open_items(result.open_items)
    register.sync_run(result.open_items, **kw(path=register_path))
    answered = apply_review_answers(result.open_items, review, register_path)
    counts = update_excel(result, xlsx, set(targets), application, today)
    update_json(result, js, set(targets))
    cov = refresh_coverage(xlsx, facts, review, history, today)

    say(f"\nUpdated {xlsx}: {counts['test cases']} test cases for {', '.join(a.analysis.facts.id for a in ready) or 'none'}"
        f" (replaced {counts['rows removed']} rows with {counts['rows written']}); Open items "
        f"{counts['open items added']} added, {counts['open items refreshed']} refreshed, "
        f"{counts['open items removed']} no longer raised; {answered} answered in the review file marked Resolved")
    gone = sorted({h.split(":")[0] for h in held} & set(targets))
    if gone and counts["rows removed"]:
        say(f"Old test cases of {' '.join(gone)} were taken out of the sheet: they no longer match the "
            "requirement. They come back, updated, once the requirement is approved (decisions you made in the "
            "Review column are kept and reused).")
    say(f"Coverage report rebuilt: {cov}")
    if approved:
        say(f"Approved again by update (their previous version was approved): {' '.join(approved)}")
    for h in held:
        say(f"WAITING  {h}")
    if failed:
        say(f"FAILED (is the model reachable?): {' '.join(failed)}. Run update again.")
    say(f"Before-update copy: {backup}")
    return {"targets": targets, "approved": approved, "held": held, "failed": failed, "backup": backup,
            "coverage": cov, **counts}
