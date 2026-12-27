"""Comparing a downloaded file with the page: invented orders, no browser, no model."""

import csv
from datetime import date, datetime

import pytest
from openpyxl import Workbook

from file_check import read
from file_check.compare import FAIL, PASS, PENDING, PageTable, compare_file, write_differences
from file_check.read import FileProblem, NoResult, read_file
from file_check.page import page_table, total_of
from file_check.step import COMPARE, DOWNLOAD, VAGUE, asked, file_step, pick_key, sheet_in
from file_check.values import DIFFERENT, SAME, UNCLEAR, compare_values

HEAD = ["Order ID", "Customer", "Total"]
ROWS = [["007", "Asha", "1,250.00"], ["008", "Ben", "99.50"], ["1009", "Chitra", "10.00"]]
FILE = [["007", "Asha", 1250], ["008", "Ben", 99.5], ["1009", "Chitra", 10]]


def page(rows=ROWS, **more):
    return PageTable(HEAD, rows, **more)


def excel(path, rows, head=HEAD, title="Orders"):
    wb = Workbook()
    wb.active.title = title
    for row in ([head] if head else []) + rows:
        wb.active.append(row)
    wb.save(path)
    return path


def text(path, rows, head=HEAD, mark=",", encoding="utf-8"):
    with path.open("w", newline="", encoding=encoding) as f:
        csv.writer(f, delimiter=mark).writerows([head, *rows])
    return path


def check(path, shown=None, columns=HEAD, key="Order ID", **more):
    return compare_file(shown or page(), path, columns, key, **more)


@pytest.mark.parametrize("name", ["orders.xlsx", "orders.xlsm", "orders.csv"])
def test_the_three_formats_pass(tmp_path, name):
    """R-F01, R-F05"""
    make = text if name.endswith("csv") else excel
    out = check(make(tmp_path / name, FILE))
    assert (out.result, out.compared, out.differences, out.unclear) == (PASS, 3, [], [])


@pytest.mark.parametrize("what, rows, says", [
    ("wrong value", [FILE[0], ["008", "Ben", 99.05], FILE[2]], "Order ID 008, Total: page shows '99.50', file has '99.05'"),
    ("swapped columns", [[a, c, b] for a, b, c in FILE], "Customer: page shows 'Asha', file has '1250'"),
    ("missing row", FILE[:2], "Order ID 1009, whole row"),
    ("lost zeros", [[7, "Asha", 1250], *FILE[1:]], "Order ID: page shows '007', file has '7'"),
    ("empty cell", [["007", None, 1250], *FILE[1:]], "Customer: page shows 'Asha', file has ''"),
    ("upper case", [["007", "ASHA", 1250], *FILE[1:]], "file has 'ASHA'"),
])
def test_a_planted_error_fails_and_is_named(tmp_path, what, rows, says):
    """R-F06, R-F08, R-F12"""
    for path in (excel(tmp_path / "o.xlsx", rows), text(tmp_path / "o.csv", rows)):
        out = check(path)
        assert out.result == FAIL and any(says in str(d) for d in out.differences), what


def test_a_missing_column_fails(tmp_path):
    out = check(excel(tmp_path / "o.xlsx", [r[:2] for r in FILE], HEAD[:2]))
    assert out.result == FAIL and out.differences[0].column == "Total"


def test_rows_match_by_key_and_order_counts_only_when_asked(tmp_path):
    """R-F08, R-F09"""
    path = excel(tmp_path / "o.xlsx", FILE[::-1])
    assert check(path).result == PASS
    out = check(path, in_order=True)
    assert out.result == FAIL and out.differences[0].why == "another order"


def test_a_key_that_cannot_identify_a_row_is_pending(tmp_path):
    """R-F08"""
    assert check(excel(tmp_path / "twice.xlsx", [*FILE, FILE[0]])).result == PENDING
    assert "total line" in " ".join(check(excel(tmp_path / "sum.xlsx", [*FILE, [None, "Total", 1359.5]])).unclear)
    assert check(excel(tmp_path / "other.xlsx", [["A1", "Asha", 1], ["A2", "Ben", 2]])).result == PENDING


