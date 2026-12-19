"""Embedding providers.

``hashing`` is a deterministic, dependency-free feature-hashing embedder. It is
the default so that the system and its tests run anywhere, but it is a lexical
approximation, not a semantic model. For real deployments use
``sentence_transformers`` (for example BGE-M3 or multilingual E5) or an
OpenAI-compatible embeddings endpoint.
"""

from __future__ import annotations

import hashlib
from typing import Protocol

import numpy as np

from cirrus.config import EmbeddingConfig
from cirrus.text import tokenize


class Embedder(Protocol):
    dim: int
    name: str

    def embed(self, texts: list[str]) -> np.ndarray: ...


def _normalise(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (mat / norms).astype(np.float32)


class HashingEmbedder:
    def __init__(self, dim: int = 768):
        self.dim = dim
        self.name = f"hashing-{dim}"

    def _bucket(self, feature: str) -> tuple[int, float]:
        h = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "little") % self.dim
        sign = 1.0 if h[4] & 1 else -1.0
        return idx, sign

    def _features(self, text: str) -> dict[str, float]:
        toks = tokenize(text)
        feats: dict[str, float] = {}
        for t in toks:
            feats["u:" + t] = feats.get("u:" + t, 0.0) + 1.0
            padded = f"#{t}#"
            for i in range(max(1, len(padded) - 3)):
                g = "c:" + padded[i : i + 4]
                feats[g] = feats.get(g, 0.0) + 0.25
        for a, b in zip(toks, toks[1:], strict=False):
            k = f"b:{a}_{b}"
            feats[k] = feats.get(k, 0.0) + 0.5
        return feats

    def embed(self, texts: list[str]) -> np.ndarray:
        mat = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for feat, weight in self._features(text).items():
                idx, sign = self._bucket(feat)
                mat[row, idx] += sign * (1.0 + np.log(weight)) if weight >= 1 else sign * weight
        return _normalise(mat)


class SentenceTransformerEmbedder:
    def __init__(self, model: str, batch_size: int = 32):
        from sentence_transformers import SentenceTransformer  # optional dependency

        self._model = SentenceTransformer(model)
        self.dim = int(self._model.get_sentence_embedding_dimension())
        self.batch_size = batch_size
        self.name = model

    def embed(self, texts: list[str]) -> np.ndarray:
        vecs = self._model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)


class OpenAICompatibleEmbedder:
    """Any server exposing ``POST /embeddings`` in the OpenAI format (OpenAI,
    Azure OpenAI via a proxy, vLLM, Ollama, LM Studio, TEI with an adapter)."""

    def __init__(self, model: str, base_url: str | None, api_key: str | None, dim: int, batch_size: int = 32):
        import httpx

        self.model = model
        self.dim = dim
        self.batch_size = batch_size
        self.name = model
        self._client = httpx.Client(
            base_url=(base_url or "https://api.openai.com/v1").rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
            timeout=60.0,
        )

    def embed(self, texts: list[str]) -> np.ndarray:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            resp = self._client.post("/embeddings", json={"model": self.model, "input": texts[i : i + self.batch_size]})
            resp.raise_for_status()
            data = sorted(resp.json()["data"], key=lambda d: d["index"])
            out.extend(d["embedding"] for d in data)
        mat = np.asarray(out, dtype=np.float32)
        if mat.size:
            self.dim = mat.shape[1]
        return _normalise(mat) if mat.size else np.zeros((0, self.dim), dtype=np.float32)


def build_embedder(cfg: EmbeddingConfig) -> Embedder:
    if cfg.provider == "sentence_transformers":
        return SentenceTransformerEmbedder(cfg.model, cfg.batch_size)
    if cfg.provider == "openai":
        return OpenAICompatibleEmbedder(cfg.model, cfg.base_url, cfg.api_key, cfg.dim, cfg.batch_size)
    return HashingEmbedder(cfg.dim)
