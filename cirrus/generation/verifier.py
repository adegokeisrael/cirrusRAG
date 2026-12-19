"""Post-generation claim verification.

Checks each answer claim against the evidence it cites:

* citations must point into the authorised evidence package;
* every number in the claim must appear in the cited evidence or in the
  deterministic calculations;
* the claim's content terms must overlap the cited evidence enough.

Unsupported claims are removed (``fallback``) or flagged (``flag``).
Lexical verification is a cheap first line; an NLI or LLM-judge verifier can
be added behind the same interface for stronger guarantees.
"""

from __future__ import annotations

import math

from cirrus.config import VerificationConfig
from cirrus.retrieval.rerank import term_coverage
from cirrus.text import content_terms, numbers_in
from cirrus.types import AnswerClaim, EvidenceItem, VerificationReport


class ClaimVerifier:
    def __init__(self, cfg: VerificationConfig):
        self.cfg = cfg

    def verify(
        self, claims: list[AnswerClaim], package: dict[str, EvidenceItem], allowed_numbers: set[float]
    ) -> tuple[list[AnswerClaim], VerificationReport]:
        report = VerificationReport(checked=True)
        kept: list[AnswerClaim] = []
        for c in claims:
            valid_ids = [i for i in c.evidence_ids if i in package]
            removed = [i for i in c.evidence_ids if i not in package]
            report.removed_citations += removed
            c.evidence_ids = valid_ids
            evidence_text = " ".join(f"{package[i].chunk.metadata.title}. {package[i].chunk.text}" for i in valid_ids)
            ev_numbers = numbers_in(evidence_text) | allowed_numbers
            claim_numbers = numbers_in(c.text)
            numbers_ok = all(any(math.isclose(n, m, rel_tol=1e-6) for m in ev_numbers) for n in claim_numbers)
            overlap = term_coverage(content_terms(c.text), evidence_text) if valid_ids else 0.0
            if c.kind == "calculation":
                ok = bool(valid_ids) and numbers_ok
            else:
                ok = bool(valid_ids) and numbers_ok and overlap >= self.cfg.min_support_overlap
            c.supported = ok
            if not ok:
                why = []
                if not valid_ids:
                    why.append("no valid citation")
                if not numbers_ok:
                    why.append("number not found in cited evidence")
                if valid_ids and overlap < self.cfg.min_support_overlap and c.kind != "calculation":
                    why.append(f"low lexical support ({overlap:.2f})")
                c.verification_note = "; ".join(why)
                report.unsupported_claims += 1
                report.issues.append(f"Unsupported: '{c.text[:80]}' ({c.verification_note})")
                if self.cfg.action_on_failure == "flag":
                    kept.append(c)
            else:
                report.supported_claims += 1
                kept.append(c)
        report.passed = report.unsupported_claims == 0
        return kept, report
