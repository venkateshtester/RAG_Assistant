"""Load the test design rules from the rules/ folder (see rules/README.md).

The files are read again on every load, so a rule the team adds applies on the next run
without a code change. A broken rule line or a duplicate ID is an error: a silently
ignored rule is worse than a stopped run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

RULES_DIR = Path("rules")
RULE_LINE = re.compile(r"^- \*\*(R-[A-Z]+\d+)\*\* \[(code|prompt|prompt\+code)\]( \(planned\))? (.+)$")
TEAM = "team"  # rules/team.md applies to every stage


@dataclass(frozen=True)
class Rule:
    id: str
    kind: str  # "code" | "prompt" | "prompt+code"
    text: str
    stage: str  # file name without .md: "analysis", "test_cases", "team"
    planned: bool = False


def load_rules(rules_dir: Path = RULES_DIR) -> list[Rule]:
    rules: dict[str, Rule] = {}
    for path in sorted(rules_dir.glob("*.md")):
        if path.name == "README.md":
            continue
        for n, line in enumerate(path.read_text().splitlines(), start=1):
            if not line.startswith("- **R-"):
                continue
            m = RULE_LINE.match(line.strip())
            if not m:
                raise ValueError(f"{path}:{n}: rule line does not follow the format in rules/README.md")
            rule = Rule(id=m[1], kind=m[2], text=m[4].strip(), stage=path.stem, planned=bool(m[3]))
            if rule.id in rules:
                raise ValueError(f"{path}:{n}: duplicate rule ID {rule.id}")
            rules[rule.id] = rule
    return list(rules.values())


def prompt_rules(rules: list[Rule], stage: str) -> str:
    """The rules to send to the LLM for one stage: its own rules plus the team's."""
    return "\n".join(f"- {r.id}: {r.text}" for r in rules
                     if "prompt" in r.kind and not r.planned and r.stage in (stage, TEAM))
