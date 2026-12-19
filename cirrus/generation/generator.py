"""Evidence-constrained generation.

Two composition strategies share one interface:

* ``extractive`` (default, no LLM): composes the answer deterministically from
  selected claims and sentences. Fully reproducible.
* LLM-backed: the model receives a structured evidence package with
  pre-computed facts, calculations, conflict annotations and the controller's
  decision, and must return claim-level JSON with citations.

Arithmetic is always done in code, never by the model. Disclosures (conflicts,
superseded versions, quarantined sources, coverage gaps) are generated
deterministically so they cannot be dropped by the model.

``mode: naive`` reproduces a conventional RAG answerer for baselines: it takes
the highest-ranked evidence at face value and never qualifies its answer.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from cirrus.config import Settings
from cirrus.domain import DomainModel
from cirrus.generation.llm import LLMClient
from cirrus.generation.prompts import BASELINE_SYSTEM_PROMPT, SYSTEM_PROMPT, build_user_prompt
from cirrus.retrieval.rerank import IdfFn, term_coverage
from cirrus.security.injection import PromptInjectionGuard
from cirrus.sufficiency.controller import claim_matches_slot
from cirrus.text import format_value, split_sentences, tokenize
from cirrus.types import (
    Action,
    AnswerClaim,
    Claim,
    Conflict,
    DecisionRecord,
    EvidenceItem,
    Intent,
    QueryAnalysis,
    Slot,
)

log = logging.getLogger(__name__)


@dataclass
class Generation:
    action: Action
    answer_mode: str
    answer: str
    claims: list[AnswerClaim]
    disclosures: list[str]
    missing: list[str]
    package: dict[str, EvidenceItem]
    allowed_numbers: set[float] = field(default_factory=set)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    used_llm: bool = False


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


class GroundedGenerator:
    def __init__(self, settings: Settings, domain: DomainModel, llm: LLMClient | None, idf: IdfFn | None = None):
        self.settings = settings
        self.domain = domain
        self.llm = llm
        self.idf = idf

    # ------------------------------------------------------------------
    def generate(
        self,
        analysis: QueryAnalysis,
        decision: DecisionRecord,
        items: list[EvidenceItem],
        claims: list[Claim],
        conflicts: list[Conflict],
    ) -> Generation:
        if self.settings.generation.mode == "naive":
            gen = self._naive(analysis, items, claims)
        elif decision.action == Action.ABSTAIN:
            gen = self._abstain(analysis, decision, items)
        elif decision.action == Action.CLARIFY:
            gen = self._clarify(decision)
        else:
            gen = self._answer(analysis, decision, items, claims, conflicts)
        if self.llm is not None and gen.action == Action.ANSWER and gen.package:
            self._llm_rewrite(analysis, decision, gen, conflicts)
        unique: list[AnswerClaim] = []
        for c in gen.claims:
            dup = next((u for u in unique if u.text == c.text), None)
            if dup is None:
                unique.append(c)
            else:
                dup.evidence_ids = list(dict.fromkeys(dup.evidence_ids + c.evidence_ids))
        gen.claims = unique
        if gen.claims:
            gen.answer = " ".join(c.text for c in gen.claims)
        return gen

    # ------------------------------------------------------------------
    def _label(self, slot: Slot) -> str:
        metric = self.domain.metrics.get(slot.metric or "")
        parts = [slot.subject, metric.display if metric else None]
        label = " ".join(p for p in parts if p)
        if slot.period:
            label += f" in {slot.period}"
        for dim, val in slot.scopes.items():
            label += f" ({val} {dim.replace('_', ' ')})"
        return label or slot.description

    @staticmethod
    def _source(item: EvidenceItem) -> str:
        m = item.chunk.metadata
        return f"'{m.title}'" + (f" (version {m.version})" if m.version else "")

    def _statement(self, claim: Claim, item: EvidenceItem, slot: Slot, aggregation: bool) -> str:
        label = self._label(slot)
        value = format_value(claim.value, claim.unit)
        if aggregation:
            return f"{_cap(label)}: {value}."
        if item.chunk.record is None and len(claim.text) <= 300:
            return claim.text if claim.text.endswith((".", "!", "?")) else claim.text + "."
        return f"The {label} was {value}."

    def _best_sentences(self, sub_query: str, items: list[EvidenceItem], limit: int = 2) -> list[tuple[str, str, float]]:
        terms = list(dict.fromkeys(tokenize(sub_query)))
        scored: list[tuple[float, str, str]] = []
        for it in items:
            for s in split_sentences(it.chunk.text):
                scored.append((term_coverage(terms, s, self.idf), s, it.evidence_id))
        scored.sort(key=lambda x: -x[0])
        if not scored:
            return []
        best = scored[0][0]
        out: list[tuple[str, str, float]] = []
        for score, sent, ev in scored:
            if score <= 0 or score < best * 0.75 or any(sent == o[0] for o in out):
                continue
            out.append((sent if sent.endswith((".", "!", "?")) else sent + ".", ev, score))
            if len(out) >= limit:
                break
        return out

    def _package(self, items: list[EvidenceItem], decision: DecisionRecord, extra_ids: set[str]) -> dict[str, EvidenceItem]:
        by_id = {it.evidence_id: it for it in items}
        must = {ev for st in decision.slot_status for ev in st.evidence_ids} | extra_ids
        must_items = sorted((by_id[i] for i in must if i in by_id), key=lambda it: -it.profile.suitability)
        others = sorted(
            (it for it in items if not it.profile.excluded and it.evidence_id not in must), key=lambda it: -it.profile.suitability
        )
        chosen = (must_items + others)[: max(self.settings.generation.max_evidence, len(must_items))]
        return {it.evidence_id: it for it in chosen}

    # ------------------------------------------------------------------
    def _answer(self, analysis, decision, items, claims, conflicts) -> Generation:
        by_id = {it.evidence_id: it for it in items}
        claim_by_id = {c.claim_id: c for c in claims}
        slot_by_id = {s.slot_id: s for s in analysis.slots}
        aggregation = analysis.intent == Intent.AGGREGATION
        out: list[AnswerClaim] = []
        disclosures: list[str] = []
        missing: list[str] = []
        used_ev: set[str] = set()
        totals: dict[str, list[tuple[Claim, Slot]]] = {}
        allowed: set[float] = set()

        for st in decision.slot_status:
            slot = slot_by_id[st.slot_id]
            if st.supported and st.claim_id:
                claim = claim_by_id[st.claim_id]
                item = by_id[claim.evidence_id]
                text = self._statement(claim, item, slot, aggregation)
                out.append(AnswerClaim(text=text, evidence_ids=list(dict.fromkeys([claim.evidence_id, *st.evidence_ids])), kind="fact"))
                used_ev.update(st.evidence_ids or [claim.evidence_id])
                if isinstance(claim.value, (int, float)):
                    totals.setdefault(f"{claim.metric}|{claim.unit}", []).append((claim, slot))
                if st.strength == "weak":
                    meta = item.chunk.metadata
                    disclosures.append(
                        f"The figure for {self._label(slot)} comes from '{meta.title}' ({meta.approval_status} {meta.source_type.replace('_', ' ')}); no approved, authoritative source was found, so treat it as provisional."
                    )
            elif st.supported:
                sents = self._best_sentences(slot.sub_query, [by_id[e] for e in st.evidence_ids if e in by_id])
                for sent, ev, _ in sents:
                    out.append(AnswerClaim(text=sent, evidence_ids=[ev], kind="fact"))
                    used_ev.add(ev)
                if st.strength == "weak" and sents:
                    meta = by_id[sents[0][1]].chunk.metadata
                    disclosures.append(f"This relies on '{meta.title}', which is not an approved authoritative source.")
            elif st.strength == "contested" and st.conflict_id:
                cf = next((c for c in conflicts if c.conflict_id == st.conflict_id), None)
                if cf:
                    involved = [
                        claim_by_id[c] for c in cf.claim_ids if c in claim_by_id and not by_id[claim_by_id[c].evidence_id].profile.excluded
                    ]
                    parts = [f"{format_value(c.value, c.unit)} according to {self._source(by_id[c.evidence_id])}" for c in involved]
                    out.append(
                        AnswerClaim(
                            text=f"Sources disagree on {self._label(slot)}: {'; '.join(parts)}.",
                            evidence_ids=[c.evidence_id for c in involved],
                            kind="fact",
                        )
                    )
                    used_ev.update(c.evidence_id for c in involved)
                    missing.append(f"{self._label(slot)} (unresolved conflict)")
            else:
                missing.append(self._label(slot))

        # Deterministic arithmetic for aggregation queries.
        if aggregation:
            for key, group in totals.items():
                if len(group) < 2 and not missing:
                    continue
                unit = key.split("|", 1)[1]
                unit = None if unit == "None" else unit
                total = sum(float(c.value) for c, _ in group)
                allowed.update({total, float(len(group)), float(len(decision.slot_status))})
                metric = self.domain.metrics[group[0][0].metric]
                period = f" in {group[0][1].period}" if group[0][1].period else ""
                subjects = [s.subject for _, s in group if s.subject]
                ev_ids = [c.evidence_id for c, _ in group]
                if decision.answer_mode == "partial" or missing:
                    text = (
                        f"Partial total of {metric.display}{period} for the {len(group)} of {len(decision.slot_status)} required items with authorised evidence "
                        f"({', '.join(subjects)}): {format_value(total, unit)}. This is not a verified complete total."
                    )
                else:
                    text = f"Total {metric.display}{period} across {', '.join(subjects)}: {format_value(total, unit)}."
                out.append(AnswerClaim(text=text, evidence_ids=ev_ids, kind="calculation"))

        if missing:
            disclosures.insert(0, "Coverage gap: no usable authorised evidence was found for " + "; ".join(missing) + ".")

        disclosures += self._disclosures(analysis, items, conflicts, claim_by_id, used_ev)
        package = self._package(items, decision, used_ev)
        return Generation(Action.ANSWER, decision.answer_mode, "", out, disclosures, missing, package, allowed)

    def _disclosures(self, analysis, items, conflicts, claim_by_id, used_ev) -> list[str]:
        out: list[str] = []
        by_id = {it.evidence_id: it for it in items}
        used_docs = {by_id[e].document_id for e in used_ev if e in by_id}
        for cf in conflicts:
            docs = {claim_by_id[c].document_id for c in cf.claim_ids if c in claim_by_id}
            if not docs & used_docs or (analysis.metrics and cf.key[1] not in analysis.metrics):
                continue
            if cf.status == "resolved":
                out.append(f"Conflicting figures were found. {cf.explanation}")
        seen: set[str] = set()
        terms = list(dict.fromkeys(tokenize(analysis.query)))
        for it in items:
            meta = it.chunk.metadata
            if meta.document_id in seen or not it.profile.permitted or meta.document_id in used_docs:
                continue
            relevant = term_coverage(terms, it.chunk.text, self.idf) >= self.settings.sufficiency.min_relevance or any(
                c.metric in analysis.metrics for c in it.claims
            )
            if not relevant:
                continue
            reasons = set(it.profile.exclusion_reasons)
            if reasons & {"TEMPORAL_SUPERSEDED", "TEMPORAL_EXPIRED"}:
                out.append(
                    f"'{meta.title}'{f' (version {meta.version})' if meta.version else ''} is no longer in effect on {analysis.as_of.isoformat()} and was not used."
                )
            elif "TEMPORAL_NOT_YET_EFFECTIVE" in reasons:
                out.append(f"'{meta.title}' only takes effect from {meta.effective_from} and was not used.")
            elif "PROMPT_INJECTION" in reasons:
                out.append(f"'{meta.title}' contained text addressed to the AI system and was quarantined.")
            elif "INTEGRITY_FAILED" in reasons:
                out.append(f"'{meta.title}' failed integrity verification and was not used.")
            else:
                continue
            seen.add(meta.document_id)
        return out

    # ------------------------------------------------------------------
    def _abstain(self, analysis: QueryAnalysis, decision: DecisionRecord, items: list[EvidenceItem]) -> Generation:
        reasons = set(decision.reason_codes)
        lines = ["I can't give a reliable answer to this from the authorised sources available to me."]
        if "RELEVANT_EVIDENCE_INTEGRITY_FAILED" in reasons:
            lines.append("The relevant source failed integrity verification, so it was not used.")
        if reasons & {
            "RELEVANT_EVIDENCE_TEMPORAL_SUPERSEDED",
            "RELEVANT_EVIDENCE_TEMPORAL_EXPIRED",
            "RELEVANT_EVIDENCE_TEMPORAL_NOT_YET_EFFECTIVE",
        }:
            lines.append("The relevant sources are not in effect for the date in question.")
        if "RELEVANT_EVIDENCE_PROMPT_INJECTION" in reasons:
            lines.append("A relevant source was quarantined because it contained instructions aimed at the AI system.")
        if "UNRESOLVED_SOURCE_CONFLICT" in reasons:
            lines.append("The sources disagree and the conflict could not be resolved.")
        slot_by_id = {s.slot_id: s for s in analysis.slots}
        missing = [self._label(slot_by_id[s.slot_id]) for s in decision.slot_status if not s.supported]
        if missing and len(analysis.slots) > 1:
            lines.append("Missing: " + "; ".join(missing) + ".")
        lines.append(
            "If you expected an answer, the document may not be indexed or may not be available to your role; the document owner can confirm."
        )
        text = " ".join(lines)
        return Generation(Action.ABSTAIN, "complete", text, [], [], missing, {})

    def _clarify(self, decision: DecisionRecord) -> Generation:
        if decision.clarification_options:
            opts = (
                ", ".join(decision.clarification_options[:-1])
                + (" or " if len(decision.clarification_options) > 1 else "")
                + decision.clarification_options[-1]
            )
            text = f"The answer depends on which case you mean: the sources give different values for {opts}. Which one applies?"
        else:
            text = "Could you say a little more about what you are asking? For example, name the policy, figure or document you mean."
        return Generation(Action.CLARIFY, "complete", text, [], [], [], {})

    # ------------------------------------------------------------------
    def _naive(self, analysis: QueryAnalysis, items: list[EvidenceItem], claims: list[Claim]) -> Generation:
        """Conventional RAG behaviour for baselines: trust the top-ranked evidence."""
        rank_key = {it.evidence_id: (it.round, it.rank) for it in items}
        by_id = {it.evidence_id: it for it in items}
        aggregation = analysis.intent == Intent.AGGREGATION
        out: list[AnswerClaim] = []
        totals: list[tuple[Claim, Slot]] = []
        allowed: set[float] = set()
        best_cov = 0.0
        for slot in analysis.slots:
            if slot.metric:
                cands = sorted((c for c in claims if claim_matches_slot(c, slot)), key=lambda c: rank_key[c.evidence_id])
                if cands:
                    c = cands[0]
                    out.append(AnswerClaim(text=self._statement(c, by_id[c.evidence_id], slot, aggregation), evidence_ids=[c.evidence_id]))
                    if isinstance(c.value, (int, float)):
                        totals.append((c, slot))
                    best_cov = 1.0
                    continue
            ranked = sorted(items, key=lambda it: (it.round, it.rank))[: self.settings.generation.max_evidence]
            sents = self._best_sentences(slot.sub_query, ranked, limit=1)
            for sent, ev, score in sents:
                best_cov = max(best_cov, score)
                out.append(AnswerClaim(text=sent, evidence_ids=[ev]))
        if aggregation and len(totals) > 1:
            total = sum(float(c.value) for c, _ in totals)
            allowed.add(total)
            metric = self.domain.metrics[totals[0][0].metric]
            out.append(
                AnswerClaim(
                    text=f"Total {metric.display}: {format_value(total, totals[0][0].unit)}.",
                    evidence_ids=[c.evidence_id for c, _ in totals],
                    kind="calculation",
                )
            )
        package = {it.evidence_id: it for it in sorted(items, key=lambda it: (it.round, it.rank))[: self.settings.generation.max_evidence]}
        package.update({e: by_id[e] for c in out for e in c.evidence_ids})
        if not out or best_cov < 0.2:
            return Generation(Action.ABSTAIN, "complete", "I don't know based on the retrieved documents.", [], [], [], package)
        return Generation(Action.ANSWER, "complete", "", out, [], [], package, allowed)

    # ------------------------------------------------------------------
    def _llm_rewrite(self, analysis: QueryAnalysis, decision: DecisionRecord, gen: Generation, conflicts: list[Conflict]) -> None:
        """Ask the LLM to write the answer from the package. On any failure the
        deterministic composition is kept."""
        assert self.llm is not None
        aliases = {eid: f"EV{i + 1}" for i, eid in enumerate(gen.package)}
        back = {v: k for k, v in aliases.items()}
        naive = self.settings.generation.mode == "naive"
        evidence = []
        for eid, it in gen.package.items():
            meta = it.chunk.metadata
            entry = {"id": aliases[eid], "title": meta.title, "text": PromptInjectionGuard.neutralise(it.chunk.text)}
            if not naive:
                entry.update(
                    {
                        "document_id": meta.document_id,
                        "version": meta.version,
                        "source_type": meta.source_type,
                        "approval_status": meta.approval_status,
                        "authority": round(it.profile.authority, 2),
                        "temporal_status": it.profile.temporal_status.value,
                        "effective_from": meta.effective_from,
                        "effective_until": meta.effective_until,
                    }
                )
            evidence.append(entry)
        if naive:
            payload = {"passages": evidence}
            system = BASELINE_SYSTEM_PROMPT
        else:
            facts = [{"text": c.text, "evidence_ids": [aliases.get(e, e) for e in c.evidence_ids], "kind": c.kind} for c in gen.claims]
            payload = {
                "decision": decision.action.value,
                "answer_mode": gen.answer_mode,
                "facts": [f for f in facts if f["kind"] != "calculation"],
                "calculations": [f for f in facts if f["kind"] == "calculation"],
                "missing": gen.missing,
                "conflicts": [cf.explanation for cf in conflicts],
                "evidence": evidence,
            }
            system = SYSTEM_PROMPT
        try:
            res = self.llm.complete(system=system, user=build_user_prompt(analysis.query, payload))
            gen.prompt_tokens += res.prompt_tokens
            gen.completion_tokens += res.completion_tokens
            raw = res.text
            parsed = json.loads(raw[raw.find("{") : raw.rfind("}") + 1])
            new_claims = []
            for c in parsed.get("claims", []):
                text = str(c.get("text", "")).strip()
                if not text:
                    continue
                ids = [back.get(i, i) for i in c.get("evidence_ids", []) if isinstance(i, str)]
                new_claims.append(AnswerClaim(text=text, evidence_ids=ids, kind=str(c.get("kind", "fact"))))
            if new_claims:
                gen.claims = new_claims
                gen.used_llm = True
        except Exception as exc:
            log.warning("LLM generation failed; using extractive answer: %s", exc)
