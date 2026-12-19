"""The CIRRUS-RAG orchestrator.

An explicit, inspectable state machine (no hidden framework control flow):

    intake -> understand -> plan -> [retrieve -> assess evidence -> decide]* ->
    generate -> verify -> cite (permission re-check) -> audit

Every module can be switched off through ``settings.modules`` for ablations,
and baselines are just configurations of the same pipeline, so comparisons
share the corpus, index, generator and prompt budget.
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import date
from typing import Any

from cirrus.config import Settings, load_settings
from cirrus.domain import DomainModel, GovernanceRules
from cirrus.evidence.engine import EvidenceEngine
from cirrus.generation.generator import GroundedGenerator
from cirrus.generation.llm import LLMClient, build_llm
from cirrus.generation.verifier import ClaimVerifier
from cirrus.indexing.knowledge_base import KnowledgeBase
from cirrus.ingestion.pipeline import IngestionPipeline
from cirrus.observability import AuditLogger, Span, Tracer, estimate_cost
from cirrus.query_planning.analyser import QueryAnalyser
from cirrus.query_planning.planner import RetrievalPlanner
from cirrus.retrieval.hybrid import HybridRetriever
from cirrus.security.acl import PermissionPolicy
from cirrus.security.injection import PromptInjectionGuard
from cirrus.sufficiency.controller import SufficiencyController
from cirrus.text import estimate_tokens
from cirrus.types import (
    Action,
    CirrusResponse,
    Citation,
    DecisionRecord,
    EvidenceItem,
    Principal,
    Usage,
)

log = logging.getLogger(__name__)

_NO_LLM = object()


class CirrusPipeline:
    def __init__(
        self,
        settings: Settings | None = None,
        kb: KnowledgeBase | None = None,
        *,
        persist: bool = True,
        llm: Any = _NO_LLM,
    ):
        settings = settings or load_settings()
        if not settings.modules.sufficiency and settings.sufficiency.mode == "cirrus":
            settings = settings.with_overrides({"sufficiency": {"mode": "always_answer"}})
        self.settings = settings
        self.kb = kb or KnowledgeBase(settings, persist=persist)
        self.domain = DomainModel.load(settings)
        self.governance = GovernanceRules.load(settings)
        self.policy = PermissionPolicy()
        self.guard = PromptInjectionGuard(settings.modules.injection_guard)
        self.llm: LLMClient | None = build_llm(settings.llm) if llm is _NO_LLM else llm
        self.analyser = QueryAnalyser(self.domain, self.llm, settings.llm.use_for_query_analysis)
        self.planner = RetrievalPlanner(settings)
        self.retriever = HybridRetriever(settings, self.kb, self.policy)
        self.engine = EvidenceEngine(settings, self.kb, self.domain, self.governance, self.policy, self.guard)
        self.controller = SufficiencyController(settings, self.domain, self.kb.lexical.idf)
        self.generator = GroundedGenerator(settings, self.domain, self.llm, self.kb.lexical.idf)
        self.extractive = GroundedGenerator(settings, self.domain, None, self.kb.lexical.idf)
        self.verifier = ClaimVerifier(settings.verification)
        self.tracer = Tracer(settings)
        self.audit = AuditLogger(settings)
        self.ingestion = IngestionPipeline(settings, self.kb)

    def variant(self, overrides: dict[str, Any], name: str | None = None) -> CirrusPipeline:
        """A pipeline with different behaviour sharing the same knowledge base
        (used for baselines and ablations)."""
        s = self.settings.with_overrides(overrides)
        if name:
            s = s.with_overrides({"system_name": name})
        return CirrusPipeline(s, kb=self.kb, llm=self.llm)

    # ------------------------------------------------------------------
    def query(
        self,
        question: str,
        principal: Principal,
        *,
        as_of: date | None = None,
        query_id: str | None = None,
        debug: bool = False,
    ) -> CirrusResponse:
        t0 = time.perf_counter()
        qid = query_id or f"Q_{uuid.uuid4().hex[:12]}"
        spans: list[Span] = []

        with self.tracer.span(spans, "understand"):
            analysis = self.analyser.analyse(question, as_of)
        with self.tracer.span(spans, "plan"):
            plan = self.planner.plan(analysis)

        pool: dict[str, EvidenceItem] = {}
        tried: set[str] = set()
        trace: list[DecisionRecord] = []
        calls = 0
        queries = RetrievalPlanner.initial_queries(analysis, plan)
        items: list[EvidenceItem] = []
        claims, conflicts = [], []
        decision: DecisionRecord | None = None

        for rnd in range(plan.max_rounds):
            with self.tracer.span(spans, "retrieve", round=rnd, queries=len(queries)):
                for q in queries:
                    tried.add(q)
                    calls += 1
                    for it in self.retriever.retrieve(q, principal, plan, rnd):
                        cur = pool.get(it.evidence_id)
                        if cur is None:
                            pool[it.evidence_id] = it
                        else:
                            cur.retrieved_by = list(dict.fromkeys(cur.retrieved_by + it.retrieved_by))
                            if it.scores.get("fused", 0) > cur.scores.get("fused", 0):
                                cur.scores, cur.sub_query = it.scores, it.sub_query
            items = list(pool.values())
            with self.tracer.span(spans, "assess", round=rnd, items=len(items)):
                items, claims, conflicts = self.engine.assess(items, analysis, principal)
            with self.tracer.span(spans, "decide", round=rnd):
                decision = self.controller.decide(analysis, items, claims, conflicts, rnd, plan.max_rounds, tried)
            trace.append(decision)
            if decision.action != Action.RETRIEVE_MORE or not decision.next_queries:
                break
            queries = decision.next_queries

        assert decision is not None
        if decision.action == Action.RETRIEVE_MORE:  # budget exhausted defensively
            decision = decision.model_copy(update={"action": Action.ABSTAIN, "reason_codes": [*decision.reason_codes, "BUDGET_EXHAUSTED"]})

        with self.tracer.span(spans, "generate"):
            gen = self.generator.generate(analysis, decision, items, claims, conflicts)

        verification = None
        if self.settings.modules.verification and gen.action == Action.ANSWER:
            with self.tracer.span(spans, "verify"):
                kept, verification = self.verifier.verify(gen.claims, gen.package, gen.allowed_numbers)
                if not verification.passed and gen.used_llm and self.settings.verification.action_on_failure == "fallback":
                    gen2 = self.extractive.generate(analysis, decision, items, claims, conflicts)
                    gen2.prompt_tokens, gen2.completion_tokens = gen.prompt_tokens, gen.completion_tokens
                    kept, verification = self.verifier.verify(gen2.claims, gen2.package, gen2.allowed_numbers)
                    verification.issues.insert(0, "LLM answer failed verification; deterministic answer used instead.")
                    gen = gen2
                gen.claims = kept
                if kept:
                    gen.answer = " ".join(c.text for c in kept)

        action, answer_mode, reason_codes = gen.action, gen.answer_mode, list(decision.reason_codes)
        answer = gen.answer
        if action == Action.ANSWER and not gen.claims:
            action = Action.ABSTAIN
            reason_codes.append("NO_VERIFIABLE_ANSWER")
            answer = "I could not compose an answer that is supported by the authorised evidence."

        # Final permission gate on everything that leaves the system.
        citations: list[Citation] = []
        seen: set[str] = set()
        max_chars = self.settings.generation.max_snippet_chars
        for c in gen.claims:
            for eid in c.evidence_ids:
                it = gen.package.get(eid)
                if it is None or eid in seen:
                    continue
                if not self.policy.allows(principal, it.chunk.metadata):
                    log.error("SECURITY: blocked citation %s for %s", eid, principal.user_id)
                    continue
                seen.add(eid)
                m = it.chunk.metadata
                citations.append(
                    Citation(
                        evidence_id=eid,
                        document_id=m.document_id,
                        title=m.title,
                        version=m.version,
                        source_system=m.source_system,
                        effective_from=m.effective_from,
                        effective_until=m.effective_until,
                        page=it.chunk.page,
                        section=it.chunk.section,
                        snippet=it.chunk.text[:max_chars],
                    )
                )

        latency = (time.perf_counter() - t0) * 1000
        evidence_tokens = sum(estimate_tokens(it.chunk.text) for it in gen.package.values())
        usage = Usage(
            retrieval_rounds=len(trace),
            retrieval_calls=calls,
            retrieved_items=len(pool),
            evidence_tokens=evidence_tokens,
            prompt_tokens=gen.prompt_tokens,
            completion_tokens=gen.completion_tokens,
            estimated_cost=estimate_cost(self.settings, gen.prompt_tokens, gen.completion_tokens),
            latency_ms=round(latency, 2),
        )
        package_docs = {it.document_id for it in gen.package.values()}
        response = CirrusResponse(
            query_id=qid,
            query=question,
            decision=action,
            answer_mode=answer_mode,
            answer=answer,
            claims=gen.claims,
            citations=citations,
            disclosures=gen.disclosures,
            reason_codes=reason_codes,
            coverage=decision.coverage,
            missing=gen.missing,
            conflicts=[cf for cf in conflicts if any(cid.split("::")[0] in package_docs for cid in cf.claim_ids)]
            if action == Action.ANSWER
            else [],
            clarification_options=decision.clarification_options,
            verification=verification or gen_report_default(),
            decision_trace=trace,
            usage=usage,
            system=self.settings.system_name,
        )
        if debug:
            ordered = sorted(pool.values(), key=lambda it: (it.round, it.rank))
            response.debug = {
                "analysis": analysis.model_dump(mode="json"),
                "plan": plan.model_dump(mode="json"),
                "retrieved_documents": list(dict.fromkeys(it.document_id for it in ordered)),
                "package_documents": [it.document_id for it in gen.package.values()],
                "excluded": {it.evidence_id: it.profile.exclusion_reasons for it in items if it.profile.excluded},
                "profiles": {it.evidence_id: it.profile.model_dump(mode="json") for it in items},
                "claims": [c.model_dump(mode="json") for c in claims],
                "conflicts_all": [c.model_dump(mode="json") for c in conflicts],
                "spans": [{"name": s.name, "ms": round(s.ms, 2), **s.attributes} for s in spans],
            }

        self.audit.record(
            {
                "query_id": qid,
                "timestamp": response.created_at,
                "system": self.settings.system_name,
                "principal": principal.user_id,
                "tenant": principal.tenant_id,
                "query": question,
                "decision": action.value,
                "answer_mode": answer_mode,
                "reason_codes": reason_codes,
                "coverage": decision.coverage,
                "decision_path": [{"round": d.round, "action": d.action.value, "reasons": d.reason_codes} for d in trace],
                "evidence": [{"evidence_id": c.evidence_id, "document_id": c.document_id, "version": c.version} for c in citations],
                "conflicts": [{"id": c.conflict_id, "status": c.status, "rule": c.resolution_rule} for c in response.conflicts],
                "verification_passed": response.verification.passed,
                "model": self.llm.model if self.llm else "extractive",
                "embedder": self.kb.embedder.name,
                "config": {"modules": self.settings.modules.model_dump(), "sufficiency_mode": self.settings.sufficiency.mode},
                "usage": usage.model_dump(),
                "spans": [{"name": s.name, "ms": round(s.ms, 2)} for s in spans],
            }
        )
        return response


def gen_report_default():
    from cirrus.types import VerificationReport

    return VerificationReport()
