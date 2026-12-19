"""Document and chunk metadata stores.

``LocalStore`` keeps everything in memory and persists to JSON files in the
data directory: zero setup, good for evaluation and small deployments.
``SQLStore`` uses SQLAlchemy and works with PostgreSQL (recommended for
production) or SQLite.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from cirrus.types import Chunk, DocumentMetadata


class DocumentStore(Protocol):
    def put_document(self, meta: DocumentMetadata) -> None: ...
    def get_document(self, document_id: str) -> DocumentMetadata | None: ...
    def list_documents(self, tenant_id: str | None = None) -> list[DocumentMetadata]: ...
    def delete_document(self, document_id: str) -> None: ...
    def put_chunks(self, chunks: Iterable[Chunk]) -> None: ...
    def get_chunks(self, chunk_ids: Iterable[str]) -> list[Chunk]: ...
    def chunks_for_document(self, document_id: str) -> list[Chunk]: ...
    def all_chunks(self) -> list[Chunk]: ...
    def persist(self) -> None: ...


class LocalStore:
    def __init__(self, directory: Path | None = None):
        self.directory = directory
        self._docs: dict[str, DocumentMetadata] = {}
        self._chunks: dict[str, Chunk] = {}
        self._by_doc: dict[str, list[str]] = {}
        if directory is not None:
            self._load()

    # persistence ----------------------------------------------------------
    def _load(self) -> None:
        assert self.directory is not None
        docs_path = self.directory / "documents.json"
        chunks_path = self.directory / "chunks.jsonl"
        if docs_path.exists():
            for d in json.loads(docs_path.read_text(encoding="utf-8")):
                meta = DocumentMetadata.model_validate(d)
                self._docs[meta.document_id] = meta
        if chunks_path.exists():
            with chunks_path.open(encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        c = Chunk.model_validate_json(line)
                        self._chunks[c.chunk_id] = c
                        self._by_doc.setdefault(c.document_id, []).append(c.chunk_id)

    def persist(self) -> None:
        if self.directory is None:
            return
        self.directory.mkdir(parents=True, exist_ok=True)
        (self.directory / "documents.json").write_text(
            json.dumps([d.model_dump(mode="json") for d in self._docs.values()], indent=1), encoding="utf-8"
        )
        with (self.directory / "chunks.jsonl").open("w", encoding="utf-8") as fh:
            for c in self._chunks.values():
                fh.write(c.model_dump_json() + "\n")

    # documents ------------------------------------------------------------
    def put_document(self, meta: DocumentMetadata) -> None:
        self._docs[meta.document_id] = meta

    def get_document(self, document_id: str) -> DocumentMetadata | None:
        return self._docs.get(document_id)

    def list_documents(self, tenant_id: str | None = None) -> list[DocumentMetadata]:
        return [d for d in self._docs.values() if tenant_id is None or d.tenant_id == tenant_id]

    def delete_document(self, document_id: str) -> None:
        self._docs.pop(document_id, None)
        for cid in self._by_doc.pop(document_id, []):
            self._chunks.pop(cid, None)

    # chunks ---------------------------------------------------------------
    def put_chunks(self, chunks: Iterable[Chunk]) -> None:
        for c in chunks:
            if c.chunk_id not in self._chunks:
                self._by_doc.setdefault(c.document_id, []).append(c.chunk_id)
            self._chunks[c.chunk_id] = c

    def get_chunks(self, chunk_ids: Iterable[str]) -> list[Chunk]:
        return [self._chunks[c] for c in chunk_ids if c in self._chunks]

    def chunks_for_document(self, document_id: str) -> list[Chunk]:
        return self.get_chunks(self._by_doc.get(document_id, []))

    def all_chunks(self) -> list[Chunk]:
        return list(self._chunks.values())


class SQLStore:
    """SQLAlchemy-backed store. Chunk metadata is denormalised as JSON so the
    schema stays stable while the metadata model evolves."""

    def __init__(self, url: str):
        from sqlalchemy import JSON, Column, MetaData, String, Table, Text, create_engine

        self._engine = create_engine(url, future=True)
        md = MetaData()
        self._docs = Table(
            "cirrus_documents",
            md,
            Column("document_id", String(255), primary_key=True),
            Column("tenant_id", String(255), index=True),
            Column("payload", JSON),
        )
        self._chunks = Table(
            "cirrus_chunks",
            md,
            Column("chunk_id", String(255), primary_key=True),
            Column("document_id", String(255), index=True),
            Column("payload", Text),
        )
        md.create_all(self._engine)

    def put_document(self, meta: DocumentMetadata) -> None:
        with self._engine.begin() as conn:
            conn.execute(self._docs.delete().where(self._docs.c.document_id == meta.document_id))
            conn.execute(
                self._docs.insert().values(document_id=meta.document_id, tenant_id=meta.tenant_id, payload=meta.model_dump(mode="json"))
            )

    def get_document(self, document_id: str) -> DocumentMetadata | None:
        with self._engine.connect() as conn:
            row = conn.execute(self._docs.select().where(self._docs.c.document_id == document_id)).first()
        return DocumentMetadata.model_validate(row.payload) if row else None

    def list_documents(self, tenant_id: str | None = None) -> list[DocumentMetadata]:
        q = self._docs.select()
        if tenant_id is not None:
            q = q.where(self._docs.c.tenant_id == tenant_id)
        with self._engine.connect() as conn:
            return [DocumentMetadata.model_validate(r.payload) for r in conn.execute(q)]

    def delete_document(self, document_id: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(self._chunks.delete().where(self._chunks.c.document_id == document_id))
            conn.execute(self._docs.delete().where(self._docs.c.document_id == document_id))

    def put_chunks(self, chunks: Iterable[Chunk]) -> None:
        chunks = list(chunks)
        if not chunks:
            return
        with self._engine.begin() as conn:
            conn.execute(self._chunks.delete().where(self._chunks.c.chunk_id.in_([c.chunk_id for c in chunks])))
            conn.execute(
                self._chunks.insert(),
                [{"chunk_id": c.chunk_id, "document_id": c.document_id, "payload": c.model_dump_json()} for c in chunks],
            )

    def get_chunks(self, chunk_ids: Iterable[str]) -> list[Chunk]:
        ids = list(chunk_ids)
        if not ids:
            return []
        with self._engine.connect() as conn:
            rows = {r.chunk_id: r for r in conn.execute(self._chunks.select().where(self._chunks.c.chunk_id.in_(ids)))}
        return [Chunk.model_validate_json(rows[i].payload) for i in ids if i in rows]

    def chunks_for_document(self, document_id: str) -> list[Chunk]:
        with self._engine.connect() as conn:
            rows = conn.execute(self._chunks.select().where(self._chunks.c.document_id == document_id))
            return sorted((Chunk.model_validate_json(r.payload) for r in rows), key=lambda c: c.position)

    def all_chunks(self) -> list[Chunk]:
        with self._engine.connect() as conn:
            return [Chunk.model_validate_json(r.payload) for r in conn.execute(self._chunks.select())]

    def persist(self) -> None:  # writes are transactional already
        return None
