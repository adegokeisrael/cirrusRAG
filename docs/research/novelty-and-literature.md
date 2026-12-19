# Research notes: novelty discipline and literature matrix

## Discipline

The research blueprint is explicit that hybrid retrieval, provenance, temporal reasoning, conflict detection, adaptive retrieval and abstention all have precedents. The candidate contribution is narrower: **a unified, cost-aware evidence-state control mechanism that jointly considers authority, temporal validity, integrity, completeness, conflicts and authorisation when deciding how retrieval and generation proceed.** It has to be shown to provide measurable benefit over strong baselines under controlled conditions.

Before writing any novelty claim:

1. Complete the comparison matrix below from primary sources.
2. Write a one-page novelty statement naming the closest systems and the exact difference.
3. Pre-register hypotheses H1 to H4, metrics and configurations.
4. Run the comparisons at adequate scale with confidence intervals and ablations.

## Hypotheses and how this repository supports testing them

| Hypothesis | Test in this repository |
|---|---|
| H1: evidence-state assessment improves correctness and claim-level grounding | `cirrus_full` against the baselines; answer accuracy, wrong-fact rate, verification reports |
| H2: adaptive retrieval improves coverage without disproportionate cost | `cirrus_full` against `cirrus_fixed_retrieval`; coverage, rounds, calls, tokens, latency |
| H3: temporal and authority handling reduce errors with outdated or conflicting sources | `cirrus_no_temporal`, `cirrus_no_authority`; temporal accuracy, conflict scenarios |
| H4: sufficiency-based action selection improves abstention and reduces unsupported answers | `cirrus_no_sufficiency`; EDA, unsupported-answer rate, decision cost |

## Literature starting points (from the blueprint, all to be verified)

The blueprint lists these as starting points only. Exact titles, authors, venues, versions and identifiers must be verified before citing.

* Work on deep search over heterogeneous enterprise data (listed in the blueprint as Salesforce Research, EMNLP 2025).
* EnterpriseRAG-style benchmarks on noisy, missing and conflicting evidence (verify the canonical paper and release).
* ADORE: evidence-coverage-guided orchestration and claim-evidence structures (verify the publication record).
* EPRAG: evidence-state diagnosis and response-action selection (verify; likely the closest overlap with ANSWER, RETRIEVE_MORE, CLARIFY and ABSTAIN).
* Foundational RAG, Self-RAG, Corrective RAG, GraphRAG, hybrid retrieval, reranking, selective prediction, provenance and temporal knowledge representation.

## Comparison matrix template

| Work | Problem addressed | Evidence representation | Retrieval policy | Conflict handling | Temporal reasoning | Completeness assessment | Abstention / clarification | Security / ACL | Datasets | Metrics | Limitations | Overlap with CIRRUS |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | | | | |

Fill one row per work, quoting the relevant mechanism precisely. The final novelty claim should only be written once this table is complete and critically analysed.
