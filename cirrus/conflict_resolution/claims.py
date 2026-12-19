"""Claim extraction.

Turns evidence into normalised, comparable claims
``(subject, metric, value, unit, period, scopes)``. Structured records are
mapped through the document's ``record_schema``; text is processed sentence
by sentence using the domain model. Normalising entity, unit, period and
scope *before* comparison is what keeps conflict detection from flagging
figures that refer to different scopes or periods.
"""

from __future__ import annotations

from cirrus.domain import DomainModel
from cirrus.text import extract_quantities, extract_years, parse_number, split_sentences
from cirrus.types import Claim, EvidenceItem

_CURRENCIES = {"USD", "GBP", "EUR", "NGN"}


def _unit_ok(metric_unit: str | None, unit: str | None) -> bool:
    if metric_unit is None:
        return True
    if metric_unit == "currency":
        return unit in _CURRENCIES
    return unit == metric_unit


class ClaimExtractor:
    def __init__(self, domain: DomainModel):
        self.domain = domain

    def extract(self, item: EvidenceItem) -> list[Claim]:
        chunk = item.chunk
        meta = chunk.metadata
        if chunk.record is not None and meta.record_schema:
            return self._from_record(item)
        claims: list[Claim] = []
        default_subject = self.domain.canonical_entity(meta.subject)
        for sentence in split_sentences(chunk.text):
            for m in self.domain.find_metrics(sentence):
                metric = self.domain.metrics[m.key]
                qtys = [q for q in extract_quantities(sentence) if _unit_ok(metric.unit, q.unit)]
                if not qtys:
                    continue
                after = [q for q in qtys if q.start >= m.start]
                q = min(after or qtys, key=lambda q: abs(q.start - m.end))
                entities = [n for _t, n in self.domain.find_entities(sentence)]
                years = extract_years(sentence)
                claims.append(
                    Claim(
                        claim_id=f"{item.evidence_id}#k{len(claims)}",
                        evidence_id=item.evidence_id,
                        document_id=chunk.document_id,
                        subject=entities[0] if entities else default_subject,
                        metric=m.key,
                        value=q.value,
                        unit=q.unit,
                        period=years[0] if years else meta.period,
                        scopes=self.domain.find_scopes(sentence),
                        text=sentence.strip(),
                    )
                )
                break  # one claim per sentence: the primary metric
        return claims

    def _from_record(self, item: EvidenceItem) -> list[Claim]:
        rec = item.chunk.record or {}
        schema = item.chunk.metadata.record_schema or {}
        meta = item.chunk.metadata
        metric_id = schema.get("metric_id")
        if not metric_id and schema.get("metric"):
            metric_id = self.domain.metric_for_record_value(str(rec.get(schema["metric"], "")))
        if not metric_id or metric_id not in self.domain.metrics:
            return []
        value = parse_number(str(rec.get(schema.get("value", "value"), "")))
        if value is None:
            return []
        unit = rec.get(schema["unit"]) if schema.get("unit") in rec else schema.get("unit_value")
        period_raw = str(rec.get(schema.get("period", ""), "") or meta.period or "")
        years = extract_years(period_raw)
        subject = self.domain.canonical_entity(str(rec.get(schema.get("subject", ""), "")) or meta.subject)
        scopes = {k.split(":", 1)[1]: str(rec[v]).lower() for k, v in schema.items() if k.startswith("scope:") and v in rec}
        return [
            Claim(
                claim_id=f"{item.evidence_id}#k0",
                evidence_id=item.evidence_id,
                document_id=item.document_id,
                subject=subject,
                metric=metric_id,
                value=value,
                unit=str(unit).upper() if unit else None,
                period=years[0] if years else (period_raw or None),
                scopes=scopes,
                text=item.chunk.text,
            )
        ]
