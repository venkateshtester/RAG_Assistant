"""Open a draft pull request with the scripts that pass (PyGithub).

Everything goes through the GitHub API: a new branch from the default branch, one commit for the shared
files, one commit per script, then the PR. Your local branch and uncommitted work are not touched.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from github import Auth, Github, InputGitTreeElement

from script_agent.cases import AutoCase, read_cases
from script_agent.config import AUTOMATION, HASH, TestData, digest
from script_agent.learn import RUNS, leaks, read_lines
from script_agent.write import spec_path

BRANCH = "agent3/scripts-"
SHARED = ("pages/*.ts", "fixtures/test.ts", "data/test-data.json")  # what a script needs besides itself


@dataclass
class Plan:
    title: str
    body: str
    commits: list[tuple[str, dict[str, str]]] = field(default_factory=list)  # (message, {repo path: content})


def repo_name() -> str:
    url = subprocess.run(["git", "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    if not m:
        raise ValueError("the git remote 'origin' is not a GitHub repository")
    return m[1]


def connect(write: bool):
    """The repository. A preview only reads, so on a public repository it works without a token."""
    token = os.environ.get("GITHUB_TOKEN", "")
    if write and not token:
        raise ValueError("GITHUB_TOKEN is not set. Create a fine-grained token for this repository only, with "
                         "Contents and Pull requests set to read and write (see docs/agent_flows.md)")
    return (Github(auth=Auth.Token(token)) if token else Github()).get_repo(repo_name())


def blob_sha(content: str) -> str:
    """The ID git gives a file with this content."""
    raw = content.encode()
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()


def ready(record: dict, root: Path) -> str:
    """Why this script may not go into a PR, or '' when it may (R-S23)."""
    path = root / record["script"] if record["script"] else None
    if record["status"] != "Passing":
        return record["status"]
    if not path.exists():
        return "The script file is gone"
    first, _, rest = path.read_text().partition("\n")
    if first != HASH + record["script_hash"] or digest(rest) != record["script_hash"]:
        return "Changed since the agent tested it"
    return ""


def make_plan(xlsx: Path, on_github: dict[str, str], data: TestData, root: Path = AUTOMATION, runs: Path = RUNS) -> Plan:
    """What the PR would hold. `on_github` is {path: blob sha} of the default branch."""
    cases = {c.id: c for c in read_cases(xlsx, marked_only=False)[0]}
    marked = {c.id for c in read_cases(xlsx)[0]}
    latest = {r["case"]: r for r in read_lines(runs) if r["case"] in cases}
    problems = {i: ready(r, root) for i, r in latest.items()}
    repo_path = lambda p: f"{AUTOMATION.name}/{p.relative_to(root).as_posix()}"  # noqa: E731

    def changed(paths: list[Path]) -> dict[str, str]:
        files = {repo_path(p): p.read_text() for p in paths}
        return {p: t for p, t in files.items() if on_github.get(p) != blob_sha(t)}

    scripts = {i: f for i, why in problems.items() if not why and (f := changed([root / latest[i]["script"]]))}
    if not scripts:
        waiting = "; ".join(f"{i}: {why}" for i, why in problems.items() if why)
        raise ValueError("nothing to open: no passing script is new or different from GitHub" + (f" ({waiting})" if waiting else ""))
    commits = []
    if shared := changed([p for pattern in SHARED for p in sorted(root.glob(pattern))]):
        commits.append(("Update page objects and fixtures for new scripts", shared))
    commits += [(f"Add script {i}: {cases[i].title}", f) for i, f in sorted(scripts.items())]
    done = {i for i, c in cases.items() if repo_path(spec_path(root, c)) in on_github} - set(scripts)
    title = f"Agent 3: {len(scripts)} Playwright script(s) for {', '.join(sorted({cases[i].requirement_id for i in scripts}))}"
    body = describe(cases, marked, latest, problems, sorted(scripts), done, xlsx.name)
    for text in [title, body, *(m for m, _ in commits), *(t for _, f in commits for t in f.values())]:
        if leaks(text, data):
            raise ValueError("a login detail is in the files or the PR text; nothing was sent (R-S25)")
    return Plan(title, body, commits)


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def describe(cases: dict[str, AutoCase], marked: set[str], latest: dict[str, dict], problems: dict[str, str],
             covered: list[str], done: set[str], source: str) -> str:
    """The PR text. Playwright's error text stays in the local report: it can hold page content."""
    out = [f"Scripts written by Agent 3 from `{source}`. Each one passed twice. Nothing here is reviewed yet.", "",
           "## Covered test cases", "", "| Test case | Requirement | Type | Confidence | Look at |", "|---|---|---|---|---|"]
    out += [f"| {i} {cell(cases[i].title)} | {cases[i].requirement_id} | {cases[i].type} | {latest[i]['confidence']} | "
            f"{cell('; '.join(latest[i]['reasons'])) or '-'} |" for i in covered]
    out += ["", "Confidence is 100 minus a fixed amount per known weakness. It guides the review; it is not a probability.",
            "", "## Test cases that need clarification", ""]
    asked = {i: r for i, r in latest.items() if r["doubts"] or r["status"] == "Clarification"}
    out += [f"- **{i}**: {cell(d)}" for i, r in sorted(asked.items()) for d in r["doubts"] or ["see Open items"]]
    noted = [i for i in covered if cases[i].status not in ("", "Draft")]
    out += [f"- **{i}**: has a script, but the test case itself is marked {cases[i].status}" for i in noted]
    out += [] if asked or noted else ["None."]
    if other := {i: why for i, why in problems.items() if why and i not in asked}:
        out += ["", "## Tried, not included", ""] + [f"- **{i}**: {why}" for i, why in sorted(other.items())]
    left = [c for i, c in cases.items() if i not in done and i not in covered]
    why = {c.id: "tried, see above" if c.id in latest else "marked, not run yet" if c.id in marked else
           "no steps yet" if not c.steps else "not marked for automation" for c in left}
    out += ["", "## Test cases without a script", "",
            f"{len(left)} of {len(cases)} test cases have no script: "
            + (", ".join(f"{n} {w}" for w, n in Counter(why.values()).items()) or "none") + ".", "",
            "<details><summary>List</summary>", ""]
    out += [f"- {c.id} {cell(c.title)} ({why[c.id]})" for c in left] + ["", "</details>", "",
            "## After the review", "", "Tag each script so the agent can learn from it: "
            "`uv run python -m script_agent review <test case> accepted|minor-edit|rewrite --reason \"...\"`"]
    return "\n".join(out) + "\n"


def github_files(repo) -> dict[str, str]:
    tree = repo.get_git_tree(repo.get_branch(repo.default_branch).commit.sha, recursive=True)
    return {t.path: t.sha for t in tree.tree if t.type == "blob"}


def open_pr(repo, plan: Plan) -> tuple[str, str]:
    """Commits first, the branch name after them, so a failure half way leaves no branch behind."""
    for pr in repo.get_pulls(state="open"):
        if pr.head.ref.startswith(BRANCH):
            raise ValueError(f"an Agent 3 pull request is still open: {pr.html_url}. Merge or close it first (R-S24)")
    parent = repo.get_git_commit(repo.get_branch(repo.default_branch).commit.sha)
    for message, files in plan.commits:
        tree = repo.create_git_tree([InputGitTreeElement(p, "100644", "blob", content=t) for p, t in files.items()], parent.tree)
        parent = repo.create_git_commit(message, tree, [parent])
    branch = f"{BRANCH}{datetime.now():%Y-%m-%d-%H%M%S}"
    repo.create_git_ref(f"refs/heads/{branch}", parent.sha)
    pr = repo.create_pull(repo.default_branch, branch, title=plan.title, body=plan.body, draft=True)
    return pr.html_url, branch
