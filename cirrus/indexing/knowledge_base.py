"""KnowledgeBase: one façade over the metadata store, vector index, lexical
index and document graph. All writes go through here so the indexes stay in
step and relationship metadata (supersession) is kept consistent."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

import numpy as np

from cirrus.config import Settings
from cirrus.indexing.embeddings import Embedder, build_embedder
from cirrus.indexing.graph import DocumentGraph
from cirrus.indexing.memory import BM25Index, MemoryVectorIndex
from cirrus.indexing.store import DocumentStore, LocalStore, SQLStore
from cirrus.types import Chunk, DocumentMetadata

log = logging.getLogger(__name__)


class KnowledgeBase:
    def __init__(self, settings: Settings, *, persist: bool = True):
        self.settings = settings
        self._lock = threading.RLock()
        self._persist = persist
        data_dir = settings.path(settings.data_dir)
        self.index_dir: Path | None = (data_dir / "index") if persist else None

        if settings.storage.backend == "sql":
            self.store: DocumentStore = SQLStore(settings.storage.sql_url)
        else:
            self.store = LocalStore(self.index_dir)

        self.embedder: Embedder = build_embedder(settings.embeddings)

        if settings.indexes.vector == "qdrant":
            from cirrus.indexing.qdrant_index import QdrantVectorIndex

            self.vector = QdrantVectorIndex(settings.indexes.qdrant, self.embedder.dim)
            self._vector_is_memory = False
        else:
            self.vector = MemoryVectorIndex(self.embedder.dim)
            self._vector_is_memory = True

        if settings.indexes.lexical == "opensearch":
            from cirrus.indexing.opensearch_index import OpenSearchLexicalIndex

            self.lexical = OpenSearchLexicalIndex(settings.indexes.opensearch)
            self._lexical_is_memory = False
        else:
            self.lexical = BM25Index()
            self._lexical_is_memory = True

        self.graph = DocumentGraph()
        self._warm_start()

    # ------------------------------------------------------------------
    def _vector_cache_paths(self) -> tuple[Path, Path] | None:
        if self.index_dir is None:
            return None
        return self.index_dir / f"vectors-{self.embedder.name.replace('/', '_')}.npy", self.index_dir / "vector_ids.json"

    def _warm_start(self) -> None:
        """Rebuild in-memory indexes from the persistent store."""
        chunks = self.store.all_chunks()
        docs = self.store.list_documents()
        self.graph.rebuild(docs)
        if not chunks:
            return
        if self._lexical_is_memory:
            self.lexical.add(chunks)
        if self._vector_is_memory:
            vectors = None
            paths = self._vector_cache_paths()
            if paths and paths[0].exists() and paths[1].exists():
                ids = json.loads(paths[1].read_text())
                if ids == [c.chunk_id for c in chunks]:
                    vectors = np.load(paths[0])
            if vectors is None:
                vectors = self.embedder.embed([self._embed_text(c) for c in chunks])
            self.vector.add(chunks, vectors)
        log.info("Knowledge base loaded: %d documents, %d chunks", len(docs), len(chunks))

    @staticmethod
    def _embed_text(c: Chunk) -> str:
        prefix = f"{c.metadata.title}. {c.section}. " if c.section else f"{c.metadata.title}. "
        return prefix + c.text

    def _save(self) -> None:
        if not self._persist:
            return
        self.store.persist()
        paths = self._vector_cache_paths()
        if paths and self._vector_is_memory:
            paths[0].parent.mkdir(parents=True, exist_ok=True)
            np.save(paths[0], self.vector._mat)  # type: ignore[attr-defined]
            paths[1].write_text(json.dumps(self.vector._ids))  # type: ignore[attr-defined]

    # ------------------------------------------------------------------
    def add_document(self, meta: DocumentMetadata, chunks: list[Chunk], *, save: bool = True) -> None:
        with self._lock:
            if self.store.get_document(meta.document_id) is not None:
                self.delete_document(meta.document_id, save=False)
            self.store.put_document(meta)
            self.store.put_chunks(chunks)
            if chunks:
                vecs = self.embedder.embed([self._embed_text(c) for c in chunks])
                self.vector.add(chunks, vecs)
                self.lexical.add(chunks)
            self.refresh_relations()
            if save:
                self._save()

    def delete_document(self, document_id: str, *, save: bool = True) -> bool:
        with self._lock:
            if self.store.get_document(document_id) is None:
                return False
            self.vector.delete_documents({document_id})
            self.lexical.delete_documents({document_id})
            self.store.delete_document(document_id)
            self.refresh_relations()
            if save:
                self._save()
            return True

    def refresh_relations(self) -> None:
        """Recompute ``superseded_by`` from every document's ``supersedes``."""
        docs = self.store.list_documents()
        successors: dict[str, list[str]] = {}
        for d in docs:
            for old in d.supersedes:
                successors.setdefault(old, []).append(d.document_id)
        for d in docs:
            new = sorted(successors.get(d.document_id, []))
            if new != d.superseded_by:
                d.superseded_by = new
                self.store.put_document(d)
        self.graph.rebuild(docs)

    def save(self) -> None:
        with self._lock:
            self._save()

    # ------------------------------------------------------------------
    def document(self, document_id: str) -> DocumentMetadata | None:
        return self.store.get_document(document_id)

    def hydrate(self, chunk_ids: list[str]) -> list[Chunk]:
        """Load chunks with *current* document metadata (single source of truth)."""
        chunks = self.store.get_chunks(chunk_ids)
        out: list[Chunk] = []
        for c in chunks:
            meta = self.store.get_document(c.document_id)
            if meta is None:
                continue
            out.append(c.model_copy(update={"metadata": meta}))
        return out

    def stats(self) -> dict[str, int]:
        return {
            "documents": len(self.store.list_documents()),
            "chunks": len(self.store.all_chunks()),
            "graph_edges": self.graph.edge_count(),
        }
