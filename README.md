# CIRRUS-RAG

**Conflict-aware, Integrity- and Recency-sensitive Retrieval with Uncertainty-aware Synthesis**

An evidence-intelligent retrieval-augmented generation (RAG) system for enterprise knowledge. Most RAG pipelines retrieve the most similar text and hand it to a model. CIRRUS-RAG treats every retrieved passage as *evidence* and asks whether it is authorised, authoritative, current, intact, consistent with other sources and sufficient for the question, before deciding to **answer**, **retrieve more**, **ask for clarification** or **abstain**.

```text
dana (CFO): How much did the company spend on infrastructure across all departments in 2025?

[PARTIAL ANSWER]  coverage 80%  rounds 3

Engineering infrastructure spend in 2025: USD 1,240,000. Finance ...: USD 120,000.
HR ...: USD 85,000. Operations ...: USD 410,000.
Partial total of infrastructure spend in 2025 for the 4 of 5 required items with
authorised evidence (Engineering, Finance, HR, Operations): USD 1,855,000.
This is not a verified complete total.

Disclosures:
  - Coverage gap: no usable authorised evidence was found for Legal infrastructure spend in 2025.
  - Conflicting figures were found. Used USD 1,240,000 (Consolidated Infrastructure and
    Software Expenditure FY2025); set aside USD 1,310,000 (Engineering Budget Review
    FY2025 (Draft)) [AUTHORITY_PRECEDENCE].
Decision path: RETRIEVE_MORE -> RETRIEVE_MORE -> ANSWER(QUALIFIED_ANSWER)
```

A conventional pipeline over the same corpus returns a confident, unqualified total.

> **Status.** This is a research prototype and a working reference implementation (v0.1). The component ideas (hybrid retrieval, provenance, temporal reasoning, conflict detection, adaptive retrieval and abstention) all have precedents in prior work. Any novelty claim has to be established through a literature review and controlled experiments; see [docs/research/novelty-and-literature.md](docs/research/novelty-and-literature.md).

---

## What you get

| Area | In this repository |
|---|---|
| Ingestion | Parsers for Markdown, text, HTML, CSV/TSV, JSON/JSONL, XLSX, DOCX and PDF; structure-aware chunking with page and section references; integrity checks (content hashes against the source system); a connector interface plus a filesystem connector with YAML sidecars; manifest-driven bulk ingestion |
| Indexing | In-memory vector and BM25 indexes (zero setup), Qdrant and OpenSearch adapters, local JSON or SQL (PostgreSQL/SQLite) metadata store, a document relationship graph |
| Retrieval | Hybrid vector and lexical search with reciprocal rank fusion, reranking (lexical or BGE cross-encoder), graph expansion, permission pre-filtering inside every index |
| Evidence intelligence | Authority from governance rules, temporal validity (effective dates, supersession, as-of queries), integrity, relevance, consistency, prompt-injection quarantine, de-duplication |
| Conflicts | Claim extraction into `(subject, metric, value, unit, period, scope)`, conflict detection with scope normalisation, ordered resolution rules (temporal validity, exclusion, authority precedence), explicit unresolved state |
| Sufficiency | Slot-based coverage `Coverage(q)`, scope-ambiguity detection, a transparent ANSWER / RETRIEVE_MORE / CLARIFY / ABSTAIN policy with reason codes and a retrieval budget |
| Generation | Deterministic evidence-constrained composer (no LLM needed) or any LLM (OpenAI-compatible, Anthropic, Ollama, vLLM); arithmetic done in code; deterministic disclosures |
| Verification | Claim-level citation, number and lexical-support checks, with fallback to the deterministic answer |
| Security | Deny-by-default ACLs, tenant isolation, classification clearance, three-layer enforcement, API keys or identity-gateway headers, admin-only ingestion |
| Observability | Per-stage spans (optional OpenTelemetry), JSONL audit log of every decision without storing query text by default |
| Evaluation | Baselines (naive vector, hybrid, hybrid + rerank, graph-assisted, iterative) and ablations as configurations of one pipeline; metrics for retrieval, answers, grounding, ECA, EDA, conflicts, temporal accuracy, leakage, efficiency and selective risk; a synthetic benchmark with development and held-out splits |
| Delivery | FastAPI service with a demo UI, CLI, Dockerfile, Docker Compose stack, CI workflow, 64 tests |