def test_without_a_key_a_difference_is_pending(tmp_path):
    """R-F10"""
    assert check(excel(tmp_path / "o.xlsx", FILE), key="").result == PASS
    assert check(excel(tmp_path / "r.xlsx", FILE[::-1]), key="").result == PENDING


def test_a_column_matched_by_the_model_can_pass_but_not_fail(tmp_path):
    """R-F10"""
    names = ["Order ID", "Customer", "Order total"]
    good = check(excel(tmp_path / "o.xlsx", FILE, names), guessed={"Total": "Order total"})
    assert good.result == PASS and "model matched" in good.notes[0]
    bad = check(excel(tmp_path / "b.xlsx", [["007", "Asha", 1], *FILE[1:]], names), guessed={"Total": "Order total"})
    assert bad.result == PENDING and not bad.differences


def test_part_of_the_data_on_the_page(tmp_path):
    """R-F11"""
    path = excel(tmp_path / "o.xlsx", FILE)
    assert check(path, page(ROWS[:2], partial=True)).result == PENDING
    out = check(path, page(ROWS[:2], partial=True, total=3))
    assert out.result == PASS and "2 of 3" in out.notes[0]
    assert check(path, page(ROWS[:2], partial=True, total=125)).result == FAIL
    assert check(path, page(ROWS[:2])).result == PENDING  # rows the page does not show


def test_a_vague_step_or_an_empty_page_is_pending(tmp_path):
    """R-F04, R-F12"""
    path = excel(tmp_path / "o.xlsx", FILE)
    assert check(path, columns=[], key="").result == PENDING
    assert check(path, page([])).result == PENDING
    assert check(path, columns=["Discount"]).result == PENDING


def test_unreadable_files_are_pending(tmp_path, monkeypatch):
    """R-F01, R-F03"""
    for name, content in {"o.pdf": b"%PDF", "o.xlsx": b"not a zip", "empty.csv": b"", "cut.csv": b'a,b\n"1,2',
                          "login.csv": b"<!DOCTYPE html><title>Sign in</title>", "o.csv": b"a,b\n\0\0,1"}.items():
        (tmp_path / name).write_bytes(content)
        assert check(tmp_path / name).result == PENDING, name
    big = excel(tmp_path / "big.xlsx", FILE)
    monkeypatch.setattr(read, "MAX_BYTES", big.stat().st_size + 1)  # small as a zip, larger unpacked
    with pytest.raises(FileProblem, match="unpacks"):
        read_file(big)


def test_sheets_hidden_parts_and_a_title_above_the_headings(tmp_path):
    """R-F04"""
    path = tmp_path / "o.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Orders"
    for row in (["Orders of May"], [], HEAD, *FILE):
        ws.append(row)
    ws.row_dimensions[5].hidden = True
    ws.column_dimensions["B"].hidden = True
    other = wb.create_sheet("Notes")
    wb.save(path)
    assert "several sheets" in check(path).unclear[0]
    out = check(path, sheet="orders")
    assert out.result == PASS and "hidden row" in out.notes[0] and "column" in out.notes[1]
    assert "no sheet" in check(path, sheet="Sales").unclear[0]
    other.sheet_state = "hidden"
    wb.save(path)
    assert check(path).result == PASS


def test_a_formula_without_a_saved_result_is_pending(tmp_path):
    """R-F02"""
    out = check(excel(tmp_path / "o.xlsx", [["007", "Asha", "=1000+250"], *FILE[1:]]))
    assert out.result == PENDING and "no saved result" in out.unclear[0]


def test_excel_formats_that_change_the_meaning(tmp_path):
    wb = Workbook()
    wb.active.append([7, datetime(2026, 3, 4), datetime(2026, 3, 4, 14, 30)])
    wb.active["A1"].number_format = "000"
    wb.active["B1"].number_format = "dd/mm/yyyy"
    wb.save(tmp_path / "o.xlsx")
    assert read_file(tmp_path / "o.xlsx").rows == [["007", date(2026, 3, 4), datetime(2026, 3, 4, 14, 30)]]


