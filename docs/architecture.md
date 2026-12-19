# Architecture

CIRRUS-RAG is a modular Python system. The research-critical parts (retrieval controller, evidence representation, sufficiency policy and evaluation logic) are plain, independently testable classes rather than steps hidden inside an orchestration framework. The orchestrator in `cirrus/pipeline.py` is an explicit loop that can be read top to bottom.

## Request lifecycle

| Step | Blueprint stage | Module | Output |
|---|---|---|---|
| 1 | Query intake and identity | `security/auth.py`, `security/acl.py` | `Principal`, `AccessFilter` |
| 2 | Query understanding | `query_planning/analyser.py` | `QueryAnalysis` with intent, entities, metrics, period, as-of date, scopes and required slots `G(q)` |
| 3 | Retrieval planning | `query_planning/planner.py` | `RetrievalPlan` (strategies, top-k, rounds, rerank, graph, decomposition) |
| 4 | Multi-source acquisition | `retrieval/hybrid.py` | `EvidenceItem` list (permission pre-filtered in every index) |
| 5 | Evidence normalisation | `indexing/knowledge_base.py` (`hydrate`) | items carrying current document metadata |
| 6 | Evidence intelligence | `evidence/engine.py`, `conflict_resolution/` | `EvidenceProfile` per item, `Claim` list, `Conflict` list |
| 7 | Sufficiency assessment | `sufficiency/controller.py` | `DecisionRecord` (action, coverage, slot status, reason codes, next queries) |
| 8 | Evidence-constrained generation | `generation/generator.py` | answer claims, disclosures, evidence package |
| 9 | Post-generation verification | `generation/verifier.py` | `VerificationReport`, filtered claims |
| 10 | Audit and telemetry | `observability/` | spans, JSONL audit record |

Steps 4 to 7 repeat while the controller returns `RETRIEVE_MORE` and budget remains. Each round's queries come from the controller (targeted sub-queries for unsupported slots, or requests for an authoritative source when support is weak or contested) and a query is never repeated, so further rounds only happen when there is a plausible benefit.

## Modules

| Module | Responsibility | Extension point |
|---|---|---|
| Enterprise ingestion engine (`ingestion/`, `parsing/`) | Parse, normalise, verify integrity, chunk, index | `SourceConnector` protocol; `parsing.register` decorator for new formats |
| Multi-index retrieval engine (`indexing/`, `retrieval/`) | Vector, lexical and graph retrieval, fusion, reranking | Implement the `search`/`add`/`delete_documents` methods of an index; `Reranker` protocol |
| Adaptive retrieval controller (`query_planning/`) | Intent, decomposition, strategy and budget | Optional LLM decomposition hook (`llm.use_for_query_analysis`) |
| Evidence intelligence engine (`evidence/`, `conflict_resolution/`) | Authority, temporal validity, integrity, relevance, consistency, conflicts | Governance YAML; domain model YAML; `ClaimExtractor` |
| Evidence sufficiency engine (`sufficiency/`) | Coverage, ambiguity, decision policy | Thresholds in config; replace `decide` with a learned policy |
| Grounded generation engine (`generation/`) | Compose answers, disclosures, LLM integration, verification | `LLMClient` protocol; verifier interface |
| Evaluation and observability (`evaluation/`, `observability/`) | Metrics, experiments, traces, audit | New datasets, metrics and systems as configuration |

## Design decisions

**One pipeline, many systems.** Baselines and ablations are configuration overrides of the same pipeline (`evaluation/baselines`). They share the corpus, index, embedder, reranker, generator and prompt budget, so measured differences come from the mechanism under test.

**Deterministic by default.** With the `extractive` generator and `hashing` embedder the system needs no external service and produces identical results on every run. That makes tests and regression benchmarks reliable. Swap in real models through configuration.

**Arithmetic and disclosures in code.** Totals are computed in Python. Conflict, coverage and version disclosures are produced deterministically and attached outside the model's output, so an LLM cannot drop or alter them.

**Current metadata wins.** Chunks are re-hydrated with the latest document metadata at query time. Supersession, approval or access changes take effect without re-embedding.

**Graph-lite.** The relationship graph uses explicit metadata (`references`, `supersedes`). The blueprint recommends keeping graph retrieval only where experiments show it adds value; the `graph_rag` baseline lets you measure that.

## Data model

All objects are Pydantic models in `cirrus/types.py`. The most important are:

* `DocumentMetadata`: provenance, authority inputs, temporal validity, access scope, integrity.
* `EvidenceItem` and `EvidenceProfile`: an item's scores, temporal status, exclusion reasons and flags.
* `Claim`: a normalised, comparable statement `(subject, metric, value, unit, period, scopes)`.
* `Conflict`: grouped disagreeing claims with status, winner and the rule that decided.
* `DecisionRecord`: action, answer mode, coverage, slot status, reason codes, remaining budget.
* `CirrusResponse`: everything returned to the caller, including the decision trace.
