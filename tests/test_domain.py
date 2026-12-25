"""Tests for the domain view (domains/, rules/domain.md). No model: fake LLMClient."""

import pytest

from rag_assistant.rules import load_rules
from test_testcase_agent import DRAFT, Fake, approved
from testcase_agent.domain import DomainCheck, load_domain
from testcase_agent.generate import TestCaseAgent, sources_block

DOMAIN_TC = ("TITLE | Verify quantity 0 is rejected\nPRE | A product with stock is in the cart\n"
             "STEP | FSD | Set the quantity to 0 | The quantity is rejected\nDOMAIN | D-EC02")
CHECK_REPLY = ("D-EC01 | gap | What happens if the item sells out while it is in the cart?\n"
               "D-EC02 | covered | AC1 gives the range\n"
               "D-EC03 | na | not about quantity\n"
               "D-EC99 | gap | an invented point")


def ecommerce():
    return load_domain("ecommerce")


def test_R_D01_ecommerce_file_loads_with_unique_ids():
    d = ecommerce()
    assert d.title.startswith("E-commerce") and len(d.points) >= 12
    assert len({p.id for p in d.points}) == len(d.points)


def test_R_D01_broken_line_or_duplicate_stops_the_run(tmp_path):
    (tmp_path / "x.md").write_text("- **D-X01** no areas here\n")
    with pytest.raises(ValueError, match="format"):
        load_domain("x", tmp_path)
    (tmp_path / "y.md").write_text("- **D-Y01** [cart] a\n- **D-Y01** [cart] b\n")
    with pytest.raises(ValueError, match="duplicate"):
        load_domain("y", tmp_path)
    with pytest.raises(FileNotFoundError):
        load_domain("banking", tmp_path)


def test_domain_view_can_be_switched_off():
    assert load_domain("none") is None and load_domain("") is None


def test_R_D02_points_match_section_words_specific_first_capped():
    d = ecommerce()
    cart = [p.id for p in d.matching("3.5 Cart")]
    assert cart[0] == "D-EC01" and "D-EC13" not in cart and len(cart) <= 10
    assert all("all" in p.areas for p in d.matching("4. Business rules and data"))
    assert not any("order" in p.areas and "all" not in p.areas for p in d.matching("9. Border settings"))


def test_R_D04_and_R_D05_gap_becomes_po_open_item_unknown_point_dropped():
    a = approved([DRAFT])
    check = DomainCheck(Fake([CHECK_REPLY]), ecommerce(), load_rules()).check(a.analysis, sources_block(a.analysis, []))
    [item] = check.items
    assert (item.type, item.raised_for, item.requirement_id) == ("domain gap", "PO", "FR-24")
    assert item.text.startswith("D-EC01 (domain view, gap): What happens")
    assert any("R-D05" in w and "D-EC99" in w for w in check.warnings)
    assert check.verdicts["D-EC02"] == "covered"


def test_R_D06_flavor_reaches_the_prompt_and_used_points_are_noted():
    llm = Fake([CHECK_REPLY, DOMAIN_TC])
    r = TestCaseAgent(llm, load_rules(), trace_dir=None, domain=ecommerce()).generate([approved([DRAFT])])
    [tc] = r.test_cases
    assert any(n.startswith("Domain view: D-EC02") for n in tc.notes)
    tc_call = llm.calls[1]
    assert "<domain_view>" in tc_call["user"] and "DOMAIN |" in tc_call["system"]
    assert any(i.type == "domain gap" for i in r.open_items)


def test_R_D03_domain_points_are_never_a_source_for_the_verifier():
    llm = Fake([CHECK_REPLY, DOMAIN_TC])
    TestCaseAgent(llm, load_rules(), trace_dir=None, domain=ecommerce()).generate([approved([DRAFT])])
    verify_calls = [c for c in llm.calls if c["schema"]]
    assert verify_calls and all("domain_view" not in c["user"] and "D-EC" not in c["user"] for c in verify_calls)


def test_R_D05_domain_line_naming_a_point_not_sent_is_dropped():
    llm = Fake(["", DOMAIN_TC.replace("D-EC02", "D-EC02, D-EC13")])
    r = TestCaseAgent(llm, load_rules(), trace_dir=None, domain=ecommerce()).generate([approved([DRAFT])])
    assert any("R-D05" in w and "D-EC13" in w for w in r.warnings)
    assert "D-EC13" not in " ".join(r.test_cases[0].notes)


def test_without_domain_there_is_no_extra_call():
    llm = Fake([DOMAIN_TC])
    TestCaseAgent(llm, load_rules(), trace_dir=None).generate([approved([DRAFT])])
    assert not any("domain_view" in c["user"] for c in llm.calls)