@pytest.mark.parametrize("mark, encoding", [(";", "utf-8"), ("\t", "utf-16"), (",", "utf-8-sig"), (";", "cp1252")])
def test_csv_separators_and_encodings(tmp_path, mark, encoding):
    path = text(tmp_path / "o.csv", [["007", "Zoë, Ltd", "1250.00"]], mark=mark, encoding=encoding)
    assert check(path, page([["007", "Zoë, Ltd", "1,250.00"]])).result == PASS


def test_a_semicolon_file_with_decimal_commas_is_split_right(tmp_path):
    path = tmp_path / "o.csv"
    path.write_text("Order ID;Customer;Total\n007;Asha;1250,50\n008;Ben;99,50\n")
    assert read_file(path).rows[1] == ["007", "Asha", "1250,50"]


@pytest.mark.parametrize("shown, value, verdict", [
    ("₹1,25,000.00", 125000, SAME), ("$10", "€10", DIFFERENT), ("Rs. 500", 500, SAME), ("15%", 0.15, SAME),
    ("0.3", 0.1 + 0.2, SAME), ("(50.00)", -50, SAME), ("99.50", 99.499, DIFFERENT), ("0", None, DIFFERENT),
    ("Black  T-Shirt ", "Black T-Shirt", SAME), ("007", 7, DIFFERENT), ("TRUE", True, SAME), ("1", True, DIFFERENT),
    ("1250.50", "1250,50", UNCLEAR), ("-", None, UNCLEAR), ("5", NoResult(), UNCLEAR),
    ("4 Mar 2026", date(2026, 3, 4), SAME), ("March 4, 2026", "2026-03-04", SAME), ("25/12/2026", date(2026, 12, 25), SAME),
    ("03/04/2026", date(2026, 4, 3), UNCLEAR), ("03/04/2026", date(2026, 5, 3), DIFFERENT),
    ("4 Mar 2026, 2:30 PM", datetime(2026, 3, 4, 14, 30), SAME), ("4 Mar 2026, 2:30 PM", datetime(2026, 3, 4, 2, 30), DIFFERENT),
    ("4 Mar 2026", datetime(2026, 3, 4, 14, 30), SAME), ("4 Mar 2026 14:30", date(2026, 3, 4), UNCLEAR),
])
def test_values(shown, value, verdict):
    """R-F05, R-F06, R-F07"""
    assert compare_values(shown, value)[0] == verdict


def test_the_date_order_setting_settles_a_doubt():
    """R-F07"""
    assert compare_values("03/04/2026", date(2026, 4, 3), "DMY")[0] == SAME
    assert compare_values("03/04/2026", date(2026, 4, 3), "MDY")[0] == DIFFERENT


def test_the_difference_list_starts_no_formula(tmp_path):
    """R-F13"""
    out = check(text(tmp_path / "o.csv", [["007", "=HYPERLINK(1)", "-5"], *FILE[1:]]))
    rows = list(csv.reader(write_differences(out, tmp_path / "d.csv").open(encoding="utf-8-sig")))
    assert rows[1][3] == "'=HYPERLINK(1)" and rows[2][3] == "-5"


# ---- what the step asks -----------------------------------------------------------------------------

@pytest.mark.parametrize("action, expected, kind", [
    ("Click Export", "The file orders.csv is downloaded", DOWNLOAD),
    ("Click Export", "The Excel file is downloaded and its Total matches the page", COMPARE),
    ("Open the downloaded file", "Order ID and Total match the Orders page", COMPARE),
    ("Compare orders.xlsx with the page", "The values are the same", COMPARE),
    ("Open orders.csv", "The file is correct", VAGUE),
    ("Go to the orders page", "The Orders table and the Export CSV button are shown", None),
    ("Upload orders.csv", "The rows match the file", None),
    ("Click Apply", "The total matches the cart", None),
    ("Click Login", "The profile page is opened", None),
])
def test_which_steps_are_about_a_file(action, expected, kind):
    """R-F14"""
    found = file_step(action, expected)
    assert (found.kind if found else None) == kind


OPEN = "Open orders.xlsx"


