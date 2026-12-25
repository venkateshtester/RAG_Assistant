"""The review file a person reads: conditions, then gaps and questions each with an answer line.
The agent's bookkeeping sits in analysis_review.meta.json. Fake collection, no model."""

from rag_assistant.notes import load_notes
from rag_assistant.review import ReviewFile, import_review_answers, parse, run_analysis
from test_analysis import GOOD
from test_review import analyzer, env  # noqa: F401  (pytest fixture)


def analysed(env):  # noqa: F811
    lookup, review, notes, tmp_path = env
    run_analysis(analyzer(lookup, ["\n".join(GOOD)]), "FR-24", review)
    return lookup, review, notes


def test_file_is_short_and_bookkeeping_is_in_the_meta_file(env):  # noqa: F811
    _, review, _ = analysed(env)
    text = review.path.read_text()
    section = text.split("## FR-24", 1)[1]
    for hidden in ("fingerprint:", "rules:", "criterion:", "open questions:", "Proposed: not yet in the app"):
        assert hidden not in section
    assert "## FR-24 (v1)\nreviewed: no\n" in text
    assert "\nC1 | " in section and "QUESTION: What is the maximum quantity per item?\nanswer:" in section
    meta = ReviewFile(review.path).sections["FR-24"]
    assert meta.fingerprint and meta.criteria and meta.questions == {"What is the maximum quantity per item?"}
    assert review.meta_path.exists()


def test_reading_back_gives_the_same_lines_with_their_why(env):  # noqa: F811
    _, review, _ = analysed(env)
    before = review.sections["FR-24"].lines
    assert ReviewFile(review.path).sections["FR-24"].lines == before


def test_answers_under_items_become_comments_and_stay_under_their_item(env):  # noqa: F811
    _, review, _ = analysed(env)
    text = review.path.read_text()
    gap = next(line for line in text.splitlines() if line.startswith("GAP: "))
    text = text.replace(gap + "\nanswer:", gap + "\nanswer: use the cart page message", 1)
    text = text.replace("QUESTION: What is the maximum quantity per item?\nanswer:",
                        "QUESTION: What is the maximum quantity per item?\nanswer: 10", 1)
    review.path.write_text(text)
    s = ReviewFile(review.path).sections["FR-24"]
    assert f'GAP "{gap[5:]}": use the cart page message' in s.comments  # Agent 2 sees it
    assert s.question_answers == {"What is the maximum quantity per item?": "10"}
    rf = ReviewFile(review.path)
    rf.convert()
    rf.save()
    again = review.path.read_text()
    assert gap + "\nanswer: use the cart page message" in again  # shown under its item, not as a comment line
    assert "comment: GAP" not in again


def test_answer_to_a_question_in_the_review_file_answers_the_open_question(env):  # noqa: F811
    lookup, review, notes = analysed(env)
    text = review.path.read_text().replace("QUESTION: What is the maximum quantity per item?\nanswer:",
                                           "QUESTION: What is the maximum quantity per item?\nanswer: 10")
    review.path.write_text(text)
    report = import_review_answers(ReviewFile(review.path), lookup, "Asha", "PO", notes_path=notes)
    [note] = load_notes(notes)
    assert note.answers == "oq02" and "A: 10" in note.text and "-> CN-001 for FR-24" in report[0]
    assert import_review_answers(ReviewFile(review.path), lookup, "Asha", "PO", notes_path=notes) == []  # once


OLD = """## FR-24
reviewed: yes, use the cart page
version: 3
fingerprint: abc
rules: r1
changed: first analysis
criterion: AC1 | Only whole numbers from 1 to 10 are accepted
open questions: none
C | positive | AC1 | a quantity of 1 is accepted | the lower limit | none
> FR-24-C1 Draft. Kept from your v2 review. Proposed: not yet in the app.
C | negative | AC1 | a quantity of 0 is rejected | below the limit | none
> FR-24-C2 Draft. NEW in v3: AC1 changed since your review.
> Open item: [uncovered criterion] AC2 of FR-24 has no test condition: 0 is rejected.
GAP | the error message is not specified
comment: check the badge too
comment:
"""


def test_old_format_converts_without_losing_approvals_lines_or_comments(tmp_path):
    path = tmp_path / "review.md"
    path.write_text("# header\n\n" + OLD)
    old = ReviewFile(path).sections["FR-24"]
    rf = ReviewFile(path)
    rf.convert()
    rf.save()
    text = path.read_text()
    assert "fingerprint:" not in text and "version:" not in text
    assert "> C2: NEW in v3: AC1 changed since your review." in text and "Kept from" not in text
    assert "MISSING: AC2 of FR-24 has no test condition: 0 is rejected.\nanswer:" in text
    new = ReviewFile(path).sections["FR-24"]
    assert (new.reviewed, new.version, new.fingerprint, new.rules) == (True, 3, "abc", "r1")
    assert new.lines == old.lines and new.criteria == old.criteria and new.questions == set()
    assert new.comments == ["use the cart page", "check the badge too"]


def test_reviewer_can_add_a_short_condition_line(tmp_path):
    s = parse("## FR-24 (v1)\nreviewed: yes\nC | negative | AC1 | letters are rejected | none\ncomment:\n")["FR-24"]
    assert s.lines == ["C | negative | AC1 | letters are rejected | added by the reviewer | none"]