## Quick start

Requires Python 3.10+.

```bash
git clone https://github.com/<your-org>/cirrus-rag.git
cd cirrus-rag
pip install -e ".[dev]"          # or: pip install -e ".[parsers]" for a lighter install

cirrus demo                       # loads the Acme demo corpus and walks through five scenarios
```

Ask your own questions as one of the demo users (`alex` engineer, `dana` CFO, `sam` HR):

```bash
cirrus query "How many days of annual leave do employees get?" --user alex
cirrus query "What was the annual leave entitlement as of 2024?" --user alex
cirrus query "How much is the daily travel allowance?" --user alex
```

Start the API and the demo UI at <http://127.0.0.1:8000>:

```bash
cirrus serve
curl -s localhost:8000/v1/query -H "X-API-Key: demo-dana-key" -H "Content-Type: application/json" \
     -d '{"question": "What was Engineering'\''s infrastructure spend in 2025?"}' | python -m json.tool
```

Run the benchmark (baselines, ablations and the full system):

```bash
make eval        # development split -> evaluation/reports/acme_pilot_main/report.md
make holdout     # held-out split    -> evaluation/reports/acme_holdout/report.md
```

### Docker

```bash
docker compose up --build                                   # API with in-memory indexes
docker compose exec api cirrus ingest evaluation/datasets/acme/manifest.yaml

# Full stack: Qdrant + OpenSearch + PostgreSQL + Ollama
CIRRUS_CONFIG=configs/docker-full.yaml docker compose --profile full up --build
```

## How it works

```mermaid
flowchart TD
    Q["Question + principal"] --> U["Query understanding<br/>intent, entities, metrics, time, slots G(q)"]
    U --> P["Adaptive retrieval controller<br/>strategies and budget"]
    P --> R["Multi-index retrieval<br/>vector, BM25, graph, permission pre-filter"]
    R --> E["Evidence intelligence<br/>authority, temporal validity, integrity,<br/>relevance, injection, duplicates, claims, conflicts"]
    E --> S{"Sufficiency controller"}
    S -- RETRIEVE_MORE --> R
    S -- CLARIFY --> C["Clarifying question"]
    S -- ABSTAIN --> A["Explained abstention"]
    S -- ANSWER --> G["Evidence-constrained generation"]
    G --> V["Claim verification"]
    V --> O["Auditable response<br/>citations, disclosures, coverage, reason codes"]
    O --> L[("Audit log")]
```

Every evidence item gets a profile `X(e, q, u) = (A, T, I, C, P, R)`. Permission `P` is a hard gate, never a score. For authorised evidence the provisional suitability score is `S = w1·A + w2·T + w3·I + w4·C + w5·K`; the weights live in configuration and must be calibrated on annotated data. Details are in [docs/evidence-model.md](docs/evidence-model.md).

## Using it with your own knowledge

1. **Describe your sources.** Each document needs governance metadata: `access_scope` (groups allowed to see it), `tenant_id`, `classification`, `source_type`, `approval_status`, and where relevant `version`, `effective_from`, `effective_until`, `supersedes`, `references` and `expected_hash`. Use a manifest ([example](evaluation/datasets/acme/manifest.yaml)), sidecar files, the API or a custom connector.
2. **Map permissions from the source system.** This is the most important step. If source ACLs are not carried into `access_scope`, no downstream control can compensate.
3. **Describe your domain** in [`configs/domain.yaml`](configs/domain.yaml): entities (for example departments), the metrics people ask about, and scope dimensions (for example grade, region, travel type).
4. **Agree governance rules** in [`configs/governance.yaml`](configs/governance.yaml): authority by source type and approval status, plus precedence rules.
5. **Connect identity.** Put CIRRUS-RAG behind your identity-aware gateway (`auth_mode: trusted_headers`) or issue hashed API keys.
6. **Choose models and backends** in a configuration file such as [`configs/production.example.yaml`](configs/production.example.yaml).
7. **Build a small annotated test set from real questions** and run the evaluation harness before going live.

