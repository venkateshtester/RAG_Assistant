"""Writes docs/Screenshots_demo_shop.docx: a sample with screenshots in every place they can stand. All content is invented.

    uv run python evals/screenshots/make_docx.py
"""

from pathlib import Path

from docx import Document
from docx.shared import Inches

HERE = Path(__file__).parent
doc = Document()
doc.core_properties.title = "Screenshots sample requirements"


def picture(name: str, where=None, width: float = 5.5) -> None:
    (where or doc.add_paragraph()).add_run().add_picture(str(HERE / f"{name}.png"), width=Inches(width))


def table(headers: list[str], rows: list[list[str]]):
    t = doc.add_table(rows=1, cols=len(headers), style="Table Grid")
    for cell, text in zip(t.rows[0].cells, headers):
        cell.text = text
    for row in rows:
        for cell, text in zip(t.add_row().cells, row):
            cell.text = text
    return t


COLUMNS = ["ID", "The system shall", "Acceptance criteria", "Priority", "Basis"]
doc.add_heading("Screenshots sample requirements", 1)
doc.add_paragraph("Dec 27, 2026 · @Sample")
picture("logo", width=1)
doc.add_heading("1. Functional requirements", 2)

doc.add_heading("1.1 Delivery address", 3)
table(COLUMNS, [["FR-41", "check the delivery address before payment", "Required fields and formats are checked as shown in the screenshot", "Must", "Proposed"],
                ["FR-42", "let the user go back to the cart from the address page", "The cart is unchanged after going back", "Should", "Proposed"]])
picture("address")
doc.add_paragraph("Figure 1: Address page with errors (FR-41)")

doc.add_heading("1.2 Gift cards", 3)
t = table([*COLUMNS, "Screenshot"], [["FR-43", "limit the number of gift cards in one order", "An order over the limit cannot be checked out", "Must", "Proposed", ""]])
picture("cartlimit", t.rows[1].cells[5].paragraphs[0], 2.5)

doc.add_heading("1.3 My orders", 3)
table(COLUMNS, [["FR-44", "show the user's orders with their status", "Every order of the user is listed with number, date, status and total", "Must", "Proposed"],
                ["FR-45", "let the user cancel an order", "A shipped order can be cancelled within 24 hours", "Must", "Proposed"]])
picture("orders")
doc.add_paragraph("The user confirms the cancellation of FR-45 in this window:")
picture("dialog", width=3.5)
doc.save("docs/Screenshots_demo_shop.docx")
