"""Enterprise domain model and governance rules.

The *domain model* is a small semantic layer: the organisation's entities
(departments, business units), the metrics people ask about and the scope
dimensions that qualify them. It drives query decomposition, claim extraction
and conflict keys. The *governance rules* define source authority and
precedence. Both are plain YAML so that each enterprise can adapt them without
code changes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from cirrus.config import Settings, load_yaml
from cirrus.text import STOPWORDS, stem

_WORD = re.compile(r"[a-z0-9]+")


def _stem_seq(text: str) -> list[str]:
    return [stem(t) for t in _WORD.findall(text.lower()) if t not in STOPWORDS]


def _spans(text: str) -> list[tuple[str, int, int]]:
    return [(stem(m.group(0)), m.start(), m.end()) for m in _WORD.finditer(text.lower()) if m.group(0) not in STOPWORDS]


@dataclass
class Metric:
    metric_id: str
    synonyms: list[str]
    unit: str | None = None
    kind: str = "operational"  # financial | policy | operational
    record_values: list[str] = field(default_factory=list)
    label: str | None = None

    @property
    def display(self) -> str:
        return self.label or self.metric_id.replace("_", " ")


@dataclass
class Match:
    key: str
    start: int
    end: int
    length: int


@dataclass
class DomainModel:
    entities: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    entity_type_terms: dict[str, list[str]] = field(default_factory=dict)
    metrics: dict[str, Metric] = field(default_factory=dict)
    scopes: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    organisation_terms: list[str] = field(default_factory=lambda: ["company", "organisation", "organization"])

    # ------------------------------------------------------------------
    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> DomainModel:
        entities: dict[str, dict[str, list[str]]] = {}
        type_terms: dict[str, list[str]] = {}
        for etype, spec in (raw.get("entities") or {}).items():
            members = spec.get("members", {}) if isinstance(spec, dict) else {}
            entities[etype] = {name: [name, *(aliases or [])] for name, aliases in members.items()}
            type_terms[etype] = list(spec.get("terms", [etype, etype + "s"])) if isinstance(spec, dict) else [etype]
        metrics = {
            mid: Metric(
                metric_id=mid,
                synonyms=list(spec.get("synonyms", [mid.replace("_", " ")])),
                unit=spec.get("unit"),
                kind=spec.get("kind", "operational"),
                record_values=[str(v).lower() for v in spec.get("record_values", [])],
                label=spec.get("label"),
            )
            for mid, spec in (raw.get("metrics") or {}).items()
        }
        scopes = {dim: {val: [val, *(syns or [])] for val, syns in (vals or {}).items()} for dim, vals in (raw.get("scopes") or {}).items()}
        return cls(
            entities=entities,
            entity_type_terms=type_terms,
            metrics=metrics,
            scopes=scopes,
            organisation_terms=list(raw.get("organisation_terms", ["company", "organisation", "organization"])),
        )

    @classmethod
    def load(cls, settings: Settings) -> DomainModel:
        return cls.from_dict(load_yaml(settings.path(settings.domain_file)))

    # ------------------------------------------------------------------
    @staticmethod
    def _find(text: str, table: dict[str, list[str]]) -> list[Match]:
        spans = _spans(text)
        stems = [s for s, _, _ in spans]
        found: list[Match] = []
        for key, phrases in table.items():
            for phrase in phrases:
                seq = _stem_seq(phrase)
                if not seq:
                    continue
                n = len(seq)
                for i in range(len(stems) - n + 1):
                    if stems[i : i + n] == seq:
                        found.append(Match(key, spans[i][1], spans[i + n - 1][2], n))
        # Prefer longer, earlier matches; drop overlaps.
        found.sort(key=lambda m: (-m.length, m.start))
        chosen: list[Match] = []
        for m in found:
            if all(m.end <= c.start or m.start >= c.end for c in chosen):
                chosen.append(m)
        return sorted(chosen, key=lambda m: m.start)

    def find_metrics(self, text: str) -> list[Match]:
        return self._find(text, {k: m.synonyms for k, m in self.metrics.items()})

    def find_entities(self, text: str) -> list[tuple[str, str]]:
        """Return (entity_type, canonical_name) pairs mentioned in text."""
        out: list[tuple[str, str]] = []
        for etype, members in self.entities.items():
            for m in self._find(text, members):
                if (etype, m.key) not in out:
                    out.append((etype, m.key))
        return out

    def find_entity_types(self, text: str) -> list[str]:
        return [m.key for m in self._find(text, self.entity_type_terms)]

    def find_scopes(self, text: str) -> dict[str, str]:
        out: dict[str, str] = {}
        for dim, values in self.scopes.items():
            matches = self._find(text, values)
            if matches:
                out[dim] = matches[0].key
        return out

    def mentions_organisation(self, text: str) -> bool:
        return bool(self._find(text, {"org": self.organisation_terms}))

    def metric_for_record_value(self, value: str) -> str | None:
        v = str(value).strip().lower()
        for mid, m in self.metrics.items():
            if v in m.record_values or v == mid:
                return mid
        hits = self.find_metrics(v)
        return hits[0].key if hits else None

    def canonical_entity(self, value: str | None) -> str | None:
        if not value:
            return None
        for _etype, members in self.entities.items():
            for name, aliases in members.items():
                if value.strip().lower() in {a.lower() for a in aliases}:
                    return name
        return value.strip()


@dataclass
class GovernanceRules:
    source_types: dict[str, float] = field(default_factory=dict)
    approval_status: dict[str, float] = field(default_factory=dict)
    verified_source_bonus: float = 0.05
    precedence_rules: list[dict[str, Any]] = field(default_factory=list)
    default_authority: float = 0.5

    @classmethod
    def load(cls, settings: Settings) -> GovernanceRules:
        return cls.from_dict(load_yaml(settings.path(settings.governance_file)))

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> GovernanceRules:
        return cls(
            source_types={k: float(v) for k, v in (raw.get("source_types") or {}).items()},
            approval_status={k: float(v) for k, v in (raw.get("approval_status") or {}).items()},
            verified_source_bonus=float(raw.get("verified_source_bonus", 0.05)),
            precedence_rules=list(raw.get("precedence_rules") or []),
            default_authority=float(raw.get("default_authority", 0.5)),
        )


def load_domain_and_governance(settings: Settings) -> tuple[DomainModel, GovernanceRules]:
    return DomainModel.load(settings), GovernanceRules.load(settings)


__all__ = ["DomainModel", "GovernanceRules", "Match", "Metric", "load_domain_and_governance"]
