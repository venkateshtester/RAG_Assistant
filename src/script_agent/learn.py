"""Learn from reviews: a tag per script, the original next to the correction, and an example library.

  data/script_runs/runs.jsonl    what each run made (written by pipeline.generate)
  data/script_feedback.jsonl     one line per tag, with the original and the corrected script
  data/script_examples.json      examples made from corrections, rebuilt every 50 tags

The model never writes TypeScript, so a correction is translated back into the lines the model does
write: `expect(page).toHaveURL(... === "/cart.php")` becomes `URL | /cart.php`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from script_agent.config import AUTOMATION, HASH, TestData, digest

RUNS = Path("data/script_runs/runs.jsonl")
FEEDBACK = Path("data/script_feedback.jsonl")
EXAMPLES = Path("data/script_examples.json")
TAGS = ("accepted", "minor-edit", "rewrite")
REFRESH_EVERY = 50  # tags between two rebuilds of the library
PER_QUESTION = 3  # a small model loses the page when the prompt is full of examples


def read_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def add_line(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def leaks(text: str, data: TestData) -> bool:
    """Is a login detail written out in this text? (R-S04, R-S25)"""
    return data.mask(text) != text or any(re.search(rf"[\"'`]{re.escape(data.values[n])}[\"'`]", text) for n in data.secret)


# ---- from TypeScript back to the model's own lines ---------------------------------------------------

STEP = re.compile(r'^ *await test\.step\("(\d+)\. .*?", async \(\) => \{\n(.*?)^ {4}\}\);', re.M | re.S)


def statements(script: str) -> dict[int, list[str]]:
    """{step number: its statements}, comments left out."""
    out = {}
    for no, body in STEP.findall(script):
        body = re.sub(r"^\s*//.*$", "", body, flags=re.M)
        out[int(no)] = [" ".join(s.split()) for s in re.split(r";\s*(?:\n|$)", body) if s.strip()]
    return out


def _value(code: str) -> str:
    code = code.strip()
    if m := re.fullmatch(r"testData\.(\w+)", code):
        return f"{{{{{m[1]}}}}}"
    m = re.fullmatch(r"([\"'`])(.*)\1", code)
    return m[2].replace('\\"', '"') if m else ""


def _element(code: str) -> str:
    m = re.fullmatch(r"\w+Page\.(\w+)", code)
    return f"<ref of {m[1] if m else code.removeprefix('page.')}>"


def as_line(statement: str) -> str:
    """One statement as the model would write it, or '' when the agent has no such line."""
    if m := re.fullmatch(r"await expect\(page\)\.toHaveURL\((.+)\)", statement):
        address = re.search(r"[\"'`](/[^\"'`]*)[\"'`]", m[1])
        return f"URL | {address[1]}" if address else ""
    if m := re.fullmatch(r"await expect\((.+)\)\.(toContainText|toHaveText|toHaveValue|toBeVisible)\((.*)\)", statement):
        if m[2] == "toBeVisible":
            return f"VISIBLE | {_element(m[1])}"
        value = _value(m[3])
        return f"{'VALUE' if m[2] == 'toHaveValue' else 'TEXT'} | {_element(m[1])} | {value}" if value else ""
    if m := re.fullmatch(r"await page\.keyboard\.press\((.+)\)", statement):
        return f"PRESS | {_value(m[1])}"
    if m := re.fullmatch(r"await (.+)\.(fill|click|selectOption)\((.*)\)", statement):
        if m[2] == "click":
            return f"CLICK | {_element(m[1])}"
        value = _value(m[3])
        return f"{'FILL' if m[2] == 'fill' else 'SELECT'} | {_element(m[1])} | {value}" if value else ""
    return ""


def compare(original: str, corrected: str) -> tuple[list[dict], list[str]]:
    """What the reviewer changed, step by step: usable examples, and changes the agent has no line for."""
    before, after = statements(original), statements(corrected)
    found, untaught = [], []
    for no, old in before.items():
        for kind, is_check in (("act", False), ("check", True)):
            a = [s for s in old if s.startswith("await expect") == is_check]
            b = [s for s in after.get(no, []) if s.startswith("await expect") == is_check]
            if a == b:
                continue
            better = [as_line(s) for s in b]
            if b and all(better):
                found.append({"step": no, "kind": kind, "not": [as_line(s) or s for s in a], "better": better})
            else:
                untaught.append(f"step {no}: {'; '.join(b) or 'removed'}")
    return found, untaught


# ---- the tag -------------------------------------------------------------------------------------------

def last_runs(path: Path = RUNS) -> dict[str, dict]:
    """The newest result of each test case that produced a script."""
    return {r["case"]: r for r in read_lines(path) if r["script_hash"]}


def _original(record: dict, script: str, runs: Path) -> str:
    """What the agent wrote: the version whose hash is in the script's first line, else the last run's."""
    first = script.partition("\n")[0]
    wanted = first.removeprefix(HASH).strip() if first.startswith(HASH) else record["script_hash"]
    for f in sorted(runs.parent.glob("*.ts"), reverse=True):
        if digest(text := f.read_text()) == wanted:
            return text
    raise ValueError(f"the agent's own version of {record['case']} is not in {runs.parent}")


def tag(case_id: str, value: str, reason: str, data: TestData, test: Callable[[Path], str], root: Path = AUTOMATION,
        runs: Path = RUNS, feedback: Path = FEEDBACK) -> dict:
    """Store one review (R-S26). `test` runs the corrected script and returns its error, or ''."""
    record = last_runs(runs).get(case_id)
    if not record:
        raise ValueError(f"no script of {case_id} is on record: run generate for it first")
    path = root / record["script"]
    if not path.exists():
        raise ValueError(f"{path} does not exist")
    text = path.read_text()
    original = _original(record, text, runs)
    corrected = text.partition("\n")[2] if text.startswith(HASH) else text
    changed = corrected != original
    if value == "accepted" and changed:
        raise ValueError(f"{path} was edited, so it is not accepted as written: use minor-edit or rewrite")
    if value == "minor-edit" and not changed:
        raise ValueError(f"{path} is unchanged: correct it first, or use accepted")
    if value == "rewrite" and not changed and not reason:
        raise ValueError("a rewrite without a corrected script needs --reason, or nothing can be learned from it")
    if leaks(corrected + reason, data):  # R-S25
        raise ValueError("a login detail is written out in the script or the reason: use testData instead")
    if changed and (error := test(path)):  # a broken correction would teach a broken habit
        raise ValueError(f"the corrected script does not pass, so it was not stored: {data.mask(error)}")
    found, untaught = compare(original, corrected) if changed else ([], [])
    steps = {s["no"]: s for s in record["steps"]}
    event = {"at": datetime.now().isoformat(timespec="seconds"), "case": case_id, "type": record["type"],
             "tag": value, "reason": reason, "original_hash": digest(original), "corrected_hash": digest(corrected),
             "examples": [{**e, "action": steps[e["step"]]["action"], "expected": steps[e["step"]]["expected"]}
                          for e in found if e["step"] in steps],
             "untaught": untaught, "original": original, "corrected": corrected if changed else ""}
    same = ("case", "tag", "original_hash", "corrected_hash")
    if any(all(e[k] == event[k] for k in same) for e in read_lines(feedback)):
        raise ValueError(f"this review of {case_id} is already stored")
    add_line(feedback, event)
    return event


# ---- the library ---------------------------------------------------------------------------------------

def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 3}


@dataclass
class Library:
    examples: list[dict] = field(default_factory=list)
    events: int = 0  # how many tags it was built from

    @classmethod
    def load(cls, path: Path = EXAMPLES) -> Library:
        return cls(**json.loads(path.read_text())) if path.exists() else cls()

    def pick(self, kind: str, action: str, expected: str, type_: str) -> list[dict]:
        """The few examples closest to this step. None at all is better than an unrelated one."""
        here = words(f"{action} {expected}")
        scored = [(len(here & words(f"{e['action']} {e['expected']}")), e["type"] == type_, n)
                  for n, e in enumerate(self.examples) if e["kind"] == kind]
        best = sorted((s for s in scored if s[0] >= 2), reverse=True)[:PER_QUESTION]
        return [self.examples[n] for _, _, n in best]


def prompt_text(examples: list[dict]) -> str:
    """'' without examples, so the prompt is exactly the old one until something was learned."""
    if not examples:
        return ""
    out = ["\n\nCORRECTIONS by reviewers in other scripts. Learn the kind of choice; take refs and texts from the page you see:"]
    for e in examples:
        out += [f"- step: {e['action']} | expected: {e['expected']}", f"  not: {' ; '.join(e['not']) or 'nothing'}",
                f"  better: {' ; '.join(e['better'])}"]
    return "\n".join(out)


def refresh(force: bool = False, feedback: Path = FEEDBACK, library: Path = EXAMPLES) -> tuple[Library, bool]:
    """Rebuild the library when 50 new tags came in (or when asked). Returns it, and whether it was rebuilt."""
    current, events = Library.load(library), read_lines(feedback)
    if not force and len(events) - current.events < REFRESH_EVERY:
        return current, False
    newest = {(e["case"], x["step"], x["kind"]): {"case": e["case"], "type": e["type"], "reason": e["reason"], **x}
              for e in events for x in e["examples"]}  # a later correction of the same step replaces the earlier one
    fresh = Library(list(newest.values()), len(events))
    library.parent.mkdir(parents=True, exist_ok=True)
    library.write_text(json.dumps(vars(fresh), indent=1, ensure_ascii=False))
    return fresh, True
