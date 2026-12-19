"""Document parsers.

Each parser returns a ``ParsedDocument`` made of text blocks (with page and
section references preserved) and, for tabular sources, structured records.
Optional dependencies (PyMuPDF, python-docx, openpyxl) are imported lazily so
the core install stays light; a missing dependency produces a clear error.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Block:
    text: str
    page: int | None = None
    section: str | None = None


@dataclass
class ParsedDocument:
    blocks: list[Block] = field(default_factory=list)
    records: list[dict[str, Any]] | None = None
    parse_status: str = "ok"
    warnings: list[str] = field(default_factory=list)
    title: str | None = None

    @property
    def text(self) -> str:
        return "\n\n".join(b.text for b in self.blocks)


class ParserError(Exception):
    pass


Parser = Callable[[bytes, str], ParsedDocument]
_REGISTRY: dict[str, Parser] = {}


def register(*extensions: str) -> Callable[[Parser], Parser]:
    def deco(fn: Parser) -> Parser:
        for ext in extensions:
            _REGISTRY[ext.lower()] = fn
        return fn

    return deco


def supported_extensions() -> list[str]:
    return sorted(_REGISTRY)


def parse_bytes(data: bytes, filename: str) -> ParsedDocument:
    ext = Path(filename).suffix.lower()
    parser = _REGISTRY.get(ext)
    if parser is None:
        raise ParserError(f"No parser registered for '{ext}'. Supported: {', '.join(supported_extensions())}")
    try:
        return parser(data, filename)
    except ParserError:
        raise
    except ImportError as exc:  # optional dependency missing
        raise ParserError(f"Parser for '{ext}' needs an optional dependency: {exc}. Try: pip install 'cirrus-rag[parsers]'") from exc
    except Exception as exc:
        return ParsedDocument(blocks=[], parse_status="failed", warnings=[f"{type(exc).__name__}: {exc}"])


def parse_file(path: str | Path) -> ParsedDocument:
    p = Path(path)
    return parse_bytes(p.read_bytes(), p.name)


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


# --------------------------------------------------------------------------
# Text and Markdown
# --------------------------------------------------------------------------

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


@register(".md", ".markdown", ".txt", ".rst")
def parse_markdown(data: bytes, filename: str) -> ParsedDocument:
    text = _decode(data)
    blocks: list[Block] = []
    section: str | None = None
    title: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if buf and "".join(buf).strip():
            blocks.append(Block("\n".join(buf).strip(), section=section))
        buf.clear()

    for line in text.splitlines():
        m = _HEADING.match(line)
        if m:
            flush()
            section = m.group(2).strip()
            if title is None and len(m.group(1)) == 1:
                title = section
            continue
        if not line.strip():
            flush()
            continue
        buf.append(line)
    flush()
    return ParsedDocument(blocks=blocks, title=title)


@register(".html", ".htm")
def parse_html(data: bytes, filename: str) -> ParsedDocument:
    text = _decode(data)
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?i)<\s*(br|/p|/div|/h[1-6]|/li|/tr)\s*/?>", "\n\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    import html

    text = html.unescape(text)
    return parse_markdown(text.encode("utf-8"), filename)


# --------------------------------------------------------------------------
# Structured sources
# --------------------------------------------------------------------------


def _records_to_blocks(records: list[dict[str, Any]]) -> list[Block]:
    return [Block("; ".join(f"{k}: {v}" for k, v in r.items() if v not in (None, ""))) for r in records]


@register(".csv", ".tsv")
def parse_csv(data: bytes, filename: str) -> ParsedDocument:
    text = _decode(data)
    delimiter = "\t" if filename.lower().endswith(".tsv") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    records = [{(k or "").strip(): (v or "").strip() for k, v in row.items()} for row in reader]
    return ParsedDocument(blocks=_records_to_blocks(records), records=records)


@register(".json", ".jsonl")
def parse_json(data: bytes, filename: str) -> ParsedDocument:
    text = _decode(data)
    if filename.lower().endswith(".jsonl"):
        items = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        items = json.loads(text)
    if isinstance(items, dict):
        if isinstance(items.get("records"), list):
            items = items["records"]
        else:
            blocks = []
            for k, v in items.items():
                if isinstance(v, str):
                    blocks.append(Block(v, section=k))
                else:
                    blocks.append(Block(f"{k}: {json.dumps(v, ensure_ascii=False)}", section=k))
            return ParsedDocument(blocks=blocks, title=items.get("title") if isinstance(items.get("title"), str) else None)
    records = [r for r in items if isinstance(r, dict)]
    return ParsedDocument(blocks=_records_to_blocks(records), records=records)


@register(".xlsx", ".xlsm")
def parse_xlsx(data: bytes, filename: str) -> ParsedDocument:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    records: list[dict[str, Any]] = []
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header = [str(h).strip() if h is not None else f"col{i}" for i, h in enumerate(rows[0])]
        for row in rows[1:]:
            if all(v is None for v in row):
                continue
            rec = {h: ("" if v is None else str(v)) for h, v in zip(header, row, strict=False)}
            rec["_sheet"] = ws.title
            records.append(rec)
    return ParsedDocument(blocks=_records_to_blocks(records), records=records)


# --------------------------------------------------------------------------
# Office and PDF
# --------------------------------------------------------------------------


@register(".docx")
def parse_docx(data: bytes, filename: str) -> ParsedDocument:
    import docx  # python-docx

    d = docx.Document(io.BytesIO(data))
    blocks: list[Block] = []
    section: str | None = None
    title: str | None = None
    for para in d.paragraphs:
        txt = para.text.strip()
        if not txt:
            continue
        style = (para.style.name or "").lower() if para.style is not None else ""
        if style.startswith("heading") or style == "title":
            section = txt
            if title is None:
                title = txt
            continue
        blocks.append(Block(txt, section=section))
    for t_index, table in enumerate(d.tables):
        rows = [[c.text.strip() for c in r.cells] for r in table.rows]
        if len(rows) > 1:
            header = rows[0]
            for r in rows[1:]:
                blocks.append(Block("; ".join(f"{h}: {v}" for h, v in zip(header, r, strict=False) if v), section=f"Table {t_index + 1}"))
    return ParsedDocument(blocks=blocks, title=title)


@register(".pdf")
def parse_pdf(data: bytes, filename: str) -> ParsedDocument:
    import pymupdf  # PyMuPDF

    blocks: list[Block] = []
    warnings: list[str] = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for page_no, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            if not text.strip():
                warnings.append(f"page {page_no}: no extractable text (scanned? consider OCR)")
                continue
            for para in re.split(r"\n\s*\n", text):
                para = " ".join(para.split())
                if para:
                    blocks.append(Block(para, page=page_no))
    status = "ok" if not warnings else ("partial" if blocks else "failed")
    return ParsedDocument(blocks=blocks, parse_status=status, warnings=warnings)
