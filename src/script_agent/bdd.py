"""The Cucumber files on disk: one feature file per module, one scenario per test case.

  features/<module>.feature    the scenarios of the module, in the words of the test cases
  steps/<module>.steps.ts      the code behind each step, shared by the scenarios that use the same words
  pages/<Name>Page.ts          the page classes with the locators (write.py)

"The script" of a test case is its scenario plus the step definitions it uses (script_text). Its hash stands above the
scenario, so an edit by a person in either place is noticed, and only for the test cases it touches (R-S10).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from script_agent.config import HASH, digest

STEP_LINE = re.compile(r"^[ \t]+(?:Given|When|Then|And|But) (.+?)[ \t]*$", re.M)
STEP_MARK = re.compile(r"^[ \t]+# Step (\d+)\b.*$", re.M)  # the number of the step in the Excel
DEFINITION = re.compile(r"^(?:Given|When|Then)\(\s*([\"'`])((?:\\.|(?!\1).)*)\1,.*?\{\n(.*?)^\}\);\n?", re.M | re.S)
HEADER = """// Step definitions of the module "{module}". Agent 3 adds them; two scenarios with the same words share one.
import {{ Given, Then, When }} from '@cucumber/cucumber';
import {{ expect }} from '@playwright/test';
import {{ testData }} from '../data/testData';
import type {{ ShopWorld }} from '../support/world';
"""


def slug(words: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-")


def literal(text: str) -> str:
    """The step's words as a Cucumber expression in TypeScript: ( ) { } / have a meaning there, so they are escaped."""
    return json.dumps(re.sub(r"([\\(){}/])", r"\\\1", text), ensure_ascii=False)


def words_of(quote: str, code: str) -> str:
    """The other way round: what a feature must say to reach this definition."""
    try:
        text = json.loads(f'"{code}"') if quote == '"' else re.sub(r"\\(.)", r"\1", code)
    except ValueError:  # an escape that only TypeScript knows, written by a person
        text = re.sub(r"\\(.)", r"\1", code)
    return re.sub(r"\\([\\(){}/])", r"\1", text)


def definition(keyword: str, text: str, body: str) -> str:
    return f"{keyword}({literal(text)}, async function (this: ShopWorld) {{\n{body}}});\n"


def definitions(source: str) -> dict[str, tuple[str, str]]:
    """{the step's words: (the whole definition, its body)}"""
    return {words_of(m[1], m[2]): (m[0].rstrip("\n") + "\n", m[3]) for m in DEFINITION.finditer(source)}


def used(feature: str) -> list[str]:
    return list(dict.fromkeys(STEP_LINE.findall(feature)))


def tag_of(case_id: str) -> str:
    return "@" + re.sub(r"[^A-Za-z0-9-]+", "-", case_id)


def split_feature(text: str) -> tuple[str, list[str]]:
    """(what stands above the first scenario, the scenarios). A scenario starts with the comments and tags right above it."""
    lines, starts = text.splitlines(), []
    for n, line in enumerate(lines):
        if re.match(r"\s*(Scenario|Scenario Outline|Example):", line):
            while n and re.match(r"\s*[#@]", lines[n - 1]):
                n -= 1
            starts.append(n)
    cut = [*starts, len(lines)]
    return "\n".join(lines[:cut[0]]).rstrip() + "\n", ["\n".join(lines[i:j]).rstrip() + "\n" for i, j in zip(cut, cut[1:])]


def join_feature(head: str, scenarios: list[str]) -> str:
    return "\n".join([head.rstrip() + "\n", *scenarios])


def is_of(scenario: str, case_id: str) -> bool:
    """Is this the scenario of the test case? Its tag says so."""
    return any(tag_of(case_id) in line.split() for line in scenario.splitlines() if line.lstrip().startswith("@"))


def scenario_in(text: str, case_id: str) -> str:
    return next((s for s in split_feature(text)[1] if is_of(s, case_id)), "")


def scenario_of(path: Path, case_id: str) -> str:
    """The scenario of a test case, with its hash line, or '' when there is none."""
    return scenario_in(path.read_text(), case_id) if path.exists() else ""


def hash_in(scenario: str) -> str:
    """The hash the agent left above the scenario, or ''."""
    first = scenario.partition("\n")[0].strip()
    return first.removeprefix(HASH).strip() if first.startswith(HASH) else ""


def without_hash(scenario: str) -> str:
    return scenario.partition("\n")[2] if hash_in(scenario) else scenario


