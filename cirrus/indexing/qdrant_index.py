"""Qdrant vector index adapter (``pip install 'cirrus-rag[qdrant]'``).

Access metadata is stored in the point payload and enforced with a Qdrant
filter at query time, so unauthorised vectors are never returned.
"""

from __future__ import annotations

import uuid

import numpy as np

from cirrus.config import QdrantConfig
from cirrus.types import AccessFilter, Chunk

_NS = uuid.UUID("6f1c2b8e-3d4a-4f5e-9a7b-1c2d3e4f5a6b")


class QdrantVectorIndex:
    name = "vector"

    def __init__(self, cfg: QdrantConfig, dim: int):
        from qdrant_client import QdrantClient
        from qdrant_client.http import models as qm

        self._qm = qm
        self.collection = cfg.collection
        self.dim = dim
        if cfg.location:
            self._client = QdrantClient(location=cfg.location)
        else:
            self._client = QdrantClient(url=cfg.url, api_key=cfg.api_key or None)
        if not self._client.collection_exists(self.collection):
            self._client.create_collection(self.collection, vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE))
            if not cfg.location:  # payload indexes only matter on a Qdrant server
                for field in ("tenant_id", "classification", "access_scope", "document_id"):
                    self._client.create_payload_index(self.collection, field, qm.PayloadSchemaType.KEYWORD)

    @staticmethod
    def point_id(chunk_id: str) -> str:
        return str(uuid.uuid5(_NS, chunk_id))

    def add(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        qm = self._qm
        points = [
            qm.PointStruct(
                id=self.point_id(c.chunk_id),
                vector=vectors[i].tolist(),
                payload={
                    "chunk_id": c.chunk_id,
                    "document_id": c.document_id,
                    "tenant_id": c.metadata.tenant_id,
                    "classification": c.metadata.classification,
                    "access_scope": c.metadata.access_scope,
                },
            )
            for i, c in enumerate(chunks)
        ]
        for start in range(0, len(points), 256):
            self._client.upsert(self.collection, points=points[start : start + 256])

    def delete_documents(self, document_ids: set[str]) -> None:
        qm = self._qm
        self._client.delete(
            self.collection,
            points_selector=qm.FilterSelector(
                filter=qm.Filter(must=[qm.FieldCondition(key="document_id", match=qm.MatchAny(any=list(document_ids)))])
            ),
        )

    def _filter(self, flt: AccessFilter):
        qm = self._qm
        return qm.Filter(
            must=[
                qm.FieldCondition(key="tenant_id", match=qm.MatchValue(value=flt.tenant_id)),
                qm.FieldCondition(key="classification", match=qm.MatchAny(any=flt.allowed_classifications)),
                qm.FieldCondition(key="access_scope", match=qm.MatchAny(any=flt.groups)),
            ]
        )

    def search(self, vector: np.ndarray, flt: AccessFilter, k: int) -> list[tuple[str, float]]:
        res = self._client.query_points(self.collection, query=vector.tolist(), query_filter=self._filter(flt), limit=k, with_payload=True)
        return [(p.payload["chunk_id"], float(p.score)) for p in res.points if p.payload]

    def __len__(self) -> int:
        return int(self._client.count(self.collection).count)