@pytest.mark.parametrize("expected, columns, key", [
    ("The columns Order ID, Customer and Total match the table on the page, matched by Order ID", {"Order ID", "Customer", "Total"}, "Order ID"),
    ('In sheet "May", Customer and "total" are the same as on the Orders page', {"Customer", "Total"}, ""),
    ("For each Order ID, the Total in the file equals the Total on the page", {"Order ID", "Total"}, "Order ID"),
    ("The file contains all orders shown on the page", set(HEAD), ""),
])
def test_columns_and_key_come_from_the_words(expected, columns, key):
    """R-F14"""
    want = asked(OPEN, expected, HEAD, HEAD, "May", {"orders"})
    assert (set(want.columns), want.key, want.unchecked) == (columns, key, [])


@pytest.mark.parametrize("expected, left", [
    ("Order ID, Discount and Total match the page", "Discount"),
    ("Order ID matches and each Discount matches the page", "Discount"),
    ("Total and the Discount on this page match the file", "Discount"),
    ("Total matches the page and the header is bold", "bold"),
    ("Total in the file matches the page, rounded", "rounded"),
    ("The file contains all 125 orders of the page", "125"),
    ("Total in the file does not match the page", "not"),
    ("The file matches the page only for Customer", "only"),
    ("The file contains all invoices of the page", "invoices"),
])
def test_what_the_agent_cannot_check_is_named(expected, left):
    """R-F15: otherwise a part of the step would pass unseen"""
    assert left in asked(OPEN, expected, HEAD, HEAD, about={"orders"}).unchecked


def test_the_columns_come_in_the_order_of_the_page():
    """Or the same words would give other code in the next script (R-S39)"""
    assert asked(OPEN, "Total, Customer and Order ID match the page", HEAD, HEAD).columns == HEAD


def test_the_same_order_is_not_the_column_order():
    want = asked(OPEN, "Total in the file matches the page in the same order", ["Order", "Total"], ["Order", "Total"])
    assert want.in_order and want.columns == ["Total"] and not want.unchecked


def test_a_safe_key_is_found_and_an_unsafe_one_is_not():
    """R-F14"""
    assert pick_key(HEAD, ROWS, HEAD) == "Order ID"
    assert pick_key(HEAD, [ROWS[0], ROWS[0]], HEAD) == ""
    assert pick_key(["Customer", "Total"], [["Asha", "1"], ["Ben", "2"]], ["Customer", "Total"]) == ""


def test_the_sheet_the_step_names():
    """R-F04"""
    assert sheet_in("In the Orders sheet, Total matches", ["Orders", "Notes"]) == "Orders"
    assert sheet_in('In sheet "Sales 2026"', ["Orders"]) == "Sales 2026"
    assert sheet_in("Open the sheet and compare", ["Orders"]) == ""


# ---- the table on the page --------------------------------------------------------------------------

def seen(*tables, lines=(), pager=False):
    return {"tables": [{"columns": c, "rows": r, "more": False} for c, r in tables], "pager": pager, "lines": list(lines),
            "title": "Shop", "headings": ["Orders"]}


def test_the_table_that_the_step_means():
    """R-F16"""
    prices = (["Size", "Price"], [["S", "5"]])
    found, _ = page_table(seen((["Order ID ▲", "Total"], [["1", "2"]]), prices), "Order ID and Total match")
    assert found.columns == ["Order ID", "Total"]
    assert page_table(seen(prices, prices), "Price matches")[0] is None
    assert page_table(seen(), "Total matches")[0] is None


@pytest.mark.parametrize("lines, total", [
    (["Showing 1-10 of 125"], 125), (["1 – 10 of 1,250 orders"], 1250), (["125 orders"], 125), (["Total orders: 125"], 125),
    (["3 items"], None), (["125 orders", "Showing 1-10 of 90"], None), (["You saved 5 orders today"], None), (["4 Mar 2026"], None),
])
def test_the_total_the_page_states(lines, total):
    """R-F11: a wrong total would be a false Fail, so only clear wording counts"""
    assert total_of(seen(lines=lines)) == total
