"""Feedback and unanswered-question report: plain code over the logs, no LLM.

  uv run python -m rag_assistant.report            # last 30 days
  uv run python -m rag_assistant.report --days 7

Reads data/traces/*.jsonl (real use only; eval runs go to data/eval_traces) and
data/feedback.jsonl, and writes data/reports/report_<date>.md:
- totals: asked, answered, undecided, refused, ratings, unverified answers
- unanswered questions, grouped, with the closest chunks search found. If the right
  chunk was close, it is likely a retrieval miss; if nothing was close, a missing document.
- thumbs-down answers with the user's comment
- answers the verifier could not confirm
The Step 5 AI layer (an LLM summary of what documents are missing) will build on this.
"""

from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from rag_assistant.answer import TRACE_DIR
from rag_assistant.feedback import FEEDBACK_FILE, read_jsonl

REPORT_DIR = Path("data/reports")


def normalize(question: str) -> str:
    """Group near-identical questions: lower case, no punctuation, single spaces."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", "", question.lower())).strip()


def within(records: list[dict], days: int, today: date) -> list[dict]:
    start = today - timedelta(days=days - 1)
    return [r for r in records if start <= datetime.fromisoformat(r["time"]).date() <= today]


def build_report(traces: list[dict], feedback: list[dict], days: int, today: date) -> str:
    traces, feedback = within(traces, days, today), within(feedback, days, today)
    status = Counter(t["status"] for t in traces)
    ratings = Counter(f["rating"] for f in feedback)
    unverified = [t for t in traces if t.get("verified") is False]

    lines = [
        f"# Feedback and unanswered questions, {today - timedelta(days=days - 1)} to {today}",
        "",
        f"- Questions asked: {len(traces)}",
        f"- Answered: {status['answered']}, undecided (open questions): {status['undecided']}, "
        f"refused: {status['out_of_scope']}",
        f"- Ratings: {ratings['up']} up, {ratings['down']} down "
        f"({len(feedback)} of {len(traces)} answers rated)",
        f"- Answers the verifier could not confirm: {len(unverified)}",
        "",
        "## Unanswered questions",
        "",
    ]
    refused: dict[str, list[dict]] = defaultdict(list)
    for t in traces:
        if t["status"] == "out_of_scope":
            refused[normalize(t["question"])].append(t)
    if not refused:
        lines.append("None.")
    else:
        lines += ["Most asked first. *Closest chunks* are what search found: if one of them",
                  "should have answered, it is a retrieval or answer problem; if none is",
                  "related, the knowledge base is missing a document.", "",
                  "| Asked | Question | Last asked | Closest chunks |", "|---|---|---|---|"]
        for group in sorted(refused.values(), key=lambda g: (-len(g), g[-1]["time"])):
            last = group[-1]
            closest = ", ".join(r["id"] for r in last.get("retrieved", [])[:3])
            lines.append(f"| {len(group)} | {last['question']} | {last['time'][:10]} | {closest} |")

    lines += ["", "## Thumbs down", ""]
    downs = [f for f in feedback if f["rating"] == "down"]
    if not downs:
        lines.append("None.")
    for f in downs:
        lines.append(f"- **{f['question']}** ({f['status']}, cited {', '.join(f['cited_ids']) or 'nothing'}, "
                     f"request {f['request_id']}): {f['comment'] or '_no comment_'}")

    lines += ["", "## Answers the verifier could not confirm", ""]
    if not unverified:
        lines.append("None.")
    for t in unverified:
        bad = [w.removeprefix("unsupported claim: ") for w in t.get("warnings", [])
               if w.startswith("unsupported claim")]
        lines.append(f"- **{t['question']}** (request {t.get('request_id', '?')}): {'; '.join(bad)[:300]}")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> None:
    days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 30
    today = date.today()
    text = build_report(read_jsonl(TRACE_DIR), read_jsonl(FEEDBACK_FILE), days, today)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = REPORT_DIR / f"report_{today.isoformat()}.md"
    out.write_text(text)
    print(text)
    print(f"Saved {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
