"""Two invented documents whose requirements are use cases and batch jobs, to try the reader without client files.

    uv run python evals/usecase_sample.py docs/usecase_sample     # writes the Word files
    uv run python -m rag_assistant.ingest "docs/usecase_sample/Library_BackOffice_sample.docx"

Nothing in them comes from a real project: a city library with staff, members and loans.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import docx
from PIL import Image, ImageDraw, ImageFont

FIELDS = ("No", "Field", "Type", "Mandatory", "Rule")


def screen(title: str, fields: list[str], button: str, message: str = "") -> io.BytesIO:
    """A simple form as a picture."""
    image = Image.new("RGB", (900, 170 + 70 * len(fields)), "white")
    d, big, small = ImageDraw.Draw(image), ImageFont.load_default(30), ImageFont.load_default(22)
    d.text((30, 20), title, fill="black", font=big)
    y = 80
    for f in fields:
        d.text((30, y + 8), f, fill="black", font=small)
        d.rectangle((330, y, 860, y + 42), outline="gray", width=2)
        y += 70
    if message:
        d.text((30, y), message, fill="red", font=small)
    d.rectangle((680, y + 25, 860, y + 70), fill="#1a5fb4")
    d.text((700, y + 35), button, fill="white", font=small)
    out = io.BytesIO()
    image.save(out, "PNG")
    out.seek(0)
    return out


def table(doc, *rows) -> None:
    t = doc.add_table(rows=0, cols=len(rows[0]))
    for r in rows:
        for cell, text in zip(t.add_row().cells, r):
            cell.text = text


def back_office(path: Path) -> None:
    doc = docx.Document()
    doc.add_heading("Introduction", 1)
    doc.add_paragraph("This document describes the back office of the city library.")
    doc.add_heading("Use cases", 1)

    doc.add_heading("UC-LB-002: Staff Management", 2)
    table(doc, ("Use Case ID", "UC-LB-002"), ("Actor", "Library Admin"), ("Pre-condition", "The Library Admin is signed in"))
    doc.add_heading("Create View", 3)
    doc.add_paragraph("The Library Admin adds a staff member.")
    table(doc, FIELDS, ("1", "Staff ID", "Text", "Yes", "Exactly 6 digits"),
          ("2", "Full name", "Text", "Yes", "Maximum 60 characters"),
          ("3", "Email", "Text", "Yes", "Must be a valid email address"),
          ("4", "Branch", "Drop-down", "Yes", "Central, North or South. Default is Central"),
          ("5", "Phone", "Text", "No", "Up to 15 digits"))
    doc.add_picture(screen("Create staff member", ["Staff ID", "Full name", "Email", "Branch", "Phone"], "Save",
                           "This staff ID is already in use"))
    doc.add_paragraph("Figure 1: Create staff member (UC-LB-002)")
    doc.add_heading("Error messages", 4)
    table(doc, ("Code", "Condition", "Message"), ("E101", "A mandatory field is empty", "Please fill in all mandatory fields."),
          ("E102", "The email is already used by another staff member", "This email is already registered."))
    doc.add_heading("Update View", 3)
    table(doc, FIELDS, ("1", "Staff ID", "Label", "-", "Read only"), ("2", "Full name", "Text", "Yes", "Maximum 60 characters"))
    doc.add_paragraph("The system shall ask for a confirmation before the changes are saved.")
    doc.add_picture(screen("Update staff member", ["Staff ID", "Full name"], "Update", "Save changes to this staff member?"))
    doc.add_paragraph("Figure 2: Update staff member (UC-LB-002)")
    doc.add_heading("Delete View", 3)
    doc.add_paragraph("A staff member with open loans cannot be deleted.")

    doc.add_heading("UC-LB-07 Return a Book", 2)
    doc.add_paragraph("A member brings a book back to any branch.")
    doc.add_heading("Main flow", 3)
    for step in ("The librarian scans the book.", "The system closes the loan and shows the return date.",
                 "If the book is more than 14 days late, the system adds a fine of 2.00."):
        doc.add_paragraph(step, style="List Number")
    doc.save(path)


def batch_jobs(path: Path) -> None:
    doc = docx.Document()
    doc.add_heading("Introduction", 1)
    doc.add_paragraph("The jobs below run every night.")
    for name, time, rule in (("Overdue Reminder Job", "01:00", "A member gets one reminder when a loan is 1 day late."),
                             ("Daily Loan Report", "02:30", "The report must list all loans of the day before.")):
        doc.add_heading(name, 1)
        doc.add_heading("Schedule", 2)
        table(doc, ("Item", "Value"), ("Start time", time), ("Frequency", "Daily"))
        doc.add_heading("Process Flow", 2)
        doc.add_paragraph(rule)
        doc.add_paragraph("If the job fails, it shall run again after 10 minutes, at most 3 times.")
    doc.save(path)


def write(folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    out = [folder / "Library_BackOffice_sample.docx", folder / "Library_BatchJobs_sample.docx"]
    back_office(out[0])
    batch_jobs(out[1])
    return out


if __name__ == "__main__":
    print("\n".join(map(str, write(Path(sys.argv[1] if len(sys.argv) > 1 else "docs/usecase_sample")))))
