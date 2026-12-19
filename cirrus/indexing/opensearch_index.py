"""OpenSearch / Elasticsearch-compatible lexical index adapter
(``pip install 'cirrus-rag[opensearch]'``).

Uses BM25 on an English-analysed text field plus keyword fields for access
metadata. The access filter is applied in the ``filter`` clause of a bool
query, so it is enforced by the search engine rather than after the fact.
"""

from __future__ import annotations

from functools import lru_cache

from cirrus.config import OpenSearchConfig
from cirrus.text import tokenize
from cirrus.types import AccessFilter, Chunk

_MAPPING = {
    "settings": {"index": {"number_of_shards": 1}},
    "mappings": {
        "properties": {
            "chunk_id": {"type": "keyword"},
            "document_id": {"type": "keyword"},
            "tenant_id": {"type": "keyword"},
            "classification": {"type": "keyword"},
            "access_scope": {"type": "keyword"},
            "title": {"type": "text", "analyzer": "english"},
            "section": {"type": "text", "analyzer": "english"},
            "text": {"type": "text", "analyzer": "english"},
        }
    },
}


class OpenSearchLexicalIndex:
    name = "lexical"

    def __init__(self, cfg: OpenSearchConfig):
        from opensearchpy import OpenSearch, helpers

        self._helpers = helpers
        auth = (cfg.username, cfg.password) if cfg.username else None
        self._client = OpenSearch(hosts=cfg.hosts, http_auth=auth, verify_certs=cfg.verify_certs)
        self.index = cfg.index
        if not self._client.indices.exists(index=self.index):
            self._client.indices.create(index=self.index, body=_MAPPING)

    def add(self, chunks: list[Chunk]) -> None:
        actions = [
            {
                "_index": self.index,
                "_id": c.chunk_id,
                "_source": {
                    "chunk_id": c.chunk_id,
                    "document_id": c.document_id,
                    "tenant_id": c.metadata.tenant_id,
                    "classification": c.metadata.classification,
                    "access_scope": c.metadata.access_scope,
                    "title": c.metadata.title,
                    "section": c.section or "",
                    "text": c.text,
                },
            }
            for c in chunks
        ]
        self._helpers.bulk(self._client, actions, refresh=True)
        self._df.cache_clear()

    def delete_documents(self, document_ids: set[str]) -> None:
        self._client.delete_by_query(index=self.index, body={"query": {"terms": {"document_id": list(document_ids)}}}, refresh=True)
        self._df.cache_clear()

    def search(self, query: str, flt: AccessFilter, k: int) -> list[tuple[str, float]]:
        body = {
            "size": k,
            "query": {
                "bool": {
                    "must": [{"multi_match": {"query": query, "fields": ["text", "title^2", "section"]}}],
                    "filter": [
                        {"term": {"tenant_id": flt.tenant_id}},
                        {"terms": {"classification": flt.allowed_classifications}},
                        {"terms": {"access_scope": flt.groups}},
                    ],
                }
            },
            "_source": ["chunk_id"],
        }
        res = self._client.search(index=self.index, body=body)
        return [(h["_source"]["chunk_id"], float(h["_score"])) for h in res["hits"]["hits"]]

    @property
    def n_docs(self) -> int:
        return int(self._client.count(index=self.index)["count"])

    @lru_cache(maxsize=4096)  # noqa: B019 - per-instance cache is acceptable here
    def _df(self, term: str) -> int:
        return int(self._client.count(index=self.index, body={"query": {"match": {"text": term}}})["count"])

    def idf(self, term: str) -> float:
        import math

        n = max(1, self.n_docs)
        df = self._df(term)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def __len__(self) -> int:
        return self.n_docs


__all__ = ["OpenSearchLexicalIndex", "tokenize"]
