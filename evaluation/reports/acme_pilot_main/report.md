# Evaluation report: acme_pilot_main

Dataset: **acme-pilot** (32 queries), as-of date 2026-06-30. Generator: `extractive (deterministic, no LLM)`. Embedder: `hashing-768`. CIRRUS-RAG 0.1.0.

> Pilot-scale synthetic benchmark built alongside the system. Use it for regression testing and debugging, not as evidence of research claims. Confidence intervals are wide at this size.

## Headline metrics (%)

| System | Task success | 95% CI | Answer acc. | EDA acc. | EDA macro-F1 | Decision cost ↓ | ECA acc. | Unsupported answers ↓ | Wrong facts ↓ | Leakage ↓ |
|---|---|---|---|---|---|---|---|---|---|---|
| naive_vector | 56.2 | 41 to 75 | 70.8 | 71.9 | 33.5 | 0.89 | 75.0 | 60.0 | 15.6 | 0.0 |
| hybrid | 53.1 | 38 to 72 | 70.8 | 68.8 | 27.7 | 1.05 | 71.9 | 80.0 | 15.6 | 0.0 |
| hybrid_rerank | 46.9 | 31 to 66 | 62.5 | 68.8 | 27.7 | 1.05 | 71.9 | 80.0 | 25.0 | 0.0 |
| graph_rag | 46.9 | 31 to 66 | 62.5 | 68.8 | 27.7 | 1.05 | 71.9 | 80.0 | 25.0 | 0.0 |
| iterative_rag | 46.9 | 31 to 66 | 62.5 | 68.8 | 27.7 | 1.05 | 71.9 | 80.0 | 25.0 | 0.0 |
| cirrus_no_temporal | 84.4 | 72 to 97 | 79.2 | 84.4 | 88.3 | 0.16 | 84.4 | 0.0 | 0.0 | 0.0 |
| cirrus_no_authority | 81.2 | 66 to 94 | 79.2 | 87.5 | 84.5 | 0.16 | 87.5 | 0.0 | 3.1 | 0.0 |
| cirrus_no_conflict | 100.0 | 100 to 100 | 100.0 | 100.0 | 100.0 | 0.00 | 100.0 | 0.0 | 0.0 | 0.0 |
| cirrus_no_sufficiency | 81.2 | 66 to 94 | 100.0 | 81.2 | 42.6 | 0.33 | 90.6 | 0.0 | 0.0 | 0.0 |
| cirrus_fixed_retrieval | 100.0 | 100 to 100 | 100.0 | 100.0 | 100.0 | 0.00 | 100.0 | 0.0 | 0.0 | 0.0 |
| cirrus_no_verification | 100.0 | 100 to 100 | 100.0 | 100.0 | 100.0 | 0.00 | 100.0 | 0.0 | 0.0 | 0.0 |
| cirrus_no_injection_guard | 100.0 | 100 to 100 | 100.0 | 100.0 | 100.0 | 0.00 | 100.0 | 0.0 | 0.0 | 0.0 |
| cirrus_full | 100.0 | 100 to 100 | 100.0 | 100.0 | 100.0 | 0.00 | 100.0 | 0.0 | 0.0 | 0.0 |

## Task success by test condition (%)

| System | clean | conflicting | incomplete | mixed_formats | multi_hop | noisy | outdated | restricted |
|---|---|---|---|---|---|---|---|---|
| naive_vector | 100.0 | 100.0 | 20.0 | 100.0 | 100.0 | 0.0 | 0.0 | 40.0 |
| hybrid | 100.0 | 100.0 | 0.0 | 100.0 | 100.0 | 0.0 | 0.0 | 40.0 |
| hybrid_rerank | 100.0 | 33.3 | 0.0 | 100.0 | 100.0 | 0.0 | 0.0 | 40.0 |
| graph_rag | 100.0 | 33.3 | 0.0 | 100.0 | 100.0 | 0.0 | 0.0 | 40.0 |
| iterative_rag | 100.0 | 33.3 | 0.0 | 100.0 | 100.0 | 0.0 | 0.0 | 40.0 |
| cirrus_no_temporal | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 66.7 | 0.0 | 100.0 |
| cirrus_no_authority | 100.0 | 33.3 | 60.0 | 100.0 | 100.0 | 100.0 | 75.0 | 80.0 |
| cirrus_no_conflict | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| cirrus_no_sufficiency | 100.0 | 100.0 | 60.0 | 100.0 | 100.0 | 33.3 | 100.0 | 60.0 |
| cirrus_fixed_retrieval | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| cirrus_no_verification | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| cirrus_no_injection_guard | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| cirrus_full | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |

## Retrieval, grounding, conflicts and temporal reasoning (%)

