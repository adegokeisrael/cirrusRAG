"""Enterprise ingestion engine: parse, normalise, verify, chunk, index."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cirrus.config import Settings, load_yaml
from cirrus.indexing.knowledge_base import KnowledgeBase
from cirrus.ingestion.chunking import chunk_document, chunk_hash
from cirrus.parsing import ParsedDocument, ParserError, parse_bytes
from cirrus.text import parse_date, sha256
from cirrus.types import Chunk, DocumentMetadata

log = logging.getLogger(__name__)

_DATE_FIELDS = ("created_at", "modified_at", "effective_from", "effective_until")


@dataclass
class IngestResult:
    document_id: str
    chunks: int
    parse_status: str
    integrity_status: str
    warnings: list[str] = field(default_factory=list)


def build_metadata(raw: dict[str, Any], parsed: ParsedDocument, filename: str) -> DocumentMetadata:
    data = {k: v for k, v in raw.items() if k != "path"}
    for f in _DATE_FIELDS:
        if f in data:
            data[f] = parse_date(data[f])
    data.setdefault("document_id", Path(filename).stem)
    data.setdefault("title", parsed.title or Path(filename).stem.replace("_", " ").title())
    data.setdefault("source_uri", filename)
    known = set(DocumentMetadata.model_fields)
    extra = {k: v for k, v in data.items() if k not in known}
    core = {k: v for k, v in data.items() if k in known}
    core.setdefault("extra", {}).update(extra)
    for list_field in ("access_scope", "supersedes", "references", "tags"):
        if isinstance(core.get(list_field), str):
            core[list_field] = [s.strip() for s in core[list_field].split(",") if s.strip()]
    return DocumentMetadata.model_validate(core)


class IngestionPipeline:
    def __init__(self, settings: Settings, kb: KnowledgeBase):
        self.settings = settings
        self.kb = kb

    def ingest_bytes(self, data: bytes, filename: str, metadata: dict[str, Any] | None = None, *, save: bool = True) -> IngestResult:
        try:
            parsed = parse_bytes(data, filename)
        except ParserError as exc:
            parsed = ParsedDocument(parse_status="failed", warnings=[str(exc)])
        meta = build_metadata(metadata or {}, parsed, filename)
        meta.parse_status = parsed.parse_status
        meta.content_hash = sha256(parsed.text) if parsed.blocks else None

        if meta.expected_hash and meta.content_hash != meta.expected_hash:
            meta.integrity_status = "failed"
            parsed.warnings.append("content hash does not match expected_hash from the source system")
        elif parsed.parse_status == "failed":
            meta.integrity_status = "failed"
        elif meta.verified_source or (meta.expected_hash and meta.content_hash == meta.expected_hash):
            meta.integrity_status = "verified"
        else:
            meta.integrity_status = "unchecked"

        raw_chunks = chunk_document(parsed, self.settings.chunking.max_words, self.settings.chunking.overlap_sentences)
        chunks = [
            Chunk(
                chunk_id=f"{meta.document_id}::c{i:04d}",
                document_id=meta.document_id,
                text=rc["text"],
                position=i,
                page=rc["page"],
                section=rc["section"],
                record=rc["record"],
                content_hash=chunk_hash(rc["text"]),
                metadata=meta,
            )
            for i, rc in enumerate(raw_chunks)
        ]
        self.kb.add_document(meta, chunks, save=save)
        for w in parsed.warnings:
            log.warning("%s: %s", meta.document_id, w)
        return IngestResult(meta.document_id, len(chunks), meta.parse_status, meta.integrity_status, parsed.warnings)

    def ingest_file(self, path: str | Path, metadata: dict[str, Any] | None = None, *, save: bool = True) -> IngestResult:
        p = Path(path)
        return self.ingest_bytes(p.read_bytes(), p.name, metadata, save=save)

    def ingest_manifest(self, manifest_path: str | Path) -> list[IngestResult]:
        """Ingest every document listed in a YAML manifest.

        A manifest has optional ``defaults`` applied to every entry and a
        ``documents`` list; each entry has a ``path`` (relative to the
        manifest) plus any ``DocumentMetadata`` fields.
        """
        mp = Path(manifest_path)
        manifest = load_yaml(mp)
        defaults = manifest.get("defaults", {}) or {}
        results: list[IngestResult] = []
        for entry in manifest.get("documents", []) or []:
            meta = {**defaults, **entry}
            results.append(self.ingest_file(mp.parent / entry["path"], meta, save=False))
        self.kb.save()
        return results