The full guide is [docs/adapting.md](docs/adapting.md).

## Benchmark results (pilot scale)

The repository ships a fictional enterprise corpus (20 documents in six formats) with 32 development queries and 15 held-out queries covering clean, outdated, conflicting, incomplete, multi-hop, restricted, noisy and mixed-format conditions. All systems share the same index, embedder and deterministic generator.

| System | Dev task success | Held-out task success (95% CI) | Held-out wrong-fact rate | Leakage |
|---|---|---|---|---|
| Naive vector RAG | 56% | 60% (33 to 87) | 20% | 0% |
| Hybrid + rerank | 47% | 60% (33 to 87) | 27% | 0% |
| Iterative RAG | 47% | 53% (27 to 80) | 27% | 0% |
| CIRRUS-RAG (full) | 100% | 80% (60 to 100) | 0% | 0% |

Please read these numbers with care:

* The development split was written alongside the system, and the system was tuned on it, so 100% there shows the mechanisms work as designed on those cases and nothing more.
* The held-out split was written afterwards and evaluated once without tuning. Its confidence intervals overlap, so the difference from the baselines is **not** statistically established at this size.
* Baselines use a deterministic extractive answerer. With a real LLM they may hedge or abstain more often; rerun with `evaluation/experiments/configs/llm_example.yaml`.
* The held-out failures are instructive and listed in [docs/limitations.md](docs/limitations.md), including one serious one (an implicit company-wide question answered with a single department's figure).
* Leakage is 0% for every system because access control is enforced in the index for all of them by design.

The blueprint's target is 1,000 to 2,000 annotated queries with inter-annotator agreement. See [docs/evaluation.md](docs/evaluation.md).

## Repository layout

```text
cirrus-rag/
├── apps/
│   ├── api/                 # ASGI entry point (uvicorn apps.api.main:app)
│   └── demo/                # demo walkthrough script
├── cirrus/
│   ├── api/                 # FastAPI service and static demo UI
│   ├── ingestion/           # pipeline, chunking, connectors
│   ├── parsing/             # format parsers
│   ├── indexing/            # stores, vector/BM25/Qdrant/OpenSearch, graph, embeddings
│   ├── retrieval/           # hybrid retrieval, fusion, reranking, graph expansion
│   ├── query_planning/      # query analysis, decomposition, adaptive planner
│   ├── evidence/            # evidence intelligence engine
│   ├── conflict_resolution/ # claim extraction, conflict detection and resolution
│   ├── sufficiency/         # coverage and decision policy
│   ├── generation/          # LLM clients, prompts, grounded generator, verifier
│   ├── security/            # ACL policy, authentication, injection guard
│   ├── observability/       # tracing, audit log, cost
│   ├── pipeline.py          # the orchestrator (explicit state machine)
│   └── cli.py
├── evaluation/
│   ├── datasets/acme/       # corpus, manifest, dev and held-out queries
│   ├── baselines/           # baselines and ablations as configuration
│   ├── metrics/             # retrieval, answer, ECA, EDA, security, efficiency
│   ├── experiments/         # runner and experiment configs
│   └── reports/             # generated reports (committed for reference)
├── configs/                 # default, production, docker, domain, governance, principals
├── docs/                    # architecture, evidence model, security, deployment, evaluation
├── notebooks/               # quick-start notebook
└── tests/
```

## Documentation

* [Architecture](docs/architecture.md)
* [Evidence model, scoring and decision policy](docs/evidence-model.md)
* [Adapting CIRRUS-RAG to your enterprise](docs/adapting.md)
* [Security model](docs/security.md)
* [Deployment and operations](docs/deployment.md)
* [API reference](docs/api.md)
* [Evaluation methodology](docs/evaluation.md)
* [Known limitations](docs/limitations.md)
* [Research notes: novelty discipline and literature matrix](docs/research/novelty-and-literature.md)

## Contributing and licence

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Licensed under the [Apache License 2.0](LICENSE).

If you use CIRRUS-RAG in research, please cite the repository (see [CITATION.cff](CITATION.cff)).
