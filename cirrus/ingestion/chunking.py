"""Structure-aware chunking that preserves page and section references."""

from __future__ import annotations

from cirrus.parsing import ParsedDocument
from cirrus.text import sha256, split_sentences


def chunk_document(parsed: ParsedDocument, max_words: int = 180, overlap_sentences: int = 1) -> list[dict]:
    """Return chunk dicts: text, page, section, record."""
    out: list[dict] = []
    if parsed.records is not None:
        for block, rec in zip(parsed.blocks, parsed.records, strict=False):
            out.append({"text": block.text, "page": block.page, "section": block.section, "record": rec})
        return out

    buf: list[str] = []
    buf_words = 0
    cur_section = None
    cur_page = None

    def flush(keep_overlap: bool) -> None:
        nonlocal buf, buf_words
        if buf:
            text = " ".join(buf).strip()
            if text:
                out.append({"text": text, "page": cur_page, "section": cur_section, "record": None})
        tail = buf[-overlap_sentences:] if keep_overlap and overlap_sentences else []
        buf = list(tail)
        buf_words = sum(len(s.split()) for s in buf)

    for block in parsed.blocks:
        if block.section != cur_section or block.page != cur_page:
            flush(keep_overlap=False)
            cur_section, cur_page = block.section, block.page
        for sent in split_sentences(block.text):
            n = len(sent.split())
            if buf_words + n > max_words and buf:
                flush(keep_overlap=True)
            buf.append(sent)
            buf_words += n
        # paragraph boundary: close the chunk if it is reasonably full
        if buf_words >= max_words * 0.6:
            flush(keep_overlap=False)
    flush(keep_overlap=False)
    return out


def chunk_hash(text: str) -> str:
    return sha256(text)
