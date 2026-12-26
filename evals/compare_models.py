"""The same evals on several models: quality, cost and time side by side.

  uv run python evals/compare_models.py                                     # local gemma only, free
  uv run --env-file .env python evals/compare_models.py --models ollama anthropic openai:gpt-6.2-sol
  ... --evals verifier analysis oq_link answer script

A model is <provider> or <provider>:<model>. Cloud models need LLM_ALLOW_CLOUD=yes and a key, and COST MONEY:
each eval stops at LLM_MAX_USD, and the most a comparison can cost is printed first.
Result: evals/results/model_comparison_<date>.md. The eval baselines of the eval advisor are not touched.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from rag_assistant.providers import CLOUD, MAX_USD

HERE = Path(__file__).parent
EVALS = {"verifier": "Agent 2: checks test steps", "analysis": "Agent 1: lists test conditions",
         "oq_link": "Agent 1: links open questions", "answer": "Question answering",
         "execution": "Executes test cases (live shop, about 15 minutes)",
         "script": "Agent 4: writes test scripts (live shop, several minutes)"}
DEFAULT = ["verifier", "analysis", "oq_link"]


def environment(model: str, out: Path) -> dict[str, str]:
    provider, _, name = model.partition(":")
    env = {k: v for k, v in os.environ.items() if k.removeprefix("SCRIPT_") not in ("LLM_PROVIDER", "LLM_MODEL")}
    env |= {"LLM_PROVIDER": provider, "EVAL_OUT": str(out)}
    return env | ({"LLM_MODEL": name} if name else {})


def run(model: str, name: str) -> dict:
    """One eval in its own process, so it has its own budget. An eval that fails is a row that says so."""
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "scores.json"
        p = subprocess.run([sys.executable, "-W", "ignore", str(HERE / f"{name}_eval.py")], env=environment(model, out),
                           capture_output=True, text=True)
        if out.exists():
            return json.loads(out.read_text())
        return {"error": ((p.stderr or p.stdout).strip().splitlines() or ["no output"])[-1][:200]}


def table(results: dict[tuple[str, str], dict], models: list[str], evals: list[str]) -> str:
    head = f"| Measure | {' | '.join(models)} |\n|---|{'---|' * len(models)}"
    out = []
    for name in evals:
        rows = {m: results[m, name] for m in models}
        out += [f"## {EVALS[name]} (`{name}_eval.py`)", "", head]
        for score in dict.fromkeys(s for r in rows.values() for s in r.get("scores", {})):
            out.append(f"| {score} | {' | '.join(str(r.get('scores', {}).get(score, '-')) for r in rows.values())} |")
        for label, show in (("Model calls", lambda r: str(r["calls"])), ("Cost (USD, estimate)", lambda r: f"{r['usd']:.4f}"),
                            ("Model time (s)", lambda r: f"{r['seconds']:.0f}")):
            out.append(f"| {label} | {' | '.join('-' if 'error' in r else show(r) for r in rows.values())} |")
        out += ["", *(f"**{m} did not finish:** {r['error']}\n" for m, r in rows.items() if "error" in r)]
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="The same evals on several models.")
    parser.add_argument("--models", nargs="+", default=["ollama"])
    parser.add_argument("--evals", nargs="+", default=DEFAULT, choices=list(EVALS))
    args = parser.parse_args()
    paid = [m for m in args.models if m.partition(":")[0] in CLOUD]
    if paid:
        limit = float(os.environ.get("LLM_MAX_USD") or MAX_USD)
        print(f"Paid models: {', '.join(paid)}. At most about ${limit * len(paid) * len(args.evals):.2f} "
              f"({len(args.evals)} evals, ${limit:.2f} each per model).", flush=True)
    results = {}
    for m in args.models:
        for name in args.evals:
            print(f"{m}: {name} ...", flush=True)
            results[m, name] = run(m, name)
    text = (f"# Model comparison {date.today()}\n\nSame questions, same rules and same checks for every model. "
            "The answer keys are small, so a difference of a few points means little.\n"
            "Read `uv run python -W ignore -m rag_assistant.eval_advisor` first: an out-of-date answer key marks right answers wrong.\n\n" + table(results, args.models, args.evals))
    out = HERE / "results" / f"model_comparison_{date.today()}.md"
    out.write_text(text + "\n")
    print(f"\n{text}\nSaved {out}")
    return int(any("error" in r for r in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
