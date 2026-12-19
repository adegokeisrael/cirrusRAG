"""Evidence intelligence engine.

Builds the evidence-state profile X(e, q, u) = (A, T, I, C, P, R) for each
retrieved item, extracts claims, detects and resolves conflicts, and computes
the provisional suitability score

    S(e, q) = w1*A + w2*T + w3*I + w4*C + w5*K

for *authorised* evidence only. Permission (P) is a hard gate and never part
of the weighted sum. The weights are configuration, not validated constants:
calibrate them on annotated data before relying on them.
"""

from __future__ import annotations

from datetime import date

from cirrus.config import Settings
from cirrus.conflict_resolution.claims import ClaimExtractor
from cirrus.conflict_resolution.detector import ConflictDetector, values_equal
from cirrus.domain import DomainModel, GovernanceRules
from cirrus.indexing.knowledge_base import KnowledgeBase
from cirrus.retrieval.rerank import term_coverage
from cirrus.security.acl import PermissionPolicy
from cirrus.security.injection import PromptInjectionGuard
from cirrus.text import tokenize
from cirrus.types import Claim, Conflict, DocumentMetadata, EvidenceItem, Principal, QueryAnalysis, TemporalStatus

_TEMPORAL_SCORE = {
    TemporalStatus.CURRENT: 1.0,
    TemporalStatus.UNKNOWN: 0.8,
    TemporalStatus.NOT_YET_EFFECTIVE: 0.2,
    TemporalStatus.SUPERSEDED: 0.1,
    TemporalStatus.EXPIRED: 0.1,
}


