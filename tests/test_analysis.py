"""Tests for requirement analysis (step 1b). Fake LLM replies, fake collection: no model.

One test per [code] rule in rules/analysis.md, named after the rule.
"""

import json
from pathlib import Path

import pytest

from rag_assistant.analysis import PROPOSED_NOTE, Analyzer, parse_lines, split_criteria
from rag_assistant.llm import FakeLLMClient, LLMReply
from rag_assistant.requirements import FactsLookup
from rag_assistant.retrieve import Retriever
from rag_assistant.rules import load_rules
from test_requirements import FakeCollection

SRC = Path(__file__).parent.parent / "src"


class ScriptedLLM(FakeLLMClient):
    """Analysis calls get the canned replies; R-A13 dependency checks (the calls with a
    schema) answer depends=True only for conditions containing `depends_word`."""

    def __init__(self, replies, depends_word="maximum"):
        super().__init__(replies)
        self.depends_word = depends_word

    def chat(self, system, user, schema=None):
        if schema is None:
            return super().chat(system, user)
        self.calls.append({"system": system, "user": user, "schema": schema})
        condition = user.split("<condition>")[1].split("</condition>")[0]
        return LLMReply(text=json.dumps({"reason": "test", "depends": self.depends_word in condition}),
                        model="fake")


def analyze(reply_lines, req="FR-24", replies=None, tmp_path=None):
    lookup = FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24"]})
    llm = ScriptedLLM(replies if replies is not None else ["\n".join(reply_lines)])
    analyzer = Analyzer(lookup, llm, load_rules(), trace_dir=tmp_path)
    [result] = analyzer.analyze(req)
    return result, llm


GOOD = [
    "C | positive | AC1 | quantity 1 is accepted | lower limit of the range | none",
    "C | boundary | AC1 | quantity 0 is rejected | just below the lower limit | none",
    "C | boundary | AC1 | quantity <UNDEFINED: maximum> is accepted | upper limit | oq02",
    "C | negative | AC1 | quantity 1.5 is rejected | only whole numbers are allowed | none",
    "C | negative | GAP-04 | quantity 100,000 is rejected | GAP-04 shows it is accepted today | oq02",
    "GAP | how the user changes quantity is not described",
]


def test_good_reply_becomes_conditions_with_why_and_criterion(tmp_path):
    r, llm = analyze(GOOD, tmp_path=tmp_path)
    assert [c.id for c in r.conditions] == ["FR-24-C1", "FR-24-C2", "FR-24-C3", "FR-24-C4", "FR-24-C5"]
    c1 = r.conditions[0]
    assert (c1.type, c1.covers, c1.why, c1.status) == ("positive", "AC1", "lower limit of the range", "Draft")
    assert c1.covers_text == "Only whole numbers from 1 to the maximum are accepted"
    # the prompt carries the rules and the open question
    assert "R-A21" in llm.calls[0]["system"] and 'id="oq02"' in llm.calls[0]["user"]
    trace = json.loads((tmp_path / next(p.name for p in tmp_path.iterdir())).read_text())
    assert trace["requirement_id"] == "FR-24" and len(trace["conditions"]) == 5


def test_R_A01_condition_without_criterion_becomes_suggestion():
    r, _ = analyze(["C | negative | NONE | cart page loads in under 2 s | speed matters | none"] + GOOD[:1])
    assert [c.condition for c in r.conditions] == ["quantity 1 is accepted"]
    [s] = [i for i in r.open_items if i.type == "suggestion"]
    assert "under 2 s" in s.text and s.raised_for == "Tester"


def test_R_A02_line_without_why_is_dropped_and_logged():
    r, _ = analyze(["C | positive | AC1 | quantity 1 is accepted |  | none"] + GOOD[1:2])
    assert len(r.conditions) == 1 and any("R-A02" in w for w in r.warnings)


def test_R_A03_duplicates_removed():
    r, _ = analyze([GOOD[0], GOOD[0].replace("accepted", "accepted.")])
    assert len(r.conditions) == 1 and any("R-A03" in w for w in r.warnings)


