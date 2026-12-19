"""Access control.

Permission is a *hard constraint*, never a soft score. It is enforced three
times (defence in depth):

1. Pre-retrieval: indexes receive an ``AccessFilter`` and return only
   authorised chunks.
2. Evidence intelligence: every evidence item is re-checked with
   ``PermissionPolicy.allows`` before it can enter an evidence package.
3. Output: citations are re-checked before a response leaves the system.
"""

from __future__ import annotations

from cirrus.types import CLASSIFICATION_RANK, AccessFilter, DocumentMetadata, Principal

PUBLIC_SCOPE = "public"


class PermissionPolicy:
    def access_filter(self, principal: Principal) -> AccessFilter:
        rank = CLASSIFICATION_RANK.get(principal.clearance, 0)
        allowed = [c for c, r in CLASSIFICATION_RANK.items() if r <= rank]
        groups = sorted(set(principal.groups) | {PUBLIC_SCOPE})
        return AccessFilter(tenant_id=principal.tenant_id, groups=groups, allowed_classifications=allowed)

    def allows(self, principal: Principal, meta: DocumentMetadata) -> bool:
        if meta.tenant_id != principal.tenant_id:
            return False
        if CLASSIFICATION_RANK.get(meta.classification, 99) > CLASSIFICATION_RANK.get(principal.clearance, 0):
            return False
        scope = set(meta.access_scope)
        if not scope:  # deny by default
            return False
        if PUBLIC_SCOPE in scope:
            return True
        return bool(scope & set(principal.groups))

    @staticmethod
    def filter_matches(flt: AccessFilter, meta: DocumentMetadata) -> bool:
        """Evaluate an AccessFilter in Python (used by in-memory indexes)."""
        return (
            meta.tenant_id == flt.tenant_id
            and meta.classification in flt.allowed_classifications
            and bool(set(meta.access_scope) & set(flt.groups))
        )