class EvidenceEngine:
    def __init__(
        self,
        settings: Settings,
        kb: KnowledgeBase,
        domain: DomainModel,
        governance: GovernanceRules,
        policy: PermissionPolicy,
        guard: PromptInjectionGuard,
    ):
        self.settings = settings
        self.kb = kb
        self.domain = domain
        self.gov = governance
        self.policy = policy
        self.guard = guard
        self.extractor = ClaimExtractor(domain)
        m = settings.modules
        self.detector = ConflictDetector(settings.conflicts, use_temporal=m.temporal, use_authority=m.authority)

    # ------------------------------------------------------------------ A
    def authority(self, meta: DocumentMetadata, metric_kinds: set[str]) -> float:
        if not self.settings.modules.authority:
            return 1.0
        base = self.gov.source_types.get(meta.source_type, self.gov.default_authority)
        approval = self.gov.approval_status.get(meta.approval_status, self.gov.approval_status.get("unknown", 0.75))
        score = base * approval
        if meta.verified_source:
            score += self.gov.verified_source_bonus
        for rule in self.gov.precedence_rules:
            kinds = set(rule.get("metric_kinds", []))
            if kinds and not kinds & metric_kinds:
                continue
            if meta.source_system in rule.get("source_systems", []) or meta.source_type in rule.get("source_types", []):
                score += float(rule.get("boost", 0.0))
        return max(0.0, min(1.0, score))

    # ------------------------------------------------------------------ T
    def temporal_status(self, meta: DocumentMetadata, as_of: date) -> TemporalStatus:
        if meta.effective_from and meta.effective_from > as_of:
            return TemporalStatus.NOT_YET_EFFECTIVE
        if meta.effective_until and meta.effective_until < as_of:
            return TemporalStatus.EXPIRED
        for succ_id in meta.superseded_by:
            succ = self.kb.document(succ_id)
            if succ is not None and (succ.effective_from is None or succ.effective_from <= as_of):
                return TemporalStatus.SUPERSEDED
        if not (meta.effective_from or meta.effective_until or meta.supersedes):
            return TemporalStatus.UNKNOWN
        return TemporalStatus.CURRENT

    # ------------------------------------------------------------------ I
    def integrity(self, meta: DocumentMetadata) -> float:
        if not self.settings.modules.integrity:
            return 1.0
        if meta.integrity_status == "failed" or meta.parse_status == "failed":
            return 0.0
        score = 1.0 if meta.integrity_status == "verified" else 0.8
        if meta.parse_status == "partial":
            score *= 0.7
        return score

    # ------------------------------------------------------------------
    def assess(
        self, items: list[EvidenceItem], analysis: QueryAnalysis, principal: Principal
    ) -> tuple[list[EvidenceItem], list[Claim], list[Conflict]]:
        mods = self.settings.modules
        w = self.settings.scoring.weights
        metric_kinds = {self.domain.metrics[m].kind for m in analysis.metrics if m in self.domain.metrics}
        query_terms = list(dict.fromkeys(tokenize(analysis.query)))
        idf = self.kb.lexical.idf
        max_fused = max((it.scores.get("fused", 0.0) for it in items), default=1.0) or 1.0

        for it in items:
            meta = it.chunk.metadata
            p = it.profile
            p.flags, p.exclusion_reasons = [], []
            p.permitted = self.policy.allows(principal, meta)
            if not p.permitted:
                p.excluded = True
                p.exclusion_reasons.append("PERMISSION_DENIED")
                continue
            p.authority = self.authority(meta, metric_kinds)
            status = self.temporal_status(meta, analysis.as_of)
            p.temporal_status = status if mods.temporal else TemporalStatus.UNKNOWN
            p.temporal = _TEMPORAL_SCORE[status] if mods.temporal else 1.0
            p.integrity = self.integrity(meta)
            sub_terms = list(dict.fromkeys(tokenize(it.sub_query or ""))) if it.sub_query else []
            lex = max(term_coverage(query_terms, it.chunk.text, idf), term_coverage(sub_terms, it.chunk.text, idf) if sub_terms else 0.0)
            p.relevance = 0.5 * lex + 0.5 * (it.scores.get("fused", 0.0) / max_fused)

            if mods.injection_guard:
                finding = self.guard.scan(it.chunk.text)
                if finding.detected:
                    p.excluded = True
                    p.integrity = 0.0
                    p.exclusion_reasons.append("PROMPT_INJECTION")
                    p.flags.extend(f"injection:{s}" for s in finding.signals)
            if mods.integrity and p.integrity == 0.0 and "PROMPT_INJECTION" not in p.exclusion_reasons:
                p.excluded = True
                p.exclusion_reasons.append("INTEGRITY_FAILED")
            if mods.temporal and status in (TemporalStatus.SUPERSEDED, TemporalStatus.EXPIRED, TemporalStatus.NOT_YET_EFFECTIVE):
                p.excluded = True
                p.exclusion_reasons.append(f"TEMPORAL_{status.value.upper()}")

        if mods.dedupe:
            self._dedupe(items)

        claims: list[Claim] = []
        for it in items:
            if not it.profile.permitted or "PROMPT_INJECTION" in it.profile.exclusion_reasons:
                it.claims = []
                continue
            it.claims = self.extractor.extract(it)
            claims.extend(it.claims)

        by_id = {it.evidence_id: it for it in items}
        conflicts: list[Conflict] = []
        if mods.conflict:
            eligible = [c for c in claims if "DUPLICATE" not in by_id[c.evidence_id].profile.exclusion_reasons]
            conflicts = self.detector.detect(eligible, by_id)
        self._consistency(items, claims, conflicts)

        for it in items:
            p = it.profile
            if not p.permitted:
                continue
            p.suitability = (
                w.get("authority", 0) * p.authority
                + w.get("temporal", 0) * p.temporal
                + w.get("integrity", 0) * p.integrity
                + w.get("relevance", 0) * p.relevance
                + w.get("consistency", 0) * p.consistency
            )
            if not p.excluded and p.suitability < self.settings.scoring.min_suitability:
                p.excluded = True
                p.exclusion_reasons.append("LOW_SUITABILITY")
        return items, claims, conflicts

    def _dedupe(self, items: list[EvidenceItem]) -> None:
        best: dict[str, EvidenceItem] = {}
        for it in items:
            h = it.chunk.content_hash
            if not h or not it.profile.permitted:
                continue
            cur = best.get(h)
            if cur is None:
                best[h] = it
                continue
            keep, drop = (it, cur) if (it.profile.authority, -it.rank) > (cur.profile.authority, -cur.rank) else (cur, it)
            best[h] = keep
            if it.document_id != cur.document_id or it.evidence_id != cur.evidence_id:
                drop.profile.excluded = True
                if "DUPLICATE" not in drop.profile.exclusion_reasons:
                    drop.profile.exclusion_reasons.append("DUPLICATE")
                drop.profile.flags.append(f"duplicate_of:{keep.evidence_id}")

    def _consistency(self, items: list[EvidenceItem], claims: list[Claim], conflicts: list[Conflict]) -> None:
        tol = self.settings.conflicts.numeric_tolerance
        claim_by_id = {c.claim_id: c for c in claims}
        role: dict[str, float] = {}
        for cf in conflicts:
            for cid in cf.claim_ids:
                c = claim_by_id[cid]
                if cf.status == "resolved" and cf.winner_claim_id:
                    win = claim_by_id[cf.winner_claim_id]
                    score = 1.0 if values_equal(c.value, win.value, tol) else 0.2
                else:
                    score = 0.5
                role[c.evidence_id] = min(role.get(c.evidence_id, 1.0), score)
        by_key: dict[tuple, list[Claim]] = {}
        for c in claims:
            by_key.setdefault(c.key(), []).append(c)
        for it in items:
            if it.evidence_id in role:
                it.profile.consistency = role[it.evidence_id]
                continue
            corroborated = any(
                o.document_id != c.document_id and values_equal(o.value, c.value, tol) for c in it.claims for o in by_key.get(c.key(), [])
            )
            it.profile.consistency = 1.0 if corroborated else 0.8
