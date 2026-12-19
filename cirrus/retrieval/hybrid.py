"""Multi-index retrieval engine: vector, lexical, graph expansion, fusion and
reranking, always under a permission pre-filter."""

from __future__ import annotations

from cirrus.config import Settings
from cirrus.indexing.knowledge_base import KnowledgeBase
from cirrus.retrieval.rerank import Reranker, build_reranker, term_coverage
from cirrus.security.acl import PermissionPolicy
from cirrus.text import tokenize
from cirrus.types import EvidenceItem, Principal, RetrievalPlan


class HybridRetriever:
    def __init__(self, settings: Settings, kb: KnowledgeBase, policy: PermissionPolicy, reranker: Reranker | None = None):
        self.settings = settings
        self.kb = kb
        self.policy = policy
        self.reranker = reranker or build_reranker(settings.reranker, kb.lexical.idf)
        self.calls = 0

    def retrieve(self, query: str, principal: Principal, plan: RetrievalPlan, round_no: int = 0) -> list[EvidenceItem]:
        self.calls += 1
        flt = self.policy.access_filter(principal)
        k = plan.top_k
        n_cand = k * self.settings.retrieval.candidate_multiplier
        rrf_k = self.settings.retrieval.rrf_k

        ranked: dict[str, dict[str, float]] = {}
        by: dict[str, list[str]] = {}
        if "vector" in plan.strategies:
            qv = self.kb.embedder.embed([query])[0]
            for rank, (cid, score) in enumerate(self.kb.vector.search(qv, flt, n_cand)):
                ranked.setdefault(cid, {})["vector"] = score
                ranked[cid]["rrf"] = ranked[cid].get("rrf", 0.0) + 1.0 / (rrf_k + rank + 1)
                by.setdefault(cid, []).append("vector")
        if "lexical" in plan.strategies:
            for rank, (cid, score) in enumerate(self.kb.lexical.search(query, flt, n_cand)):
                ranked.setdefault(cid, {})["lexical"] = score
                ranked[cid]["rrf"] = ranked[cid].get("rrf", 0.0) + 1.0 / (rrf_k + rank + 1)
                by.setdefault(cid, []).append("lexical")

        chunks = {c.chunk_id: c for c in self.kb.hydrate(list(ranked))}
        # Defence in depth: re-check permission on current metadata.
        chunk_ids = [cid for cid in ranked if cid in chunks and self.policy.allows(principal, chunks[cid].metadata)]
        chunk_ids.sort(key=lambda c: -ranked[c]["rrf"])

        if plan.rerank and chunk_ids:
            texts = [f"{chunks[c].metadata.title}. {chunks[c].text}" for c in chunk_ids]
            rr = self.reranker.score(query, texts)
            max_rrf = max(ranked[c]["rrf"] for c in chunk_ids) or 1.0
            for cid, s in zip(chunk_ids, rr, strict=False):
                ranked[cid]["rerank"] = s
                ranked[cid]["fused"] = 0.6 * s + 0.4 * ranked[cid]["rrf"] / max_rrf
            chunk_ids.sort(key=lambda c: -ranked[c]["fused"])
        else:
            max_rrf = max((ranked[c]["rrf"] for c in chunk_ids), default=1.0) or 1.0
            for cid in chunk_ids:
                ranked[cid]["fused"] = ranked[cid]["rrf"] / max_rrf

        chunk_ids = chunk_ids[:k]
        items = [
            EvidenceItem(
                evidence_id=cid,
                chunk=chunks[cid],
                scores=ranked[cid],
                retrieved_by=by.get(cid, []),
                round=round_no,
                sub_query=query,
                rank=i,
            )
            for i, cid in enumerate(chunk_ids)
        ]

        if plan.graph_expansion and items:
            items.extend(self._expand(query, principal, items, round_no))
        return items

    def _expand(self, query: str, principal: Principal, seeds: list[EvidenceItem], round_no: int) -> list[EvidenceItem]:
        """Follow document relationships from the top seeds and add the best
        matching chunk of each related document the principal may see."""
        terms = list(dict.fromkeys(tokenize(query)))
        seen_docs = {s.document_id for s in seeds}
        seen_chunks = {s.evidence_id for s in seeds}
        out: list[EvidenceItem] = []
        for seed in seeds[:3]:
            for doc_id, rel in self.kb.graph.neighbours(seed.document_id, self.settings.retrieval.graph_hops):
                if doc_id in seen_docs:
                    continue
                meta = self.kb.document(doc_id)
                if meta is None or not self.policy.allows(principal, meta):
                    continue
                seen_docs.add(doc_id)
                candidates = [c.model_copy(update={"metadata": meta}) for c in self.kb.store.chunks_for_document(doc_id)]
                if not candidates:
                    continue
                best = max(candidates, key=lambda c: term_coverage(terms, c.text, self.kb.lexical.idf))
                if best.chunk_id in seen_chunks:
                    continue
                cov = term_coverage(terms, best.text, self.kb.lexical.idf)
                out.append(
                    EvidenceItem(
                        evidence_id=best.chunk_id,
                        chunk=best,
                        scores={"graph": cov, "fused": 0.5 * cov, "rrf": 0.0},
                        retrieved_by=[f"graph:{rel}"],
                        round=round_no,
                        sub_query=query,
                        rank=len(seeds) + len(out),
                    )
                )
        return out
