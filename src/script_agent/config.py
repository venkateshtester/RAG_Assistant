"""Settings of Agent 3. Which model runs it is decided here, by environment variables:

    SCRIPT_LLM_PROVIDER=ollama      (default) the local model of rag_assistant.config
    SCRIPT_LLM_PROVIDER=anthropic   Claude: needs credentials (ANTHROPIC_API_KEY)
    SCRIPT_LLM_PROVIDER=openai      OpenAI: needs OPENAI_API_KEY and SCRIPT_LLM_MODEL
    SCRIPT_LLM_MODEL=...            model name for the chosen provider
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

AUTOMATION = Path("automation")
MAX_STEPS = 15  # a longer test case is a person's job to split
MAX_RETRIES = 2  # extra tries per question to the model, with the reason of the rejection
CASE_SECONDS = 600  # hard stop per test case
SNAPSHOT_CHARS = 24_000  # page text sent to the model; a cut is always reported


def read_env(path: Path) -> dict[str, str]:
    """KEY=value lines of automation/.env (the same file the scripts read)."""
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text().splitlines()
             if "=" in line and not line.lstrip().startswith("#"))
    return {k.strip(): v.strip().strip("'\"") for k, v in pairs}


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
        """Hide the login details in page text before it goes to a model or a log (R-S04).

        A long value is replaced anywhere. A short one ("demo") is also an ordinary word, so it is
        replaced only as a whole field value (at the end of a snapshot line) or in quotes.
        """
        for name in sorted(self.secret, key=lambda n: -len(self.values[n])):
            value, token = re.escape(self.values[name]), f"{{{{{name}}}}}"
            if len(self.values[name]) >= 8:
                text = re.sub(value, token, text)
            else:
                text = re.sub(rf"(?m)(?<=: )\"?{value}\"?$", token, text)
                text = re.sub(rf"(?<=['\"]){value}(?=['\"])", token, text)
        return text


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
