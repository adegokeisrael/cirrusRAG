"""Rerankers and lexical support measures."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from cirrus.config import RerankerConfig
from cirrus.text import tokenize

IdfFn = Callable[[str], float]


def term_coverage(query_terms: list[str], text: str, idf: IdfFn | None = None) -> float:
    """IDF-weighted share of query content terms present in ``text`` (0..1)."""
    if not query_terms:
        return 0.0
    present = set(tokenize(text))
    weight = (lambda t: idf(t)) if idf else (lambda t: 1.0)
    total = sum(weight(t) for t in query_terms)
    if total <= 0:
        return 0.0
    return sum(weight(t) for t in query_terms if t in present) / total


class Reranker(Protocol):
    name: str

    def score(self, query: str, texts: list[str]) -> list[float]: ...


class NoReranker:
    name = "none"

    def score(self, query: str, texts: list[str]) -> list[float]:
        return [0.0] * len(texts)


class LexicalReranker:
    """Dependency-free reranker based on IDF-weighted term coverage."""

    name = "lexical"

    def __init__(self, idf: IdfFn | None = None):
        self.idf = idf

    def score(self, query: str, texts: list[str]) -> list[float]:
        terms = list(dict.fromkeys(tokenize(query)))
        return [term_coverage(terms, t, self.idf) for t in texts]


class CrossEncoderReranker:
    """BGE reranker or any sentence-transformers CrossEncoder."""

    name = "cross_encoder"

    def __init__(self, model: str):
        from sentence_transformers import CrossEncoder  # optional dependency

        self._model = CrossEncoder(model)

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        import math

        raw = self._model.predict([(query, t) for t in texts])
        return [1 / (1 + math.exp(-float(s))) for s in raw]


def build_reranker(cfg: RerankerConfig, idf: IdfFn | None = None) -> Reranker:
    if cfg.provider == "cross_encoder":
        return CrossEncoderReranker(cfg.model)
    if cfg.provider == "none":
        return NoReranker()
    return LexicalReranker(idf)
