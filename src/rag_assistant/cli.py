"""Ask the assistant from the terminal, and rate each answer.

  uv run python -W ignore -m rag_assistant.cli                  # chat loop
  uv run python -W ignore -m rag_assistant.cli "your question"  # one question
  add --json to print the full contract (what Flagship #2 and #4 read)
  add --no-feedback to skip the rating prompt
"""

from __future__ import annotations

import sys

from rag_assistant.answer import AnswerResult, format_answer, load_assistant
from rag_assistant.feedback import record_feedback


def ask_for_feedback(result: AnswerResult, read=input) -> dict | None:
    """Prompt for a rating. Enter skips; 'n' also asks what was wrong."""
    choice = read("Helpful? [y]es / [n]o / Enter to skip: ").strip().lower()
    if choice in ("y", "yes"):
        return record_feedback(result, "up")
    if choice in ("n", "no"):
        comment = read("What was wrong or missing? (optional): ")
        return record_feedback(result, "down", comment)
    return None


def main(argv: list[str]) -> None:
    flags = {a for a in argv if a.startswith("--")}
    question = " ".join(a for a in argv if not a.startswith("--"))
    assistant = load_assistant()

    def handle(q: str) -> None:
        result = assistant.ask(q)
        print(result.model_dump_json(indent=2) if "--json" in flags else format_answer(result))
        if "--no-feedback" not in flags:
            if ask_for_feedback(result):
                print("Thanks, saved.")

    if question:
        handle(question)
        return
    print("Ask about the requirements. Press Enter on an empty line to quit.")
    while True:
        try:
            q = input("\nQuestion: ").strip()
        except EOFError:
            break
        if not q:
            break
        handle(q)


if __name__ == "__main__":
    main(sys.argv[1:])
