"""Which environment of the application the agents work in: dev, sit, uat, or whatever the client calls it.

  automation/.env          the usual one: BASE_URL and the login details
  automation/.env.uat      the same names with the values of uat (one file per environment, never committed)

TEST_ENV chooses: --env uat on a command, TEST_ENV=uat in front of it, or a line TEST_ENV=uat in automation/.env.
A named environment uses its own values only (R-E17). Nothing is filled in from another one, so a missing login can never
send the login of sit to uat. automation/environment.js holds the same rules for the scripts.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from rag_assistant.providers import read_env

NAME = "TEST_ENV"
AUTOMATION = Path("automation")


@dataclass(frozen=True)
class Environment:
    name: str  # "" when none is named
    source: str  # where a missing value has to be added
    values: dict[str, str]


def files(root: Path = AUTOMATION) -> dict[str, Path]:
    """Environment name -> its own file."""
    return {f.name.removeprefix(".env."): f for f in sorted(root.glob(".env.*")) if f.name != ".env.example"}


def available(root: Path = AUTOMATION) -> tuple[str, dict[str, str]]:
    """The environment used when nobody chooses one, and name -> address of all of them (for the web page)."""
    usual, out = read_env(root / ".env"), {n: read_env(f).get("BASE_URL", "") for n, f in files(root).items()}
    now = (os.environ.get(NAME) or usual.get(NAME, "")).strip().lower()
    return now, {now: os.environ.get("BASE_URL") or usual.get("BASE_URL", ""), **out}


def load(root: Path = AUTOMATION, choose: str | None = None) -> Environment:
    """`choose`: another one than TEST_ENV says."""
    usual = read_env(root / ".env")
    name = (choose or os.environ.get(NAME) or usual.get(NAME, "")).strip().lower()
    if not name:
        return Environment("", str(root / ".env"), {**usual, **os.environ})
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name) or name == "example":
        raise ValueError(f"{NAME} is {name!r}: use a short name such as dev, sit or uat")
    own = root / f".env.{name}"
    if own.exists():
        values = read_env(own)
    elif usual.get(NAME, "").strip().lower() == name:  # one file for everything, with its name in it
        own, values = root / ".env", usual
    elif os.environ.get("BASE_URL"):  # a build server gives all values as variables
        return Environment(name, "the environment variables", dict(os.environ))
    else:
        raise ValueError(f"There are no settings for the environment {name!r}: copy {root / '.env.example'} to {own} and fill it in "
                         f"(found: {', '.join(files(root)) or 'none'})")
    for key, value in values.items():
        # A value of .env itself is fine: `uv run --env-file automation/.env` puts them all there.
        if key != NAME and os.environ.get(key, value) not in (value, usual.get(key)):  # which one is meant?
            raise ValueError(f"{key} in {own} differs from the variable {key} of this terminal. Remove the variable (unset {key}, "
                             "or leave out uv's --env-file) or correct the file")
    return Environment(name, str(own), {**os.environ, **values})


def use(name: str | None, root: Path = AUTOMATION) -> Environment:
    """For --env: from here on this program, and the browser and scripts it starts, work in that environment."""
    if name:
        os.environ[NAME] = name.strip().lower()
    return load(root)


def add_option(parser) -> None:
    parser.add_argument("--env", metavar="NAME", help="the environment to work in, for example uat: uses automation/.env.uat")
