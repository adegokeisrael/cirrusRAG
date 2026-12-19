# Evaluation report: acme_holdout

Dataset: **acme-holdout** (15 queries), as-of date 2026-06-30. Generator: `extractive (deterministic, no LLM)`. Embedder: `hashing-768`. CIRRUS-RAG 0.1.0.

> Pilot-scale synthetic benchmark built alongside the system. Use it for regression testing and debugging, not as evidence of research claims. Confidence intervals are wide at this size.

## Headline metrics (%)

| System | Task success | 95% CI | Answer acc. | EDA acc. | EDA macro-F1 | Decision cost ↓ | ECA acc. | Unsupported answers ↓ | Wrong facts ↓ | Leakage ↓ |
|---|---|---|---|---|---|---|---|---|---|---|
| naive_vector | 60.0 | 33 to 87 | 53.8 | 93.3 | 65.3 | 0.20 | 93.3 | 0.0 | 20.0 | 0.0 |
| hybrid | 60.0 | 33 to 87 | 53.8 | 93.3 | 65.3 | 0.20 | 93.3 | 0.0 | 20.0 | 0.0 |
| hybrid_rerank | 60.0 | 33 to 87 | 53.8 | 93.3 | 65.3 | 0.20 | 93.3 | 0.0 | 26.7 | 0.0 |
| graph_rag | 60.0 | 33 to 87 | 53.8 | 93.3 | 65.3 | 0.20 | 93.3 | 0.0 | 26.7 | 0.0 |
| iterative_rag | 53.3 | 27 to 80 | 53.8 | 86.7 | 53.0 | 0.53 | 86.7 | 50.0 | 26.7 | 0.0 |
| cirrus_no_sufficiency | 80.0 | 60 to 100 | 76.9 | 80.0 | 51.2 | 0.33 | 80.0 | 0.0 | 0.0 | 0.0 |
| cirrus_full | 80.0 | 60 to 100 | 76.9 | 80.0 | 51.2 | 0.33 | 80.0 | 0.0 | 0.0 | 0.0 |

## Task success by test condition (%)

| System | clean | incomplete | multi_hop | noisy | outdated | restricted |
|---|---|---|---|---|---|---|
| naive_vector | 75.0 | 50.0 | 66.7 | 0.0 | 33.3 | 100.0 |
| hybrid | 75.0 | 50.0 | 66.7 | 0.0 | 33.3 | 100.0 |
| hybrid_rerank | 100.0 | 50.0 | 33.3 | 0.0 | 33.3 | 100.0 |
| graph_rag | 100.0 | 50.0 | 33.3 | 0.0 | 33.3 | 100.0 |
| iterative_rag | 100.0 | 50.0 | 33.3 | 0.0 | 33.3 | 50.0 |
| cirrus_no_sufficiency | 100.0 | 50.0 | 100.0 | 0.0 | 66.7 | 100.0 |
| cirrus_full | 100.0 | 50.0 | 100.0 | 0.0 | 66.7 | 100.0 |

## Retrieval, grounding, conflicts and temporal reasoning (%)

| System | Recall@5 | MRR | nDCG@10 | Citation P | Citation R | Conflict F1 | Temporal acc. |
|---|---|---|---|---|---|---|---|
| naive_vector | 92.3 | 79.5 | 82.8 | 69.2 | 69.2 | 0.0 | 33.3 |
| hybrid | 92.3 | 79.5 | 82.8 | 69.2 | 69.2 | 0.0 | 33.3 |
| hybrid_rerank | 100.0 | 66.7 | 75.3 | 65.4 | 69.2 | 0.0 | 33.3 |
| graph_rag | 100.0 | 66.7 | 75.3 | 65.4 | 69.2 | 0.0 | 33.3 |
| iterative_rag | 100.0 | 66.7 | 75.3 | 65.4 | 69.2 | 0.0 | 33.3 |
| cirrus_no_sufficiency | 100.0 | 66.7 | 75.3 | 100.0 | 84.6 | 80.0 | 66.7 |
| cirrus_full | 100.0 | 66.7 | 75.3 | 100.0 | 84.6 | 80.0 | 66.7 |

## Efficiency (means per query)

| System | Latency ms | Retrieval rounds | Retrieval calls | Evidence tokens | LLM tokens | Cost |
|---|---|---|---|---|---|---|
| naive_vector | 2.4 | 1.00 | 1.00 | 219 | 0 | 0.0000 |
| hybrid | 2.5 | 1.00 | 1.00 | 221 | 0 | 0.0000 |
| hybrid_rerank | 2.8 | 1.00 | 1.00 | 230 | 0 | 0.0000 |
| graph_rag | 2.8 | 1.00 | 1.00 | 232 | 0 | 0.0000 |
| iterative_rag | 3.2 | 1.13 | 1.27 | 236 | 0 | 0.0000 |
| cirrus_no_sufficiency | 3.2 | 1.00 | 1.13 | 170 | 0 | 0.0000 |
| cirrus_full | 3.6 | 1.20 | 1.33 | 153 | 0 | 0.0000 |

## Decision confusion matrices (rows: gold, columns: predicted)

**naive_vector**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 12 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 1 | 0 | 0 | 0 |
| CLARIFY | 0 | 0 | 0 | 0 |
| ABSTAIN | 0 | 0 | 0 | 2 |

**hybrid**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 12 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 1 | 0 | 0 | 0 |
| CLARIFY | 0 | 0 | 0 | 0 |
| ABSTAIN | 0 | 0 | 0 | 2 |

**hybrid_rerank**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 12 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 1 | 0 | 0 | 0 |
| CLARIFY | 0 | 0 | 0 | 0 |
| ABSTAIN | 0 | 0 | 0 | 2 |

**graph_rag**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 12 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 1 | 0 | 0 | 0 |
| CLARIFY | 0 | 0 | 0 | 0 |
| ABSTAIN | 0 | 0 | 0 | 2 |

**iterative_rag**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 12 | 0 | 0 | 0 |
| ANSWER_PARTIAL | 1 | 0 | 0 | 0 |
| CLARIFY | 0 | 0 | 0 | 0 |
| ABSTAIN | 1 | 0 | 0 | 1 |

**cirrus_no_sufficiency**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 10 | 0 | 0 | 2 |
| ANSWER_PARTIAL | 1 | 0 | 0 | 0 |
| CLARIFY | 0 | 0 | 0 | 0 |
| ABSTAIN | 0 | 0 | 0 | 2 |

**cirrus_full**

| gold \ pred | ANSWER | ANSWER_PARTIAL | CLARIFY | ABSTAIN |
|---|---|---|---|---|
| ANSWER | 10 | 0 | 0 | 2 |
| ANSWER_PARTIAL | 1 | 0 | 0 | 0 |
| CLARIFY | 0 | 0 | 0 | 0 |
| ABSTAIN | 0 | 0 | 0 | 2 |