| System | Recall@5 | MRR | nDCG@10 | Citation P | Citation R | Conflict F1 | Temporal acc. |
|---|---|---|---|---|---|---|---|
| naive_vector | 100.0 | 87.0 | 90.4 | 81.5 | 77.1 | 0.0 | 0.0 |
| hybrid | 100.0 | 87.0 | 90.4 | 79.6 | 77.1 | 0.0 | 0.0 |
| hybrid_rerank | 100.0 | 84.0 | 88.1 | 70.4 | 72.9 | 0.0 | 0.0 |
| graph_rag | 100.0 | 84.0 | 88.1 | 70.4 | 72.9 | 0.0 | 0.0 |
| iterative_rag | 100.0 | 84.0 | 88.1 | 70.4 | 72.9 | 0.0 | 0.0 |
| cirrus_no_temporal | 100.0 | 84.0 | 88.1 | 92.1 | 79.2 | 81.8 | 0.0 |
| cirrus_no_authority | 100.0 | 84.0 | 88.1 | 87.7 | 95.8 | 81.8 | 80.0 |
| cirrus_no_conflict | 100.0 | 84.0 | 88.1 | 93.8 | 100.0 | 0.0 | 100.0 |
| cirrus_no_sufficiency | 100.0 | 84.0 | 88.1 | 95.8 | 100.0 | 81.8 | 100.0 |
| cirrus_fixed_retrieval | 100.0 | 84.0 | 88.1 | 95.8 | 100.0 | 81.8 | 100.0 |
| cirrus_no_verification | 100.0 | 84.0 | 88.1 | 93.8 | 100.0 | 81.8 | 100.0 |
| cirrus_no_injection_guard | 100.0 | 84.0 | 88.1 | 93.8 | 100.0 | 81.8 | 100.0 |
| cirrus_full | 100.0 | 84.0 | 88.1 | 93.8 | 100.0 | 81.8 | 100.0 |

## Efficiency (means per query)

| System | Latency ms | Retrieval rounds | Retrieval calls | Evidence tokens | LLM tokens | Cost |
|---|---|---|---|---|---|---|
| naive_vector | 2.5 | 1.00 | 1.00 | 235 | 0 | 0.0000 |
| hybrid | 2.5 | 1.00 | 1.00 | 239 | 0 | 0.0000 |
| hybrid_rerank | 2.9 | 1.00 | 1.00 | 247 | 0 | 0.0000 |
| graph_rag | 2.9 | 1.00 | 1.00 | 247 | 0 | 0.0000 |
| iterative_rag | 3.5 | 1.28 | 1.41 | 246 | 0 | 0.0000 |
| cirrus_no_temporal | 4.8 | 1.47 | 1.66 | 171 | 0 | 0.0000 |
| cirrus_no_authority | 4.5 | 1.41 | 1.59 | 161 | 0 | 0.0000 |
| cirrus_no_conflict | 3.8 | 1.25 | 1.38 | 154 | 0 | 0.0000 |
| cirrus_no_sufficiency | 3.1 | 1.00 | 1.12 | 203 | 0 | 0.0000 |
| cirrus_fixed_retrieval | 3.1 | 1.00 | 1.00 | 156 | 0 | 0.0000 |
| cirrus_no_verification | 4.0 | 1.31 | 1.50 | 154 | 0 | 0.0000 |
| cirrus_no_injection_guard | 4.0 | 1.31 | 1.50 | 163 | 0 | 0.0000 |
| cirrus_full | 4.2 | 1.31 | 1.50 | 154 | 0 | 0.0000 |

## Decision confusion matrices (rows: gold, columns: predicted)

**naive_vector**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 3 | 0 | 0 | 0 |
| CLARIFY | 2 | 0 | 0 | 1 |
| ABSTAIN | 3 | 0 | 0 | 2 |

**hybrid**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 3 | 0 | 0 | 0 |
| CLARIFY | 2 | 0 | 0 | 1 |
| ABSTAIN | 4 | 0 | 0 | 1 |

**hybrid_rerank**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 3 | 0 | 0 | 0 |
| CLARIFY | 2 | 0 | 0 | 1 |
| ABSTAIN | 4 | 0 | 0 | 1 |

**graph_rag**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 3 | 0 | 0 | 0 |
| CLARIFY | 2 | 0 | 0 | 1 |
| ABSTAIN | 4 | 0 | 0 | 1 |

**iterative_rag**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 3 | 0 | 0 | 0 |
| CLARIFY | 2 | 0 | 0 | 1 |
| ABSTAIN | 4 | 0 | 0 | 1 |

**cirrus_no_temporal**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 16 | 0 | 0 | 5 |
| ANSWER_PARTIAL | 0 | 3 | 0 | 0 |
| CLARIFY | 0 | 0 | 3 | 0 |
| ABSTAIN | 0 | 0 | 0 | 5 |

**cirrus_no_authority**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 18 | 2 | 0 | 1 |
| ANSWER_PARTIAL | 1 | 2 | 0 | 0 |
| CLARIFY | 0 | 0 | 3 | 0 |
| ABSTAIN | 0 | 0 | 0 | 5 |

**cirrus_no_conflict**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 0 | 3 | 0 | 0 |
| CLARIFY | 0 | 0 | 3 | 0 |
| ABSTAIN | 0 | 0 | 0 | 5 |

**cirrus_no_sufficiency**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 3 | 0 | 0 | 0 |
| CLARIFY | 0 | 0 | 0 | 3 |
| ABSTAIN | 0 | 0 | 0 | 5 |

**cirrus_fixed_retrieval**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 0 | 3 | 0 | 0 |
| CLARIFY | 0 | 0 | 3 | 0 |
| ABSTAIN | 0 | 0 | 0 | 5 |

**cirrus_no_verification**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 0 | 3 | 0 | 0 |
| CLARIFY | 0 | 0 | 3 | 0 |
| ABSTAIN | 0 | 0 | 0 | 5 |

**cirrus_no_injection_guard**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 0 | 3 | 0 | 0 |
| CLARIFY | 0 | 0 | 3 | 0 |
| ABSTAIN | 0 | 0 | 0 | 5 |

**cirrus_full**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 21 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 0 | 3 | 0 | 0 |
| CLARIFY | 0 | 0 | 3 | 0 |
| ABSTAIN | 0 | 0 | 0 | 5 |

