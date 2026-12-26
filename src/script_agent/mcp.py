"""Talks to Playwright MCP, the program that drives the browser for the agent.

MCP is a simple protocol: we start the server as a child process and exchange one JSON message
per line over stdin/stdout. Only the few tools below are ever called; the model never calls a
tool itself (docs/scope_script_agent.md, S8).
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from rag_assistant.providers import without_keys

from script_agent.config import AUTOMATION, Site


DOWNLOADING = re.compile(r'^- Downloading file (.+) \.\.\.$', re.M)
DOWNLOADED = re.compile(r'^- Downloaded file (.+) to "([^"\n]+)"$', re.M)
STAY = Path(__file__).with_name("stay_on_site.cjs")  # blocks a move to another site before it happens (R-S38)


class BrowserError(Exception):
    """MCP or the page refused what was asked."""


@dataclass(frozen=True)
class Snapshot:
    """The page as text: one line per element, with a [ref=..] the tools accept."""

    url: str
    title: str
    lines: tuple[str, ...]

    @classmethod
    def parse(cls, text: str) -> Snapshot:
        url = re.search(r"^- Page URL: (.*)$", text, re.M)
        title = re.search(r"^- Page Title: (.*)$", text, re.M)
        body = text.split("```yaml", 1)[-1].split("\n```", 1)[0] if "```yaml" in text else ""
        return cls(url[1].strip() if url else "", title[1].strip() if title else "",
                   tuple(clean for line in body.splitlines() if (clean := tidy(line))))

    @property
    def path(self) -> str:
        u = urlsplit(self.url)
        return (u.path or "/") + (f"?{u.query}" if u.query else "")

    def line(self, ref: str) -> str:
        return next((ln for ln in self.lines if f"[ref={ref}]" in ln), "")

    def seen(self) -> set[str]:
        """The lines without refs, to compare two snapshots (refs change on a new page)."""
        return {bare(ln) for ln in self.lines}

    def frames(self) -> list[str]:
        """One ref from inside every frame on the page, frames within frames included. An empty frame has none."""
        inside, refs = [], []  # indents of the frames whose first element is still to come
        for ln in self.lines:
            indent, ref = len(ln) - len(ln.lstrip()), re.search(r"\[ref=(\w+)\]", ln)
            inside = [i for i in inside if indent > i]
            if not ref:
                continue
            if inside:
                refs.append(ref[1])
                inside.pop()
            if re.match(r"\s*- iframe\b", ln):
                inside.append(indent)
        return refs

    def new_lines(self, before: Snapshot | None) -> list[str]:
        old = before.seen() if before else set()
        return [ln.strip() for ln in self.lines if bare(ln) not in old]


def tidy(line: str) -> str:
    """Drop what the model does not need: icon glyphs, cursor marks, empty wrappers, link targets, pictures without a ref."""
    line = re.sub(r"[\ue000-\uf8ff]", "", line)
    line = re.sub(r" \[(cursor=pointer|active)\]", "", line).rstrip()
    if re.match(r"\s*- (/url:|img \"[^\"]*\"$)", line):
        return ""
    return "" if re.fullmatch(r"\s*- (generic|text|paragraph|img)?( \[ref=\w+\])?:?\s*", line) else line


def bare(line: str) -> str:
    return re.sub(r" \[ref=\w+\]", "", line).strip()


class Browser:
    def __init__(self, site: Site, root: Path = AUTOMATION, headed: bool = False, timeout: float = 60):
        self.site, self.timeout, self._id = site, timeout, 0
        self.root = root
        self._started, self._files = 0, []  # downloads that began; (name, file) of the finished ones not yet taken
        out = root / ".mcp"
        out.mkdir(exist_ok=True)
        cmd = ["node_modules/.bin/playwright-mcp", "--isolated", "--browser", "chromium", "--output-dir", ".mcp",
               "--init-page", str(STAY)]
        self._log = open(out / "server.log", "w")
        try:
            self._p = subprocess.Popen(cmd + ([] if headed else ["--headless"]), cwd=root, text=True,
                                       env={**without_keys(dict(os.environ)), "AGENT_SITE": site.base_url},
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._log)
        except FileNotFoundError as e:
            raise BrowserError(f"Playwright MCP is not installed: run  npm install  in {root}/") from e
        self._lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "script-agent", "version": "1"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def __enter__(self) -> Browser:
        return self

    def __exit__(self, *_) -> None:
        self._p.terminate()
        self._p.wait(timeout=10)
        self._log.close()

    def _read(self) -> None:
        for line in self._p.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def _send(self, message: dict) -> None:
        self._p.stdin.write(json.dumps(message) + "\n")
        self._p.stdin.flush()

    def _rpc(self, method: str, params: dict) -> dict:
        self._id += 1
        self._send({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params})
        while True:
            try:
                line = self._lines.get(timeout=self.timeout)
            except queue.Empty as e:
                raise BrowserError(f"Playwright MCP gave no answer in {self.timeout:.0f} s") from e
            if line is None:
                raise BrowserError("Playwright MCP stopped; see automation/.mcp/server.log")
            reply = json.loads(line)
            if reply.get("id") == self._id and "method" not in reply:
                if "error" in reply:
                    raise BrowserError(str(reply["error"].get("message")))
                return reply["result"]

    def _call(self, tool: str, **arguments) -> str:
        result = self._rpc("tools/call", {"name": tool, "arguments": arguments})
        text = "\n".join(c.get("text", "") for c in result.get("content", []))
        if result.get("isError") or text.startswith("### Error"):
            raise BrowserError(" ".join(text.replace("### Error", "").split())[:300])
        events = text.rpartition("\n### Events\n")[2] if "\n### Events\n" in text else ""
        self._started += len(DOWNLOADING.findall(events))
        for name, where in DOWNLOADED.findall(events):
            self._started -= 1
            # Only the name is used: the text comes from outside, and MCP saves in this one folder.
            self._files.append((name, self.root / ".mcp" / Path(where).name))
        return text

    def snapshot(self) -> Snapshot:
        """The page now. Waits out the site's own bot check; stops if we left the site (R-S03)."""
        for look in range(60):
            snap = Snapshot.parse(self._call("browser_snapshot"))
            if self.site.conventions["bot_check_title"] not in snap.title:
                host = urlsplit(snap.url).netloc
                if host and host != self.site.host:
                    raise BrowserError(f"The step left the application: {host}")
                if look:  # the shop itself starts to load only now
                    self.loaded()
                    snap = Snapshot.parse(self._call("browser_snapshot"))
                return snap
            self.wait(0.5)
        raise BrowserError("The site's browser check did not finish in 30 s")

    def wait(self, seconds: float) -> None:
        time.sleep(seconds)  # the page goes on by itself; a snapshot costs about 10 ms

    def open(self, path: str) -> None:
        self._call("browser_navigate", url=self.site.base_url + path)

    def loaded(self) -> None:
        """Wait for the page's own load event, 10 s at most: half a page once sent the model to the wrong field."""
        try:
            self._call("browser_evaluate", function=(
                "() => document.readyState === 'complete' || new Promise(done => { addEventListener('load', () => done(true)); "
                "setTimeout(() => done(false), 10000); })"))
        except BrowserError:
            pass  # the page went on to another address meanwhile; the snapshot shows which

    # Each action returns the locator Playwright itself chose for the element (R-S09).
    def fill(self, target: str, text: str) -> str:
        return locator_in(self._call("browser_type", target=target, text=text), "fill")

    def click(self, target: str) -> str:
        return locator_in(self._call("browser_click", target=target), "click")

    def label_of(self, ref: str, snap: Snapshot) -> str:
        """A styled checkbox lies under its label, so a person clicks the label. Its ref, or '' for anything
        else. Playwright waits 5 s and gives up on the box itself (R-S33)."""
        if not re.search(r"^\s*- (checkbox|radio)\b", snap.line(ref)):
            return ""
        box = self._string(ref, COVERED)
        if not box:
            return ""
        at = snap.lines.index(snap.line(ref))
        for line in snap.lines[at + 1:at + 4]:
            near = re.search(r"\[ref=(\w+)\]", line)
            if near and self._string(near[1], "e => e.closest('label')?.control?.id ?? ''") == box:
                return near[1]
        return f"label[for={json.dumps(box)}]"

    def _string(self, target: str, function: str) -> str:
        found = re.search(r"### Result\n(\".*?\")\n", self._call("browser_evaluate", target=target, function=function) + "\n")
        return json.loads(found[1]) if found else ""

    def select(self, target: str, option: str) -> str:
        return locator_in(self._call("browser_select_option", target=target, values=[option]), "selectOption")

    def press(self, key: str) -> None:
        self._call("browser_press_key", key=key)

    def screenshot(self, to: Path) -> None:
        """The whole page as a picture. MCP writes inside its own folder only, so the file is moved from there."""
        shot = self.root / ".mcp" / "shot.png"
        shot.unlink(missing_ok=True)
        self._call("browser_take_screenshot", filename=".mcp/shot.png", fullPage=True)
        if not shot.exists():
            raise BrowserError("Playwright MCP saved no screenshot")
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(shot, to)

    def downloads(self, wait: float = 30, begin: float = 3) -> list[tuple[str, Path]]:
        """The finished downloads since the last call, as (name the site gave, file). Waits `begin` seconds for
        one to start and `wait` seconds for it to finish."""
        until, start = time.monotonic() + wait, time.monotonic() + begin
        while time.monotonic() < until and (self._started > 0 or not self._files and time.monotonic() < start):
            self.wait(0.25)
            self._call("browser_snapshot")  # MCP reports a finished download with its next answer
        if self._started > 0:
            raise BrowserError(f"the download did not finish in {wait:.0f} s")
        done, self._files = [(n, f) for n, f in self._files if f.is_file() and not f.is_symlink()], []
        return done

    def read(self, function: str, ref: str = "") -> dict:
        """What a function of ours reads from the page. With a ref, the function gets that element: this is how
        it runs inside a frame."""
        found = re.search(r"### Result\n(.*?)(?:\n### |\Z)", self._call("browser_evaluate", function=function, **({"target": ref} if ref else {})), re.S)
        if not found:
            raise BrowserError("could not read the page")
        return json.loads(found[1])

    def inspect(self, target: str) -> tuple[str, dict]:
        """An element's locator and what it shows now: {"text", "value", "visible"}."""
        text = self._call("browser_evaluate", target=target, function=(
            "e => ({text: (e.innerText ?? e.textContent ?? '').trim(), value: e.value ?? '', "
            "visible: e.checkVisibility()})"))
        found = re.search(r"### Result\n(.*?)\n### ", text, re.S)
        if not found:
            raise BrowserError("could not read the element")
        return locator_in(text, "evaluate"), json.loads(found[1])


# The id of a box whose own label is what a click at its middle would hit.
COVERED = """e => { if (!e.id || !e.labels?.length) return ''; e.scrollIntoView({block: 'center'});
const r = e.getBoundingClientRect(), hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
return hit !== e && [...e.labels].some(l => l.contains(hit)) ? e.id : ''; }"""
STRINGS = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"")


def locator_in(reply: str, method: str) -> str:
    """'await page.getByTestId('x').fill('y');' -> 'getByTestId('x')'."""
    m = re.search(rf"await page\.(.+?)\.{method}\(", reply)
    if not m:
        raise BrowserError(f"Playwright MCP gave no locator for {method}")
    # The page chose the words inside a locator, so make sure they stay words, not code.
    if re.search(r"[;`\n]|=>", STRINGS.sub("''", m[1])) or not re.match(r"(getBy\w+|locator)\(", m[1]):
        raise BrowserError(f"unexpected locator: {m[1][:80]}")
    return m[1]