def test_R_A04_more_than_six_go_to_open_items():
    lines = [f"C | negative | AC1 | quantity -{n} is rejected | negatives break the range | none" for n in range(1, 9)]
    r, _ = analyze(lines)
    assert len(r.conditions) == 6
    assert sum("Over the limit" in i.text for i in r.open_items) == 2


def test_R_A05_linked_open_question_blocks_unlinked_needs_clarification():
    r, _ = analyze([GOOD[2], "C | positive | AC1 | quantity 2 is accepted | inside the range | oq07"])
    assert (r.conditions[0].status, r.conditions[0].depends_on) == ("Blocked", "oq02")
    assert r.conditions[1].status == "Needs clarification"


def test_R_A06_undefined_value_without_open_question_needs_clarification():
    r, _ = analyze(["C | negative | AC1 | quantity <UNDEFINED: step size> is rejected | step rule | none"])
    assert r.conditions[0].status == "Needs clarification"
    assert any(i.type == "clarification" and i.raised_for == "PO" for i in r.open_items)


def test_R_A07_invented_quoted_message_needs_clarification():
    r, _ = analyze(['C | negative | AC1 | message "Max 10 items" is shown for 11 | limit message | none'])
    assert r.conditions[0].status == "Needs clarification"
    assert any("Max 10 items" in n for n in r.conditions[0].notes)


def test_R_A08_numbers_not_in_source_are_flagged_as_agent_test_data():
    r, _ = analyze(GOOD[:5])
    notes = {c.id: " ".join(c.notes) for c in r.conditions}
    assert "1.5" in notes["FR-24-C4"]  # chosen by the agent
    assert "chosen by the agent" not in notes["FR-24-C1"]  # 1 is in the criterion
    assert "chosen by the agent" not in notes["FR-24-C2"]  # 0 = boundary below 1
    assert "chosen by the agent" not in notes["FR-24-C5"]  # 100,000 is in GAP-04


def test_R_A09_proposed_requirement_gets_note_on_every_condition():
    r, _ = analyze(GOOD[:2])
    assert all(PROPOSED_NOTE in c.notes for c in r.conditions)
    r, _ = analyze(["C | positive | AC1 | summary lists every item | core criterion | none"], req="FR-30")
    assert PROPOSED_NOTE not in r.conditions[0].notes  # FR-30 is Observed


def test_R_A10_and_R_A11_open_questions_and_gaps_are_open_items():
    r, _ = analyze(GOOD)
    types = [(i.type, i.text) for i in r.open_items]
    assert ("open question", "What is the maximum quantity per item?") in types  # plain words, no id
    assert ("knowledge gap", "how the user changes quantity is not described") in types


def test_R_A12_retry_once_then_open_item():
    r, llm = analyze(None, replies=["I cannot help with that.", "\n".join(GOOD[:1])])
    assert len([c for c in llm.calls if c["schema"] is None]) == 2 and len(r.conditions) == 1
    r, _ = analyze(None, replies=["nothing useful", "still nothing"])
    assert r.conditions == [] and any("by hand" in i.text for i in r.open_items)


def test_parse_tolerates_bullets_and_markdown():
    conditions, gaps, bad = parse_lines("- **C1** | positive | AC1 | x works | why | none\nSure! Here:\n")
    assert len(conditions) == 1 and bad == ["Sure! Here:"]


def test_criteria_split_and_rows_without_acceptance_criteria():
    lookup = FactsLookup(Retriever(FakeCollection(), embedder=None), {})
    [fr24] = lookup.lookup("FR-24")
    assert [c.id for c in split_criteria(fr24)] == ["AC1", "GAP-04"]
    [gap] = lookup.lookup("GAP-04")  # no acceptance criteria: tested against its own statement
    assert split_criteria(gap)[0].source == "requirement statement"


def test_every_code_rule_is_enforced_in_code():
    """A [code] rule without code naming its ID is a rule that silently does nothing."""
    code = "\n".join(p.read_text() for p in SRC.rglob("*.py"))
    missing = [r.id for r in load_rules() if "code" in r.kind and not r.planned and r.id not in code]
    assert missing == []


