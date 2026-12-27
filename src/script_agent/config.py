"""Settings of Agent 4. Which model runs it: rag_assistant/providers.py."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from rag_assistant import environment
from rag_assistant.providers import mask, other_logins, read_env

AUTOMATION = Path("automation")
MAX_STEPS = 15  # a longer test case is a person's job to split
MAX_RETRIES = 2  # extra tries per question to the model, with the reason of the rejection
CASE_SECONDS = 600  # hard stop per test case
SNAPSHOT_CHARS = 24_000  # page text sent to the model; a cut is always reported


HASH = "# agent-hash: "  # above every generated scenario (R-S10)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class TestData:
    """Test values by name. `secret` ones come from the file of the environment and are never shown to a model or logged (R-S04)."""

    __test__ = False  # not a pytest class

    values: dict[str, str]
    about: dict[str, str]
    secret: set[str] = field(default_factory=set)
    only_for: dict[str, str] = field(default_factory=dict)  # name -> words the step must have to use it (R-S18)
    others: dict[str, str] = field(default_factory=dict)  # the login details of the other environments: only to hide them

    @classmethod
    def load(cls, root: Path = AUTOMATION, env_name: str | None = None) -> TestData:
        env = environment.load(root, env_name)
        logins = {**{f"{k} (.env)": v for k, v in read_env(root / ".env").items()}, **other_logins(root / ".env")}
        values, about, secret, only_for, others = {}, {}, set(), {}, {}
        for name, entry in json.loads((root / "data" / "test-data.json").read_text()).items():
            values[name] = env.values.get(entry["env"], "") if "env" in entry else entry["value"]
            about[name] = entry.get("about", "")
            if "only_for" in entry:
                only_for[name] = entry["only_for"]
            if "env" in entry:
                secret.add(name)
                others |= {k: v for k, v in logins.items() if k.split(" ")[0] == entry["env"] and v}
            if not values[name]:
                raise ValueError(f"Test data {name} is empty: set it in {env.source} (see .env.example)")
        used = {values[n] for n in secret}
        return cls(values, about, secret, only_for, {k: v for k, v in others.items() if v not in used})

    def fits(self, name: str, step: str) -> bool:
        """A deliberately wrong value is offered only to a step that asks for one (R-S18)."""
        return name not in self.only_for or bool(re.search(rf"\b({self.only_for[name]})\b", step, re.I))

    def prompt(self, step: str) -> str:
        return "\n".join(f"{{{{{n}}}}} = {self.about[n]}" for n in self.values if self.fits(n, step))

    def mask(self, text: str) -> str:
        """Hide the login details in page text before it goes to a model or a log (R-S04)."""
        return mask(text, {**{n: self.values[n] for n in self.secret}, **self.others})


@dataclass(frozen=True)
class Site:
    base_url: str
    conventions: dict
    env: str = ""  # dev, sit, uat; "" when no environment is named

    @classmethod
    def load(cls, root: Path = AUTOMATION) -> Site:
        env = environment.load(root)
        if not (url := env.values.get("BASE_URL", "").strip().rstrip("/")):
            raise ValueError(f"BASE_URL is empty: set it in {env.source}")
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc or "@" in parts.netloc or parts.path or parts.query:
            # the paths in conventions.json and in the scripts start at the root of the server
            raise ValueError(f"BASE_URL in {env.source} must be only the address of the server, such as https://uat.example.com")
        return cls(url, json.loads((root / "conventions.json").read_text()), env.name)

    @property
    def host(self) -> str:
        return urlsplit(self.base_url).netloc

    @property
    def label(self) -> str:
        """For a result: uat, or the server when the environment has no name."""
        return self.env or self.host

    @property
    def where(self) -> str:
        return f"{self.env} ({self.base_url})" if self.env else self.base_url
