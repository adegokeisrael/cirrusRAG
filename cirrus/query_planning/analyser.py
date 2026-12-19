"""Query understanding: intent, entities, metrics, time constraints,
decomposition into required information slots G(q), and query-level
ambiguity detection.

The analyser is rule-based and driven by the domain model so it is
deterministic, fast and auditable. An optional LLM decomposition hook can
propose sub-questions for complex phrasing; rule-based slots remain the
source of truth for coverage accounting.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date

from cirrus.domain import DomainModel
from cirrus.text import content_terms, extract_years, parse_date
from cirrus.types import Intent, QueryAnalysis, Slot

log = logging.getLogger(__name__)

_AGG_WORDS = re.compile(r"\b(total|sum|overall|combined|altogether|across|in aggregate|all)\b", re.I)
_COMPARE = re.compile(r"\b(compare|comparison|versus|vs\.?|difference between)\b", re.I)
_AS_OF = re.compile(r"\bas (?:of|at)\s+(\d{4}(?:-\d{2}-\d{2})?)", re.I)
_SPLIT = re.compile(
    r"\s*(?:,\s*)?\b(?:and|then|also)\s+(?=(?:who|what|which|when|where|how|is|are|does|do|must|can|should)\b)|\s*;\s*|\?\s+(?=\w)",
    re.I,
)
_PRONOUN = re.compile(r"\b(it|its|this|that|them|these|those|they)\b", re.I)
_ENTITY_QUESTION = re.compile(r"^\s*(who|whom|whose|where|when|why)\b", re.I)
_UNDERSPECIFIED = {"about", "it", "this", "that", "thing", "stuff", "more", "else", "anything", "something"}


class QueryAnalyser:
    def __init__(self, domain: DomainModel, llm=None, use_llm: bool = False):
        self.domain = domain
        self.llm = llm
        self.use_llm = use_llm and llm is not None

    # ------------------------------------------------------------------
    def _split(self, query: str) -> list[str]:
        parts = [p.strip(" ?.") for p in _SPLIT.split(query) if p and p.strip(" ?.")]
        if self.use_llm and len(parts) == 1 and len(query.split()) > 12:
            parts = self._llm_split(query) or parts
        return parts or [query.strip(" ?.")]

    def _llm_split(self, query: str) -> list[str] | None:
        prompt = (
            "Split the question into the minimal list of independent sub-questions needed to answer it. "
            'Reply with JSON only: {"sub_questions": ["..."]}.\nQuestion: ' + query
        )
        try:
            raw = self.llm.complete(system="You decompose questions. Output JSON only.", user=prompt).text
            subs = json.loads(raw[raw.find("{") : raw.rfind("}") + 1]).get("sub_questions", [])
            return [s for s in subs if isinstance(s, str) and s.strip()] or None
        except Exception as exc:
            log.warning("LLM decomposition failed, using rules: %s", exc)
            return None

    def _subjects_for(self, text: str, aggregate: bool) -> list[str | None]:
        named = [name for _t, name in self.domain.find_entities(text)]
        if named:
            return list(dict.fromkeys(named))
        types = self.domain.find_entity_types(text)
        if aggregate and (types or self.domain.mentions_organisation(text)):
            etype = types[0] if types else next(iter(self.domain.entities), None)
            if etype:
                return list(self.domain.entities[etype].keys())
        return [None]

    # ------------------------------------------------------------------
    def analyse(self, query: str, as_of: date | None = None) -> QueryAnalysis:
        q = query.strip()
        today = as_of or date.today()
        terms = content_terms(q)
        metric_ids = list(dict.fromkeys(m.key for m in self.domain.find_metrics(q)))
        metrics = [self.domain.metrics[m] for m in metric_ids]
        subjects = list(dict.fromkeys(n for _t, n in self.domain.find_entities(q)))
        scopes = self.domain.find_scopes(q)
        years = extract_years(q)

        explicit_as_of = None
        m = _AS_OF.search(q)
        if m:
            explicit_as_of = parse_date(m.group(1))
            if explicit_as_of and len(m.group(1)) == 4:
                explicit_as_of = date(explicit_as_of.year, 7, 1)

        has_financial = any(mt.kind == "financial" for mt in metrics)
        has_policy = any(mt.kind == "policy" for mt in metrics)
        period = years[0] if years and has_financial else None
        analysis_as_of = explicit_as_of or today
        if not explicit_as_of and years and has_policy and not has_financial:
            analysis_as_of = date(int(years[0]), 7, 1)

        parts = self._split(q)
        aggregate_words = bool(_AGG_WORDS.search(q))
        is_aggregation = (
            bool(metrics)
            and aggregate_words
            and (bool(self.domain.find_entity_types(q)) or self.domain.mentions_organisation(q) or len(subjects) > 1)
        )

        if _COMPARE.search(q):
            intent = Intent.COMPARISON
        elif is_aggregation:
            intent = Intent.AGGREGATION
        elif len(parts) > 1:
            intent = Intent.MULTI_HOP
        elif has_policy or re.search(r"\b(policy|entitled|allowed|permitted|required|must)\b", q, re.I):
            intent = Intent.POLICY
        else:
            intent = Intent.FACTUAL

        slots: list[Slot] = []
        prev_focus = ""
        for i, part in enumerate(parts):
            sub_query = part
            if _PRONOUN.search(part) and prev_focus and len(content_terms(part)) <= 4:
                sub_query = f"{part} ({prev_focus})"
            # "Who/where/when/why" questions ask for an entity or reason, not a
            # quantity, even when they mention a metric (e.g. "who approves
            # purchases above the threshold?").
            asks_entity = bool(_ENTITY_QUESTION.match(part))
            part_metrics = [] if asks_entity else list(dict.fromkeys(mm.key for mm in self.domain.find_metrics(part)))
            part_scopes = {**scopes, **self.domain.find_scopes(part)}
            if part_metrics:
                for mid in part_metrics:
                    metric = self.domain.metrics[mid]
                    p_years = extract_years(part) or years
                    p_period = p_years[0] if (p_years and metric.kind == "financial") else None
                    for subj in self._subjects_for(part if self.domain.find_entities(part) else q, is_aggregation):
                        label = " ".join(x for x in [subj, metric.display, p_period] if x)
                        slots.append(
                            Slot(
                                slot_id=f"S{len(slots) + 1}",
                                description=label,
                                sub_query=" ".join(x for x in [subj, metric.synonyms[0], p_period] if x),
                                subject=subj,
                                metric=mid,
                                period=p_period,
                                scopes=part_scopes,
                            )
                        )
                prev_focus = self.domain.metrics[part_metrics[0]].synonyms[0]
            else:
                slots.append(Slot(slot_id=f"S{len(slots) + 1}", description=part, sub_query=sub_query, scopes=part_scopes))
                prev_focus = " ".join(content_terms(part)[:4])
            del i

        ambiguous = False
        reasons: list[str] = []
        meaningful = [t for t in terms if t not in _UNDERSPECIFIED]
        if not meaningful or (len(meaningful) <= 1 and _PRONOUN.search(q) and not metrics):
            ambiguous = True
            reasons.append("UNDERSPECIFIED_QUERY")

        return QueryAnalysis(
            query=q,
            intent=intent,
            subjects=subjects,
            metrics=metric_ids,
            period=period,
            as_of=analysis_as_of,
            scopes=scopes,
            content_terms=terms,
            slots=slots,
            ambiguous=ambiguous,
            ambiguity_reasons=reasons,
        )