def test_bad_rule_line_and_duplicate_id_are_errors(tmp_path):
    (tmp_path / "team.md").write_text("- **R-TEAM01** [prompt] fine\n- **R-TEAM02** prompt broken\n")
    with pytest.raises(ValueError, match="format"):
        load_rules(tmp_path)
    (tmp_path / "team.md").write_text("- **R-TEAM01** [prompt] a\n- **R-TEAM01** [prompt] b\n")
    with pytest.raises(ValueError, match="duplicate"):
        load_rules(tmp_path)


def test_team_rule_reaches_the_prompt(tmp_path):
    (tmp_path / "team.md").write_text("- **R-TEAM01** [prompt] Titles start with a verb.\n")
    lookup = FactsLookup(Retriever(FakeCollection(), embedder=None), {})
    analyzer = Analyzer(lookup, FakeLLMClient([]), load_rules(tmp_path), trace_dir=None)
    assert "R-TEAM01: Titles start with a verb." in analyzer.system


def test_R_A13_condition_that_assumes_an_open_question_answer_is_blocked():
    r, llm = analyze(["C | boundary | AC1 | a quantity equal to the maximum is accepted | upper limit | none",
                      GOOD[0]])
    assert (r.conditions[0].status, r.conditions[0].depends_on) == ("Blocked", "oq02")
    assert r.conditions[1].status == "Draft"
    checks = [c for c in llm.calls if c["schema"] is not None]
    assert len(checks) == 2 and 'id="oq02"' in checks[0]["user"]


def test_R_A13_no_check_without_linked_open_questions():
    r, llm = analyze(["C | positive | AC1 | summary lists every item | core | none"], req="FR-30")
    assert all(c["schema"] is None for c in llm.calls)


def test_R_A13_failed_check_needs_clarification():
    lookup = FactsLookup(Retriever(FakeCollection(), embedder=None), {"oq02": ["FR-24"]})
    llm = FakeLLMClient([GOOD[0], "not json"])
    [r] = Analyzer(lookup, llm, load_rules(), trace_dir=None).analyze("FR-24")
    assert r.conditions[0].status == "Needs clarification"


def test_R_A14_every_questionable_condition_is_listed_in_open_items():
    r, _ = analyze(GOOD)
    for c in r.conditions:
        listed = [i for i in r.open_items if i.condition_id == c.id or c.id in i.blocks]
        if c.status == "Draft":
            assert listed == []
        else:
            assert listed and f"Listed in Open items: {listed[0].id}" in c.notes


def test_G5_blocked_conditions_share_one_item_per_open_question():
    r, _ = analyze(GOOD)
    blocked = [c.id for c in r.conditions if c.status == "Blocked"]
    [item] = [i for i in r.open_items if i.key == "oq02"]
    assert blocked and item.blocks == blocked and item.text == "What is the maximum quantity per item?"


def test_G1_open_item_ids_are_stable_across_runs_and_order():
    r1, _ = analyze(GOOD)
    r2, _ = analyze(list(reversed(GOOD[:1])) + GOOD[1:])
    ids1 = {i.text: i.id for i in r1.open_items}
    ids2 = {i.text: i.id for i in r2.open_items}
    assert all(ids2[t] == ids1[t] for t in ids1 if t in ids2)
    assert all(i.id.startswith("FR-24-OI-") for i in r1.open_items if i.type != "open question")
    assert {i.id for i in r1.open_items if i.type == "open question"} == {"OI-9052a"}  # one ID per question


def test_G10_list_of_checks_splits_but_value_lists_do_not():
    from rag_assistant.analysis import split_list
    assert split_list("Message “Your Cart, now”, total $0, Start Shopping button") == [
        "Message “Your Cart, now”", "total $0", "Start Shopping button"]
    assert split_list("Colours: Black, White, Red, Blue") == ["Colours: Black, White, Red, Blue"]
    assert split_list("If the cart is empty, the total is $0") == ["If the cart is empty, the total is $0"]