class Steps:
    """All step definitions of the project, in memory until save(). Cucumber looks for a step in every file,
    so the same words may be defined only once in the whole project."""

    def __init__(self, root: Path):
        self.root = root
        self.files = {p: p.read_text() for p in sorted((root / "steps").glob("*.steps.ts"))}

    def all(self) -> dict[str, tuple[str, str]]:
        return {k: v for source in self.files.values() for k, v in definitions(source).items()}

    def add(self, keyword: str, text: str, code: list[str], module: str, where: str) -> str:
        """Define a step and return its words. A definition with the same words and code is shared; with other
        code the words get `where` behind them, so an existing step never changes its meaning (R-S39)."""
        body, known = "".join(f"  {line}\n" for line in code), self.all()
        name, n = text, 1
        while name in known and known[name][1].split() != body.split():
            name, n = f"{text} ({where}{f', {n}' if n > 1 else ''})", n + 1
        if name not in known:
            path = self.root / "steps" / f"{slug(module) or 'general'}.steps.ts"
            source = self.files.get(path) or HEADER.format(module=" ".join(module.split()) or "general")
            self.files[path] = f"{source.rstrip()}\n\n{definition(keyword, name, body)}"
        return name

    def features(self) -> dict[Path, str]:
        return {f: f.read_text() for f in sorted((self.root / "features").glob("*.feature"))}

    def keep(self, features: list[str]) -> None:
        """Drop the definitions that are used on disk, but not in these features. One that nothing uses is a person's: it stays."""
        gone = {w for f in self.features().values() for w in used(f)} - {w for f in features for w in used(f)}
        for path, source in self.files.items():
            for text, (whole, _) in definitions(source).items():
                if text in gone:
                    source = source.replace(whole, "", 1)
            self.files[path] = re.sub(r"\n{3,}", "\n\n", source).rstrip() + "\n"

    def forget(self, path: Path, case_id: str) -> None:
        """Before a scenario is written anew: drop what only its old version used."""
        texts = self.features()
        if path in texts:
            head, scenarios = split_feature(texts[path])
            texts[path] = join_feature(head, [s for s in scenarios if not is_of(s, case_id)])
        self.keep(list(texts.values()))

    def script(self, scenario: str) -> str:
        """The scenario and the code behind it, in one text."""
        known = self.all()
        return scenario.rstrip() + "\n" + "".join(
            "\n" + (known[w][0] if w in known else f"// no step definition for: {w}\n") for w in used(scenario))

    def save(self) -> None:
        (self.root / "steps").mkdir(parents=True, exist_ok=True)
        for path, source in self.files.items():
            if definitions(source) or path.exists():
                path.write_text(source)


def script_text(path: Path, case_id: str) -> str:
    """The script of a test case, without the hash line."""
    return Steps(path.parents[1]).script(without_hash(scenario_of(path, case_id)))


def edited_by_person(path: Path, case_id: str) -> bool:
    """True when the scenario or a step definition it uses no longer matches the agent's hash (R-S10)."""
    scenario = scenario_of(path, case_id)
    return bool(scenario) and hash_in(scenario) != digest(script_text(path, case_id))


def statements(script: str) -> dict[int, list[str]]:
    """{step number of the test case: its lines of code}, comments left out."""
    known, out = definitions(script), {}
    parts = STEP_MARK.split(script)
    for no, part in zip(parts[1::2], parts[2::2]):
        body = "".join(known[w][1] for w in STEP_LINE.findall(part) if w in known)
        body = re.sub(r"^\s*//.*$", "", body, flags=re.M)
        out[int(no)] = [" ".join(s.split()) for s in re.split(r";\s*(?:\n|$)", body) if s.strip()]
    return out


def without(path: Path, case_id: str, step: int, line: str, to: Path) -> tuple[Path, Path]:
    """A feature in folder `to` with only this scenario, whose step `step` lacks this line of code, and the definition
    for it. The real files are not touched, and the other steps keep their code, also when they use the same words."""
    known, text = Steps(path.parents[1]).all(), scenario_of(path, case_id)
    start = next((m.end() for m in STEP_MARK.finditer(text) if int(m[1]) == step), len(text))
    own = STEP_LINE.findall(STEP_MARK.split(text[start:])[0])
    words = next((w for w in own if w in known and line in known[w][1]), None)
    if words is None:
        raise ValueError(f"step {step} of {case_id} has no line {line!r}")
    before, _, after = known[words][1].rpartition(line)
    changed = f"{words} (one action taken out)"
    to.mkdir(parents=True, exist_ok=True)
    feature, steps = to / path.name, to / f"{path.stem}.steps.ts"
    scenario = text[:start] + text[start:].replace(f" {words}\n", f" {changed}\n", 1)
    feature.write_text(join_feature(split_feature(path.read_text())[0], [scenario]))
    steps.write_text(HEADER.format(module="proof run") + "\n" + definition(
        "When", changed, f"{before}// taken out to see whether the test notices{after}"))
    return feature, steps
