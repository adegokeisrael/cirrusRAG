"""Regenerate the binary documents of the Acme corpus (DOCX and PDF).

They are committed to the repository, so you only need this if you change
their content. Requires python-docx and PyMuPDF:

    pip install 'cirrus-rag[parsers]'
    python evaluation/datasets/acme/build_binary_docs.py
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent / "docs"


def build_docx() -> None:
    import docx

    d = docx.Document()
    d.add_heading("Records Retention Policy", level=1)
    d.add_heading("Retention periods", level=2)
    d.add_paragraph("Client records must be retained for seven years after the end of the engagement.")
    d.add_paragraph("Employee records must be retained for six years after employment ends.")
    d.add_heading("Disposal", level=2)
    d.add_paragraph("Records past their retention period must be disposed of securely and the disposal logged.")
    out = HERE / "legal" / "records_retention_policy.docx"
    out.parent.mkdir(parents=True, exist_ok=True)
    d.core_properties.author = "Acme Legal"
    d.save(out)


def build_pdf() -> None:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    paras = [
        "Information Security Standard",
        "Passwords must be at least 14 characters long.",
        "Multi-factor authentication (MFA) is required for all remote access to company systems.",
        "Security incidents must be reported to the Security Operations Centre within 24 hours.",
    ]
    y = 72
    for p in paras:
        page.insert_textbox(pymupdf.Rect(72, y, 540, y + 60), p, fontsize=11)
        y += 60
    out = HERE / "it" / "information_security_standard.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.set_metadata({"author": "Acme IT Security", "title": "Information Security Standard"})
    doc.save(out, garbage=4, deflate=True)


if __name__ == "__main__":
    build_docx()
    build_pdf()
    print("Built DOCX and PDF documents in", HERE)
