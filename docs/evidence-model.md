# Evidence model, scoring and decision policy

This page documents exactly what the implementation does. The formulas follow section 6 of the research blueprint. The numeric weights and thresholds are provisional engineering defaults, not validated measures; calibrate them on annotated data before relying on them.

## Evidence state

For evidence item `e`, query `q` and user `u`:

`X(e, q, u) = (A, T, I, C, P, R)`

| Component | Field | How it is computed |
|---|---|---|
| A, authority | `profile.authority` | `source_types[source_type] × approval_status[approval_status]`, plus `verified_source_bonus` if the source is verified, plus any matching `precedence_rules` boost; clamped to [0, 1]. Configured in `configs/governance.yaml`. |
| T, temporal validity | `profile.temporal`, `profile.temporal_status` | Status relative to the query's as-of date (below); mapped to current 1.0, unknown 0.8, not yet effective 0.2, superseded 0.1, expired 0.1. |
| I, integrity | `profile.integrity` | 1.0 verified, 0.8 unchecked, 0.0 failed (hash mismatch or parse failure); ×0.7 for partial parses; 0.0 if prompt injection is detected. |
| C, contextual relevance | `profile.relevance` | 0.5 × IDF-weighted query-term coverage (best of the original query and the sub-query that retrieved it) + 0.5 × normalised fused retrieval score. |
| P, permission | `profile.permitted` | Boolean from `PermissionPolicy.allows`. A hard gate, never part of the score. |
| R, relationships | `claims`, conflicts, `profile.consistency` (K) | K = 1.0 if the item wins a conflict or is corroborated by another document, 0.8 neutral, 0.5 if in an unresolved conflict, 0.2 if it loses a conflict. |

### Temporal status

Given the as-of date (today, an explicit "as of" in the question, or the year mentioned in a policy question):

1. `effective_from` after the as-of date: **not yet effective**.
2. `effective_until` before the as-of date: **expired**.
3. A document that supersedes this one is already in force: **superseded**.
4. No dates and no supersession information: **unknown**.
5. Otherwise: **current**.

For financial metrics a year in the question is treated as the *reporting period* (a slot constraint), not as the as-of date.

## Suitability score

For authorised evidence:

`S(e, q) = w1·A + w2·T + w3·I + w4·C + w5·K`

Default weights are `authority 0.25, temporal 0.2, integrity 0.15, relevance 0.3, consistency 0.1`. Items below `min_suitability` (0.3) are excluded. As the blueprint notes, a single weighted sum can hide interactions, so hard rules sit alongside it.

### Hard exclusions

| Reason code | Trigger |
|---|---|
| `PERMISSION_DENIED` | Policy check fails (should never happen after index pre-filtering; it is defence in depth) |
| `PROMPT_INJECTION` | Injection guard flags the text; the item is quarantined and its claims are ignored |
| `INTEGRITY_FAILED` | Integrity score is 0 |
| `TEMPORAL_SUPERSEDED`, `TEMPORAL_EXPIRED`, `TEMPORAL_NOT_YET_EFFECTIVE` | Temporal status |
| `DUPLICATE` | Identical chunk content in another document; the higher-authority copy is kept |
| `LOW_SUITABILITY` | `S` below the threshold |

Excluded items stay in the evidence pool so that conflicts can be explained and disclosures written, but they never support an answer.

## Claims and conflicts

Claims are extracted from structured records through the document's `record_schema`, and from text sentence by sentence using the domain model (metric synonyms, units, entity names, years, scope terms). Each claim is normalised to `(subject, metric, value, unit, period, scopes)`.

Claims are grouped by that key, so figures for different periods or scopes are never compared. Within a group, repeated claims from the same document are collapsed. A group whose values differ beyond `numeric_tolerance` (0.5% by default) is a conflict, resolved by ordered rules:

1. `TEMPORAL_VALIDITY`: drop claims from superseded, expired or not-yet-effective sources.
2. `EXCLUSION`: drop claims from hard-excluded sources.
3. If one value remains, the conflict is resolved.
4. `AUTHORITY_PRECEDENCE`: if one source's authority exceeds every disagreeing source by at least `authority_margin` (0.15), it wins.
5. Otherwise the conflict is **unresolved**.

Recency alone never resolves a conflict, because the newest source is not necessarily the most authoritative.

## Coverage

The analyser decomposes a question into required slots `G(q)`.

* **Metric slots** (for example "Legal infrastructure spend in 2025") are supported by a non-excluded claim that matches metric, subject, period and any scopes the question fixes. Strength is *strong* if the supporting source's authority is at least `min_authority` (0.5), otherwise *weak*. A slot touched by an unresolved conflict is *contested*.
* **Open slots** (for example "who must approve purchases above the threshold") are supported when a non-excluded item covers at least `min_relevance` (0.45) of the slot's IDF-weighted terms.

`Coverage(q) = supported slots / total slots`

Aggregation questions ("across all departments") expand into one slot per entity in the domain model, which is how a missing department is noticed rather than silently left out of a total.

## Decision policy

Evaluated after each retrieval round:

| Order | Condition | Action | Reason codes |
|---|---|---|---|
| 1 | Query is underspecified | CLARIFY | `UNDERSPECIFIED_QUERY` |
| 2 | Evidence gives different values across a scope dimension the question does not fix | CLARIFY (with options) | `AMBIGUOUS_SCOPE` |
| 3 | Every slot is strongly supported, no unresolved conflict | ANSWER (complete) | `SUFFICIENT_EVIDENCE` |
| 4 | Untried targeted queries exist and budget remains | RETRIEVE_MORE | `MISSING_REQUIRED_EVIDENCE`, `LOW_AUTHORITY_EVIDENCE`, `UNRESOLVED_SOURCE_CONFLICT`, `RELEVANT_EVIDENCE_*` |
| 5 | Unresolved conflict and `on_unresolved_conflict: abstain` | ABSTAIN | `UNRESOLVED_SOURCE_CONFLICT`, `BUDGET_EXHAUSTED` |
| 6 | Supported or contested share ≥ `partial_threshold` (0.5) | ANSWER (partial, qualified) | `QUALIFIED_ANSWER` plus the gap reasons |
| 7 | Otherwise | ABSTAIN | `INSUFFICIENT_EVIDENCE` plus the gap reasons |

A partial answer always states what is missing, presents contested values side by side, and labels a partial total as not complete. Abstentions explain the reason (integrity failure, temporal invalidity, quarantine, missing evidence) without revealing whether restricted documents exist; every abstention uses the same neutral wording about access.

## Verification

Each answer claim must cite evidence in the authorised package; every number in it must appear in the cited evidence or in the code-computed calculations; and, for factual claims, at least `min_support_overlap` (0.5) of its content terms must appear in the cited evidence. Unsupported claims are removed. If an LLM answer fails, the deterministic answer is used instead and the event is recorded in the verification report.
