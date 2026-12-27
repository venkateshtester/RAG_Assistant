"""How well are screenshots read? The pictures are drawn from HTML (evals/screenshots/make.cjs), so their text is known.

  found      texts of the picture that the agent has, word for word
  invented   lines with a word that does not stand in the picture: must be 0, a tester would believe them
  labels     found texts with the right label
  leaked     sample values not labelled EXAMPLE: these could become an expected result

    uv run python -W ignore evals/screenshot_eval.py            # about 12 s per picture with gemma
    uv run python -W ignore evals/screenshot_eval.py dialog     # one picture, nothing is recorded
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from rag_assistant.eval_advisor import record_run, result_name
from rag_assistant.providers import make_client, spent
from rag_assistant.screenshots import KINDS, norm, read_picture

HERE = Path(__file__).parent / "screenshots"


def judge(want: dict, lines: list[tuple[str, str]]) -> dict:
    pairs = [(kind, text) for kind in (*KINDS, "ANY") for text in want.get(kind, [])]
    known = set(norm(" ".join(t for _, t in pairs)).split())
    kinds: dict[str, list[str]] = {}
    for kind, text in lines:
        kinds.setdefault(norm(text), []).append(kind)
    everything = f" {' '.join(norm(t) for _, t in lines)} "
    missing = [t for _, t in pairs if f" {norm(t)} " not in everything]
    labelled = [(k, t, kinds[norm(t)]) for k, t in pairs if k != "ANY" and norm(t) in kinds]
    return {"texts": len(pairs), "missing": missing,
            "invented": [t for _, t in lines if set(norm(t).split()) - known],
            "labelled": len(labelled), "wrong_label": [f"{t}: {'/'.join(got)}, not {k}" for k, t, got in labelled if k not in got],
            "leaked": [t for k, t, got in labelled if k == "EXAMPLE" and "EXAMPLE" not in got]}


def main() -> None:
    golden = json.loads((HERE / "golden.json").read_text())["pictures"]
    only = sys.argv[1:]
    llm, rows = make_client(min_predict=3000), {}
    for name, want in golden.items():
        if only and name not in only:
            continue
        lines, other = read_picture((HERE / f"{name}.png").read_bytes(), llm)
        if want.get("not_a_screen"):
            rows[name] = {"new": want["new"], "right": not lines}
            print(f"{name:10} {'right: not used' if not lines else 'WRONG: used as a screen'} ({other})")
            continue
        r = rows[name] = {"new": want["new"], **judge(want, lines), "lines": lines}
        print(f"{name:10} {'new ' if want['new'] else ''}found {r['texts'] - len(r['missing'])}/{r['texts']}, invented {len(r['invented'])}, "
              f"labels {r['labelled'] - len(r['wrong_label'])}/{r['labelled']}, leaked {len(r['leaked'])}")
        for k in ("missing", "invented", "wrong_label"):
            if r[k]:
                print(f"           {k}: {r[k]}")
    scores = {}
    for label, group in (("all", rows.values()), ("new", [r for r in rows.values() if r["new"]])):
        group = [r for r in group if "texts" in r]
        texts, labelled = sum(r["texts"] for r in group), sum(r["labelled"] for r in group)
        if texts:
            scores |= {f"{label}_found": round(1 - sum(len(r["missing"]) for r in group) / texts, 3),
                       f"{label}_invented": sum(len(r["invented"]) for r in group),
                       f"{label}_labels": round(1 - sum(len(r["wrong_label"]) for r in group) / labelled, 3),
                       f"{label}_leaked": sum(len(r["leaked"]) for r in group)}
    print(f"\n{scores}\n{spent()}")
    if not only:
        (Path(__file__).parent / "results" / f"{result_name('screenshots')}.json").write_text(
            json.dumps({"scores": scores, "pictures": rows}, indent=1, ensure_ascii=False))
        record_run("screenshot_eval", scores)


if __name__ == "__main__":
    main()
