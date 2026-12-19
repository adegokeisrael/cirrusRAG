"""In-process vector and BM25 indexes with permission pre-filtering."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

from cirrus.security.acl import PermissionPolicy
from cirrus.text import tokenize
from cirrus.types import AccessFilter, Chunk


class MemoryVectorIndex:
    name = "vector"

    def __init__(self, dim: int):
        self.dim = dim
        self._ids: list[str] = []
        self._chunks: dict[str, Chunk] = {}
        self._mat = np.zeros((0, dim), dtype=np.float32)

    def add(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        keep = [i for i, c in enumerate(chunks) if c.chunk_id not in self._chunks]
        for i in keep:
            self._ids.append(chunks[i].chunk_id)
            self._chunks[chunks[i].chunk_id] = chunks[i]
        if keep:
            self._mat = np.vstack([self._mat, vectors[keep]])

    def delete_documents(self, document_ids: set[str]) -> None:
        mask = [self._chunks[c].document_id not in document_ids for c in self._ids]
        self._mat = self._mat[np.array(mask, dtype=bool)] if self._ids else self._mat
        removed = [c for c, m in zip(self._ids, mask, strict=False) if not m]
        self._ids = [c for c, m in zip(self._ids, mask, strict=False) if m]
        for c in removed:
            self._chunks.pop(c, None)

    def search(self, vector: np.ndarray, flt: AccessFilter, k: int) -> list[tuple[str, float]]:
        if not self._ids:
            return []
        allowed = np.array([PermissionPolicy.filter_matches(flt, self._chunks[c].metadata) for c in self._ids])
        if not allowed.any():
            return []
        sims = self._mat @ vector.astype(np.float32)
        sims = np.where(allowed, sims, -np.inf)
        top = np.argsort(-sims)[:k]
        return [(self._ids[i], float(sims[i])) for i in top if np.isfinite(sims[i]) and sims[i] > 0]

    def __len__(self) -> int:
        return len(self._ids)


class BM25Index:
    name = "lexical"

    def __init__(self, k1: float = 1.4, b: float = 0.75):
        self.k1, self.b = k1, b
        self._chunks: dict[str, Chunk] = {}
        self._tf: dict[str, Counter[str]] = {}
        self._len: dict[str, int] = {}
        self._df: Counter[str] = Counter()
        self._postings: dict[str, set[str]] = {}

    def _text(self, c: Chunk) -> str:
        # Titles and sections carry useful lexical signal.
        return f"{c.metadata.title} {c.section or ''} {c.text}"

    def add(self, chunks: list[Chunk]) -> None:
        for c in chunks:
            if c.chunk_id in self._chunks:
                continue
            toks = tokenize(self._text(c))
            tf = Counter(toks)
            self._chunks[c.chunk_id] = c
            self._tf[c.chunk_id] = tf
            self._len[c.chunk_id] = len(toks)
            for t in tf:
                self._df[t] += 1
                self._postings.setdefault(t, set()).add(c.chunk_id)

    def delete_documents(self, document_ids: set[str]) -> None:
        for cid in [c for c, ch in self._chunks.items() if ch.document_id in document_ids]:
            for t in self._tf[cid]:
                self._df[t] -= 1
                self._postings[t].discard(cid)
            del self._chunks[cid], self._tf[cid], self._len[cid]

    @property
    def n_docs(self) -> int:
        return len(self._chunks)

    def idf(self, term: str) -> float:
        n = max(1, self.n_docs)
        df = self._df.get(term, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def search(self, query: str, flt: AccessFilter, k: int) -> list[tuple[str, float]]:
        terms = tokenize(query)
        if not terms or not self._chunks:
            return []
        avgdl = sum(self._len.values()) / max(1, len(self._len))
        scores: dict[str, float] = {}
        for t in set(terms):
            idf = self.idf(t)
            for cid in self._postings.get(t, ()):
                if not PermissionPolicy.filter_matches(flt, self._chunks[cid].metadata):
                    continue
                tf = self._tf[cid][t]
                denom = tf + self.k1 * (1 - self.b + self.b * self._len[cid] / avgdl)
                scores[cid] = scores.get(cid, 0.0) + idf * tf * (self.k1 + 1) / denom
        return sorted(scores.items(), key=lambda kv: -kv[1])[:k]

    def __len__(self) -> int:
        return len(self._chunks)
