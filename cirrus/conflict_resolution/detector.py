"""Conflict detection and resolution.

Claims are grouped by their normalised key (subject, metric, period, scope).
A group with materially different values is a conflict. Resolution applies
explicit, ordered rules and records which one decided:

1. ``TEMPORAL_VALIDITY``: claims from superseded, expired or not-yet-effective
   sources are eliminated.
2. ``EXCLUSION``: claims from sources excluded for integrity or other hard
   reasons are eliminated.
3. ``AUTHORITY_PRECEDENCE``: if one source is more authoritative than every
   disagreeing source by at least ``authority_margin``, it wins.

Otherwise the conflict stays *unresolved* and must be disclosed or trigger
further retrieval. Recency alone never decides: the newest source is not
necessarily the most authoritative.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict

from cirrus.config import ConflictConfig
from cirrus.text import format_value
from cirrus.types import Claim, Conflict, EvidenceItem, TemporalStatus

_TEMPORAL_EXCLUDED = {TemporalStatus.SUPERSEDED, TemporalStatus.EXPIRED, TemporalStatus.NOT_YET_EFFECTIVE}


def values_equal(a: float | str, b: float | str, tol: float) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if a == b:
            return True
        return abs(a - b) / max(abs(a), abs(b), 1e-9) <= tol
    return str(a).strip().lower() == str(b).strip().lower()


def distinct_values(values: list[float | str], tol: float) -> list[float | str]:
    out: list[float | str] = []
    for v in values:
        if not any(values_equal(v, o, tol) for o in out):
            out.append(v)
    return out


class ConflictDetector:
    def __init__(self, cfg: ConflictConfig, use_temporal: bool = True, use_authority: bool = True):
        self.cfg = cfg
        self.use_temporal = use_temporal
        self.use_authority = use_authority

    def detect(self, claims: list[Claim], items: dict[str, EvidenceItem]) -> list[Conflict]:
        groups: dict[tuple, list[Claim]] = defaultdict(list)
        for c in claims:
            groups[c.key()].append(c)
        conflicts: list[Conflict] = []
        for key, group in groups.items():
            # Ignore repeated claims from the same document (e.g. overlapping chunks).
            seen_docs: dict[str, Claim] = {}
            for c in group:
                seen_docs.setdefault(c.document_id, c)
            group = list(seen_docs.values())
            if len(distinct_values([c.value for c in group], self.cfg.numeric_tolerance)) < 2:
                continue
            conflicts.append(self._resolve(key, group, items))
        return conflicts

    def _resolve(self, key: tuple, group: list[Claim], items: dict[str, EvidenceItem]) -> Conflict:
        tol = self.cfg.numeric_tolerance
        cid = "CONFLICT_" + hashlib.sha1("|".join(key).encode()).hexdigest()[:8].upper()
        alive = list(group)
        rule = None
        eliminated_notes: list[str] = []

        if self.use_temporal:
            kept = [c for c in alive if items[c.evidence_id].profile.temporal_status not in _TEMPORAL_EXCLUDED]
            if len(kept) < len(alive):
                eliminated_notes.append("temporally invalid sources set aside")
                rule = "TEMPORAL_VALIDITY"
            alive = kept
        hard = [c for c in alive if not _hard_excluded(items[c.evidence_id])]
        if len(hard) < len(alive):
            eliminated_notes.append("excluded sources set aside")
            rule = rule or "EXCLUSION"
        alive = hard

        winner: Claim | None = None
        status = "unresolved"
        if alive and len(distinct_values([c.value for c in alive], tol)) == 1:
            winner = max(alive, key=lambda c: items[c.evidence_id].profile.authority)
            status = "resolved"
        elif alive and self.use_authority:
            ranked = sorted(alive, key=lambda c: -items[c.evidence_id].profile.authority)
            top = ranked[0]
            top_auth = items[top.evidence_id].profile.authority
            rivals = [c for c in ranked[1:] if not values_equal(c.value, top.value, tol)]
            if rivals and all(top_auth - items[c.evidence_id].profile.authority >= self.cfg.authority_margin for c in rivals):
                winner, status, rule = top, "resolved", "AUTHORITY_PRECEDENCE"

        def describe(c: Claim) -> str:
            it = items[c.evidence_id]
            m = it.chunk.metadata
            ver = f", version {m.version}" if m.version else ""
            return f"{format_value(c.value, c.unit)} ({m.title}{ver})"

        if status == "resolved" and winner is not None:
            others = [describe(c) for c in group if not values_equal(c.value, winner.value, tol)]
            explanation = f"Used {describe(winner)}; set aside {', '.join(others)} [{rule}]."
        else:
            explanation = "Sources disagree: " + "; ".join(describe(c) for c in group) + "."
            rule = None
        return Conflict(
            conflict_id=cid,
            key=key,  # type: ignore[arg-type]
            claim_ids=[c.claim_id for c in group],
            values=[c.value for c in group],
            status=status,
            winner_claim_id=winner.claim_id if winner else None,
            resolution_rule=rule,
            explanation=explanation,
        )


def _hard_excluded(item: EvidenceItem) -> bool:
    hard = {"PERMISSION_DENIED", "PROMPT_INJECTION", "INTEGRITY_FAILED", "DUPLICATE"}
    return bool(hard & set(item.profile.exclusion_reasons))
