from pathlib import Path

import pytest

from cirrus.parsing import ParserError, parse_bytes, parse_file

DOCS = Path(__file__).resolve().parents[1] / "evaluation" / "datasets" / "acme" / "docs"


def test_markdown_sections():
    p = parse_bytes(b"# Title\n\n## Part A\n\nFirst para.\n\n## Part B\n\nSecond para.", "x.md")
    assert p.title == "Title"
    assert [(b.section, b.text) for b in p.blocks] == [("Part A", "First para."), ("Part B", "Second para.")]


def test_csv_records():
    p = parse_file(DOCS / "finance" / "infrastructure_expenditure_fy2025.csv")
    assert p.records and p.records[0]["department"] == "Engineering"
    assert len(p.blocks) == len(p.records)


def test_json_dict():
    p = parse_file(DOCS / "misc" / "it_helpdesk_faq.json")
    assert any("self-service portal" in b.text for b in p.blocks)


def test_docx_and_pdf():
    d = parse_file(DOCS / "legal" / "records_retention_policy.docx")
    assert any("seven years" in b.text for b in d.blocks)
    pdf = parse_file(DOCS / "it" / "information_security_standard.pdf")
    assert pdf.blocks[0].page == 1 and "14 characters" in pdf.text


def test_unknown_extension():
    with pytest.raises(ParserError):
        parse_bytes(b"x", "file.xyz")
