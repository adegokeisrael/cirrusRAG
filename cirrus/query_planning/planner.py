"""Adaptive retrieval controller: chooses strategies and a retrieval budget
from query requirements, and generates targeted queries for later rounds."""

from __future__ import annotations

from cirrus.config import Settings
from cirrus.types import Intent, QueryAnalysis, RetrievalPlan, Slot, SlotStatus


class RetrievalPlanner:
    def __init__(self, settings: Settings):
        self.settings = settings

    def plan(self, analysis: QueryAnalysis) -> RetrievalPlan:
        r = self.settings.retrieval
        if not self.settings.modules.adaptive:
            return RetrievalPlan(
                strategies=list(r.strategies),
                top_k=r.top_k,
                max_rounds=1,
                rerank=r.rerank,
                graph_expansion=r.graph_expansion,
                temporal_focus=False,
                decompose=False,
                reasons=["FIXED_STRATEGY"],
            )
        reasons: list[str] = []
        strategies = ["vector", "lexical"]
        graph = False
        decompose = len(analysis.slots) > 1
        top_k = r.top_k
        max_rounds = max(1, r.max_rounds)
        if analysis.intent == Intent.MULTI_HOP:
            graph = r.graph_expansion
            reasons.append("MULTI_HOP: decomposition and graph expansion")
        if analysis.intent == Intent.AGGREGATION:
            top_k = r.top_k + len(analysis.slots)
            reasons.append(f"AGGREGATION: {len(analysis.slots)} required slots, widened top_k")
        temporal = analysis.intent == Intent.POLICY or any(
            k in analysis.query.lower() for k in ("as of", "current", "latest", "now", "previous", "old")
        )
        if temporal:
            reasons.append("TEMPORAL_FOCUS: version and effective-date handling")
        if not decompose and analysis.intent in (Intent.FACTUAL, Intent.POLICY):
            max_rounds = min(max_rounds, 2)
            reasons.append("SIMPLE: hybrid retrieval with rerank, one retry allowed")
        return RetrievalPlan(
            strategies=strategies,
            top_k=top_k,
            max_rounds=max_rounds,
            rerank=True,
            graph_expansion=graph,
            temporal_focus=temporal,
            decompose=decompose,
            reasons=reasons,
        )

    @staticmethod
    def initial_queries(analysis: QueryAnalysis, plan: RetrievalPlan) -> list[str]:
        queries = [analysis.query]
        if plan.decompose and analysis.intent == Intent.MULTI_HOP:
            queries += [s.sub_query for s in analysis.slots if s.sub_query not in queries]
        return queries

    @staticmethod
    def followup_queries(slots: list[Slot], status: list[SlotStatus], tried: set[str], conflict_subjects: list[str]) -> list[str]:
        """Targeted queries for unsupported slots and unresolved conflicts that
        have not been tried yet (expected retrieval benefit > 0)."""
        by_id = {s.slot_id: s for s in slots}
        out: list[str] = []
        for st in status:
            slot = by_id.get(st.slot_id)
            if slot is None or (st.supported and st.strength == "strong" and not st.conflict_id):
                continue
            candidates = [slot.sub_query]
            if st.conflict_id:
                candidates.append(f"{slot.sub_query} approved official report")
            elif st.strength == "weak":
                candidates.append(f"{slot.sub_query} approved official")
            for q in candidates:
                if q not in tried and q not in out:
                    out.append(q)
                    break
        for subj in conflict_subjects:
            q = f"{subj} approved official report"
            if q not in tried and q not in out:
                out.append(q)
        return out
