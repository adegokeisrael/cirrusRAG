"""A lightweight document relationship graph.

Edges come from explicit metadata (``references``, ``supersedes``) declared at
ingestion. This is deliberately a "graph-lite" component: the blueprint asks
that graph retrieval be retained only where experiments show added value, so
it is optional and cheap. Replace with Neo4j or a relational graph layer by
implementing ``neighbours``.
"""

from __future__ import annotations

from collections import defaultdict

from cirrus.types import DocumentMetadata


class DocumentGraph:
    def __init__(self) -> None:
        self._edges: dict[str, set[tuple[str, str]]] = defaultdict(set)

    def rebuild(self, docs: list[DocumentMetadata]) -> None:
        self._edges.clear()
        for d in docs:
            for ref in d.references:
                self._edges[d.document_id].add((ref, "references"))
                self._edges[ref].add((d.document_id, "referenced_by"))
            for old in d.supersedes:
                self._edges[d.document_id].add((old, "supersedes"))
                self._edges[old].add((d.document_id, "superseded_by"))

    def neighbours(self, document_id: str, hops: int = 1) -> list[tuple[str, str]]:
        seen = {document_id}
        frontier = [document_id]
        out: list[tuple[str, str]] = []
        for _ in range(max(1, hops)):
            nxt: list[str] = []
            for node in frontier:
                for target, rel in sorted(self._edges.get(node, ())):
                    if target not in seen:
                        seen.add(target)
                        out.append((target, rel))
                        nxt.append(target)
            frontier = nxt
        return out

    def edge_count(self) -> int:
        return sum(len(v) for v in self._edges.values())
