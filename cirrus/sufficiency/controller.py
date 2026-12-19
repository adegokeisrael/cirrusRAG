"""Evidence sufficiency controller.

Estimates coverage of the required information slots G(q),

    Coverage(q) = supported required elements / total required elements,

and selects the next action from {ANSWER, RETRIEVE_MORE, CLARIFY, ABSTAIN}.
It deliberately does *not* equate high similarity with sufficiency: a slot is
supported only by authorised, non-excluded evidence that carries a matching
claim (metric slots) or covers the slot's key terms (open slots), and its
strength depends on source authority and unresolved conflicts.

The policy is rule-based and transparent so it can be audited and calibrated.
Every decision carries machine-readable reason codes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cirrus.config import Settings
from cirrus.conflict_resolution.detector import distinct_values
from cirrus.domain import DomainModel
from cirrus.query_planning.planner import RetrievalPlanner
from cirrus.retrieval.rerank import IdfFn, term_coverage
from cirrus.text import tokenize
from cirrus.types import (
    Action,
    Claim,
    Conflict,
    DecisionRecord,
    EvidenceItem,
    QueryAnalysis,
    Slot,
    SlotStatus,
)


@dataclass
class SlotAssessment:
    status: list[SlotStatus]
    reasons: list[str] = field(default_factory=list)
    clarification: list[str] = field(default_factory=list)


def claim_matches_slot(c: Claim, slot: Slot) -> bool:
    if c.metric != slot.metric:
        return False
    if slot.subject and (c.subject or "") != slot.subject:
        return False
    if slot.period and c.period and str(c.period) != str(slot.period):
        return False
    for dim, val in slot.scopes.items():
        if dim in c.scopes and c.scopes[dim] != val:
            return False
    return True


class SufficiencyController:
    def __init__(self, settings: Settings, domain: DomainModel, idf: IdfFn | None = None):
        self.settings = settings
        self.cfg = settings.sufficiency
        self.domain = domain
        self.idf = idf

    # ------------------------------------------------------------------
    def assess_slots(
        self, analysis: QueryAnalysis, items: list[EvidenceItem], claims: list[Claim], conflicts: list[Conflict]
    ) -> SlotAssessment:
        by_id = {it.evidence_id: it for it in items}
        conflict_of_claim = {cid: cf for cf in conflicts for cid in cf.claim_ids}
        statuses: list[SlotStatus] = []
        reasons: list[str] = []
        clarification: list[str] = []
        tol = self.settings.conflicts.numeric_tolerance

        for slot in analysis.slots:
            if slot.metric:
                st, slot_reasons, options = self._metric_slot(slot, claims, by_id, conflict_of_claim, tol)
            else:
                st, slot_reasons, options = self._open_slot(slot, items)
            statuses.append(st)
            reasons += [r for r in slot_reasons if r not in reasons]
            clarification += [o for o in options if o not in clarification]
        return SlotAssessment(statuses, reasons, clarification)

    def _metric_slot(self, slot, claims, by_id, conflict_of_claim, tol):
        reasons: list[str] = []
        matching = [c for c in claims if claim_matches_slot(c, slot)]
        usable = [c for c in matching if not by_id[c.evidence_id].profile.excluded]
        if not usable:
            excluded_reasons = {r for c in matching for r in by_id[c.evidence_id].profile.exclusion_reasons}
            reasons += [f"RELEVANT_EVIDENCE_{r}" for r in sorted(excluded_reasons)]
            reasons.append("MISSING_REQUIRED_EVIDENCE")
            return (
                SlotStatus(slot_id=slot.slot_id, supported=False, strength="none", note=f"no usable evidence for {slot.description}"),
                reasons,
                [],
            )

        # Scope ambiguity: the question does not fix a scope dimension on which
        # the evidence gives different values -> ask rather than guess.
        options: list[str] = []
        for dim in self.domain.scopes:
            if dim in slot.scopes:
                continue
            scoped = [c for c in usable if dim in c.scopes]
            vals = {c.scopes[dim] for c in scoped}
            if len(vals) > 1 and len(distinct_values([c.value for c in scoped], tol)) > 1:
                options += sorted(vals)
        if options:
            reasons.append("AMBIGUOUS_SCOPE")
            return SlotStatus(slot_id=slot.slot_id, supported=False, strength="none", note="ambiguous scope"), reasons, options

        # Conflicts touching this slot.
        cfs = {
            conflict_of_claim[c.claim_id].conflict_id: conflict_of_claim[c.claim_id] for c in matching if c.claim_id in conflict_of_claim
        }
        unresolved = [cf for cf in cfs.values() if cf.status == "unresolved"]
        if unresolved:
            reasons.append("UNRESOLVED_SOURCE_CONFLICT")
            ev = sorted({c.evidence_id for c in usable})
            return (
                SlotStatus(
                    slot_id=slot.slot_id,
                    supported=False,
                    strength="contested",
                    conflict_id=unresolved[0].conflict_id,
                    evidence_ids=ev,
                    note="sources disagree",
                ),
                reasons,
                [],
            )
        chosen: Claim | None = None
        conflict_id = None
        for cf in cfs.values():
            win = next((c for c in usable if c.claim_id == cf.winner_claim_id), None)
            if win is not None:
                chosen, conflict_id = win, cf.conflict_id
                break
        if chosen is None:
            chosen = max(usable, key=lambda c: (by_id[c.evidence_id].profile.suitability, -by_id[c.evidence_id].rank))
        authority = by_id[chosen.evidence_id].profile.authority
        strength = "strong" if authority >= self.cfg.min_authority else "weak"
        if strength == "weak":
            reasons.append("LOW_AUTHORITY_EVIDENCE")
        support = sorted({c.evidence_id for c in usable if c.value == chosen.value})
        return (
            SlotStatus(
                slot_id=slot.slot_id,
                supported=True,
                strength=strength,
                claim_id=chosen.claim_id,
                evidence_ids=support,
                conflict_id=conflict_id,
            ),
            reasons,
            [],
        )

    def _open_slot(self, slot: Slot, items: list[EvidenceItem]):
        terms = list(dict.fromkeys(tokenize(slot.sub_query)))
        scored = sorted(
            ((term_coverage(terms, f"{it.chunk.section or ''} {it.chunk.text}", self.idf), it) for it in items if it.profile.permitted),
            key=lambda x: -x[0],
        )
        usable = [(s, it) for s, it in scored if not it.profile.excluded and s >= self.cfg.min_relevance]
        if not usable:
            relevant_excluded = [it for s, it in scored if it.profile.excluded and s >= self.cfg.min_relevance]
            reasons = sorted({f"RELEVANT_EVIDENCE_{r}" for it in relevant_excluded for r in it.profile.exclusion_reasons})
            reasons.append("MISSING_REQUIRED_EVIDENCE")
            return (
                SlotStatus(slot_id=slot.slot_id, supported=False, strength="none", note=f"no relevant evidence for '{slot.description}'"),
                reasons,
                [],
            )
        top_score, top = usable[0]
        strength = "strong" if top.profile.authority >= self.cfg.min_authority else "weak"
        reasons = ["LOW_AUTHORITY_EVIDENCE"] if strength == "weak" else []
        ev = [it.evidence_id for s, it in usable[:3] if s >= top_score * 0.8]
        return SlotStatus(slot_id=slot.slot_id, supported=True, strength=strength, evidence_ids=ev), reasons, []

    # ------------------------------------------------------------------
    def decide(
        self,
        analysis: QueryAnalysis,
        items: list[EvidenceItem],
        claims: list[Claim],
        conflicts: list[Conflict],
        round_no: int,
        max_rounds: int,
        tried: set[str],
    ) -> DecisionRecord:
        budget = max(0, max_rounds - round_no - 1)
        assessment = self.assess_slots(analysis, items, claims, conflicts)
        st = assessment.status
        total = max(1, len(st))
        supported = [s for s in st if s.supported]
        coverage = len(supported) / total
        unresolved_ids = sorted({s.conflict_id for s in st if s.strength == "contested" and s.conflict_id})
        base = dict(
            round=round_no,
            coverage=round(coverage, 4),
            slot_status=st,
            unresolved_conflicts=unresolved_ids,
            retrieval_budget_remaining=budget,
        )

        mode = self.cfg.mode
        if mode == "always_answer":
            return DecisionRecord(action=Action.ANSWER, reason_codes=["SUFFICIENCY_DISABLED"], **base)
        if mode == "naive_iterative":
            followups = RetrievalPlanner.followup_queries(analysis.slots, st, tried, []) if coverage < 1 else []
            if followups and budget > 0:
                return DecisionRecord(
                    action=Action.RETRIEVE_MORE, reason_codes=["MISSING_REQUIRED_EVIDENCE"], next_queries=followups, **base
                )
            return DecisionRecord(action=Action.ANSWER, reason_codes=["ITERATION_COMPLETE"], **base)

        # ---- CIRRUS policy -------------------------------------------------
        if analysis.ambiguous:
            return DecisionRecord(action=Action.CLARIFY, reason_codes=list(analysis.ambiguity_reasons), **base)
        if "AMBIGUOUS_SCOPE" in assessment.reasons:
            return DecisionRecord(
                action=Action.CLARIFY, reason_codes=["AMBIGUOUS_SCOPE"], clarification_options=assessment.clarification, **base
            )

        all_strong = all(s.supported and s.strength == "strong" for s in st)
        if all_strong:
            return DecisionRecord(action=Action.ANSWER, answer_mode="complete", reason_codes=["SUFFICIENT_EVIDENCE"], **base)

        conflict_subjects: list[str] = []
        followups = RetrievalPlanner.followup_queries(analysis.slots, st, tried, conflict_subjects)
        reasons = [r for r in assessment.reasons if r != "AMBIGUOUS_SCOPE"]
        if followups and budget > 0:
            return DecisionRecord(action=Action.RETRIEVE_MORE, reason_codes=reasons or ["WEAK_EVIDENCE"], next_queries=followups, **base)

        if unresolved_ids and self.cfg.on_unresolved_conflict == "abstain":
            return DecisionRecord(action=Action.ABSTAIN, reason_codes=[*reasons, "BUDGET_EXHAUSTED"], **base)
        disclosed = len([s for s in st if s.supported or s.strength == "contested"]) / total
        if disclosed >= self.cfg.partial_threshold and disclosed > 0:
            return DecisionRecord(action=Action.ANSWER, answer_mode="partial", reason_codes=[*reasons, "QUALIFIED_ANSWER"], **base)
        if not any(it.profile.permitted for it in items):
            reasons = ["NO_AUTHORISED_EVIDENCE", *reasons]
        return DecisionRecord(action=Action.ABSTAIN, reason_codes=[*reasons, "INSUFFICIENT_EVIDENCE"], **base)
