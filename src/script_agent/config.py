"""Settings of Agent 3. Which model runs it: rag_assistant/providers.py."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from rag_assistant.providers import mask, read_env

AUTOMATION = Path("automation")
MAX_STEPS = 15  # a longer test case is a person's job to split
MAX_RETRIES = 2  # extra tries per question to the model, with the reason of the rejection
CASE_SECONDS = 600  # hard stop per test case
SNAPSHOT_CHARS = 24_000  # page text sent to the model; a cut is always reported


HASH = "// agent-hash: "  # first line of every generated script (R-S10)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class TestData:
    """Test values by name. `secret` ones come from .env and are never shown to a model or logged (R-S04)."""

    __test__ = False  # not a pytest class

    values: dict[str, str]
    about: dict[str, str]
    secret: set[str] = field(default_factory=set)
    only_for: dict[str, str] = field(default_factory=dict)  # name -> words the step must have to use it (R-S18)

    @classmethod
    def load(cls, root: Path = AUTOMATION) -> TestData:
        env = {**read_env(root / ".env"), **os.environ}
        values, about, secret, only_for = {}, {}, set(), {}
        for name, entry in json.loads((root / "data" / "test-data.json").read_text()).items():
            values[name] = env.get(entry["env"], "") if "env" in entry else entry["value"]
            about[name] = entry.get("about", "")
            if "only_for" in entry:
                only_for[name] = entry["only_for"]
            if "env" in entry:
                secret.add(name)
            if not values[name]:
                raise ValueError(f"Test data {name} is empty: set it in {root / '.env'} (see .env.example)")
        return cls(values, about, secret, only_for)

    def fits(self, name: str, step: str) -> bool:
        """A deliberately wrong value is offered only to a step that asks for one (R-S18)."""
        return name not in self.only_for or bool(re.search(rf"\b({self.only_for[name]})\b", step, re.I))

    def prompt(self, step: str) -> str:
        return "\n".join(f"{{{{{n}}}}} = {self.about[n]}" for n in self.values if self.fits(n, step))

    def mask(self, text: str) -> str:
        """Hide the login details in page text before it goes to a model or a log (R-S04)."""
        return mask(text, {n: self.values[n] for n in self.secret})


@dataclass(frozen=True)
class Site:
    base_url: str
    conventions: dict

    @classmethod
    def load(cls, root: Path = AUTOMATION) -> Site:
        env = {**read_env(root / ".env"), **os.environ}
        if not env.get("BASE_URL"):
            raise ValueError(f"BASE_URL is empty: set it in {root / '.env'}")
        return cls(env["BASE_URL"].rstrip("/"), json.loads((root / "conventions.json").read_text()))

    @property
    def host(self) -> str:
        return urlsplit(self.base_url).netloc
