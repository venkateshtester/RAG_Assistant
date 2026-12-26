"""The table on the page, as a person sees it (R-F16)."""

from __future__ import annotations

import re

from file_check.compare import PageTable, places

# Runs in the browser. Only what is visible counts. Text that CSS shows in capitals is read as it is stored.
# Given an element, it reads the frame that holds the element.
READ_TABLES = """(inside) => {
  const doc = inside?.ownerDocument ?? document;
  const seen = e => e.checkVisibility();
  const plain = s => (s || '').replace(/\\s+/g, ' ').trim();
  const text = e => {
    const capitals = [e, ...e.querySelectorAll('*')].some(x => getComputedStyle(x).textTransform !== 'none');
    const field = e.querySelector('input:not([type=hidden]):not([type=checkbox]):not([type=radio]), select, textarea');
    return plain(capitals ? e.textContent : e.innerText) || (field ? plain(field.selectedOptions?.[0]?.text ?? field.value) : '');
  };
  const cells = r => [...(r.cells ?? r.querySelectorAll('[role=cell],[role=gridcell],[role=columnheader],[role=rowheader]'))]
    .filter(seen).flatMap(c => [c, ...Array(Math.max(0, (c.colSpan || 1) - 1)).fill(null)]);
  const heads = r => cells(r).every(c => !c || c.tagName === 'TH' || c.getAttribute('role') === 'columnheader');
  const tables = [...doc.querySelectorAll('table, [role=table], [role=grid]')].filter(seen).map(t => {
    const rows = [...(t.rows ?? t.querySelectorAll('[role=row]'))].filter(r => seen(r) && cells(r).length && !r.closest('tfoot'));
    const at = Math.max(0, rows.findIndex(heads));
    const words = r => cells(r).map(c => c ? text(c) : '');
    return {columns: rows.length ? words(rows[at]) : [], rows: rows.slice(at + 1, at + 5001).map(words),
            more: rows.length > at + 5001 || Number(t.getAttribute('aria-rowcount') || 0) > rows.length};
  });
  const next = /^(next|previous|prev|load more|show more|›|»|>)( page)?$/i;
  const pager = [...doc.querySelectorAll('a, button, [role=button]')].some(e => seen(e) && !e.disabled
    && e.getAttribute('aria-disabled') !== 'true' && !e.closest('.disabled') && next.test(plain(e.getAttribute('aria-label') || e.innerText)));
  return {tables, pager, title: doc.title, lines: doc.body.innerText.split('\\n').map(plain).filter(l => l && l.length < 80 && /\\d/.test(l)),
          headings: [...doc.querySelectorAll('h1, h2, h3, caption')].filter(seen).map(text)};
}"""

RANGE = re.compile(r"\b\d[\d,]*\s*(?:-|–|—|to)\s*\d[\d,]*\s+of\s+(\d[\d,]*)\b|\bshowing\s+\d[\d,]*\s+of\s+(\d[\d,]*)\b", re.I)
COUNTED = re.compile(r"(?:total:?\s+)?(\d[\d,]*)\s+([a-z]+)(?:\s+(?:found|in total|total))?|total\s+([a-z]+):?\s+(\d[\d,]*)", re.I)
ROW_WORDS = {"records", "results", "entries", "rows"}


def together(parts: list[dict]) -> dict:
    """The page and its frames as one: a person sees them on one screen."""
    return {"title": parts[0]["title"], "pager": any(p["pager"] for p in parts),
            **{k: [x for p in parts for x in p[k]] for k in ("tables", "lines", "headings")}}


def heading_words(found: dict) -> set[str]:
    return {w for t in [found["title"], *found["headings"]] for w in re.findall(r"[a-z-]+", t.lower())} | ROW_WORDS


def total_of(found: dict) -> int | None:
    """"1-10 of 125", or a line that says only "125 orders" under the heading Orders. Two different totals: none."""
    about, totals = heading_words(found), set()
    for line in found["lines"]:
        if m := RANGE.search(line):
            totals.add(int((m[1] or m[2]).replace(",", "")))
        elif (m := COUNTED.fullmatch(line)) and (m[2] or m[3]).lower() in about:
            totals.add(int((m[1] or m[4]).replace(",", "")))
    return totals.pop() if len(totals) == 1 else None


def page_table(found: dict, text: str) -> tuple[PageTable | None, str]:
    """The table the step means, or None and why. With several, the one whose headings the step names most often."""
    tables = [t for t in found["tables"] if t["rows"] and any(t["columns"])]
    for t in tables:
        t["columns"] = [re.sub(r"\s*[▲▼△▽↑↓↕⇅]+$", "", c).strip() for c in t["columns"]]
    if not tables:
        return None, "the page shows no table with rows"
    score = [sum(bool(c) and c.casefold() in text.casefold() for c in t["columns"]) for t in tables]
    if score.count(max(score)) > 1:
        return None, f"the page shows {len(tables)} tables and the step does not say which one, by its column names"
    best = tables[score.index(max(score))]
    total = total_of(found) if len(tables) == 1 else None  # with two tables, nobody knows whose total it is
    if total is not None and total < len(best["rows"]):
        total = None
    return PageTable(best["columns"], best["rows"], total, bool(best["more"] or found["pager"])), ""


def spare(headings: list[str], page: PageTable) -> list[str]:
    """File headings the page does not have: one of them may be a missing column under another name."""
    return [h for h in headings if h and not places(page.columns, h)]
