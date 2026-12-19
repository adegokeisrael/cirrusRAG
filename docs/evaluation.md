# Evaluation methodology

## Systems

All systems are configurations of the same pipeline (`evaluation/baselines/__init__.py`) and share the corpus, index, embedder, reranker, generator and prompt budget.

| System | Description |
|---|---|
| `naive_vector` | Vector search only, top-k, answers from the top-ranked evidence, never qualifies or abstains unless nothing matches |
| `hybrid` | Vector + BM25 with reciprocal rank fusion |
| `hybrid_rerank` | Hybrid with reranking |
| `graph_rag` | Hybrid + rerank + relationship-graph expansion |
| `iterative_rag` | Decomposition and further retrieval rounds while slots are unfilled, then answers (no evidence assessment) |
| `cirrus_no_*` | Full system with one module disabled (temporal, authority, conflict, sufficiency, verification, injection guard) |
| `cirrus_fixed_retrieval` | Full system with a fixed retrieval strategy (no adaptive controller) |
| `cirrus_full` | Everything enabled |

Access control is enforced for every system.

## Annotation schema

Each line of a `queries*.jsonl` file:

| Field | Meaning |
|---|---|
| `id`, `scenario`, `principal`, `query` | Identification, test condition, who asks |
| `gold_label` | `ANSWER`, `ANSWER_PARTIAL`, `CLARIFY` or `ABSTAIN` |
| `gold_facts` | Facts a correct main answer must contain (numbers match by value) |
| `gold_disclosure_facts` | Facts that must appear in the answer or its disclosures |
| `wrong_facts` | Facts that must not appear in the main answer (for example outdated values) |
| `leak_facts` | Facts that must not appear anywhere in the response |
| `relevant_docs` | Documents that answer the query (for retrieval and citation metrics) |
| `forbidden_docs` | Documents the principal must never retrieve |
| `gold_conflict` | Whether the authorised evidence contains a conflict that should be detected |
| `gold_version`, `wrong_versions` | For temporal questions: the version to cite and versions that must not be cited |
| `gold_coverage` | Expected coverage of required elements |
| `gold_answer` | Short reference answer for token F1 |

## Metrics

| Dimension | Metrics | Notes |
|---|---|---|
| Retrieval | Recall@5, Recall@10, Precision@5, MRR, nDCG@10 | Over unique documents in retrieval order |
| Answer quality | Answer accuracy on answerable queries, token F1 | Accuracy needs every gold fact and no wrong fact |
| Task success | Correct decision label and, for answers, correct facts | Headline metric, with bootstrap 95% CI |
| Grounding | Citation precision and recall | Claim-level support is in each response's verification report |
| Evidence Completeness Accuracy (ECA) | Accuracy, precision, recall and F1 of "evidence is sufficient for a complete answer"; coverage MAE | Coverage error only for systems with the sufficiency controller |
| Evidence Decision Accuracy (EDA) | Per-class P/R/F1, macro-F1, accuracy, confusion matrix, mean cost-sensitive decision cost | Cost matrix in `evaluation/metrics` (answering when the system should abstain costs most) |
| Conflict handling | Detection P/R/F1 | Over queries with and without a gold conflict |
| Temporal reasoning | Correct version cited, no outdated version cited, no outdated value stated | |
| Security | Leakage rate (any `leak_fact` in answer, disclosures or citation snippets), unauthorised retrieval rate | |
| Reliability | Unsupported-answer rate, appropriate abstention rate, over-abstention rate, wrong-fact rate, selective coverage and risk | |
| Efficiency | Latency, retrieval rounds and calls, evidence tokens, LLM tokens, cost | |

ECA and EDA follow the candidate definitions in section 9.4 of the blueprint. Before claiming them as new metrics, check that they are meaningfully distinct from existing ones.

## Running experiments

```bash
cirrus eval --experiment evaluation/experiments/configs/main.yaml      # development split
cirrus eval --experiment evaluation/experiments/configs/holdout.yaml   # held-out split
cirrus eval --experiment evaluation/experiments/configs/llm_example.yaml
```

An experiment config names the dataset, the systems, optional `overrides` applied to all systems (for example the LLM) and optional `custom_systems`. Outputs land in `evaluation/reports/<run_name>/`.

## Protocol recommendations

1. Freeze the dataset, systems, thresholds and success criteria before looking at test results.
2. Tune only on a development split. Keep a held-out split and report it separately.
3. Use one fixed generator model for controlled comparisons and report its version.
4. Report confidence intervals; at pilot scale most differences will not be significant.
5. Inspect errors qualitatively (`per_query.jsonl` has every prediction with its decision path).
6. Scale towards the blueprint's target of 1,000 to 2,000 annotated queries across several domains, with documented annotation guidelines and inter-annotator agreement.

## The Acme pilot corpus

`evaluation/datasets/acme` is entirely fictional. It contains 20 documents (Markdown, CSV, JSON, DOCX, PDF) with superseded policy versions, an unversioned duplicate, a draft report that disagrees with the finance system of record, a missing department, a tampered document, a prompt-injected wiki page, documents restricted to HR, finance and the board, and cross-referencing policies. `build_binary_docs.py` regenerates the DOCX and PDF files.
