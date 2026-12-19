<p align="center">
  <img src="docs/assets/banner.svg" alt="CIRRUS-RAG: evidence-intelligent retrieval for enterprise knowledge" width="100%">
</p>
 
<p align="center">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Licence: Apache 2.0" src="https://img.shields.io/badge/licence-Apache%202.0-2ea44f?style=flat-square">
  <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/deploy-Docker-2496ED?style=flat-square&logo=docker&logoColor=white">
  <img alt="Lint: ruff" src="https://img.shields.io/badge/lint-ruff-D7FF64?style=flat-square&logo=ruff&logoColor=black">
  <img alt="Status: research prototype" src="https://img.shields.io/badge/status-research%20prototype-a78bfa?style=flat-square">
</p>
 
<p align="center">
  <a href="#-quick-start"><b>Quick start</b></a> &nbsp;·&nbsp;
  <a href="#-how-it-works"><b>How it works</b></a> &nbsp;·&nbsp;
  <a href="#-bring-your-own-knowledge"><b>Your own data</b></a> &nbsp;·&nbsp;
  <a href="#-benchmark"><b>Benchmark</b></a> &nbsp;·&nbsp;
  <a href="#-documentation"><b>Docs</b></a>
</p>
 
<br>
 
Most RAG pipelines retrieve the most *similar* text and hand it to a model. In a real organisation that text may be **outdated**, **contradicted** by a more authoritative source, **incomplete**, **tampered with**, laced with **prompt injection**, or simply **not something this user is allowed to see**.
 
**CIRRUS-RAG treats every retrieved passage as evidence.** It asks whether the evidence is authorised, authoritative, current, intact, consistent and sufficient, and only then decides to **answer**, **retrieve more**, **ask for clarification** or **abstain**. Every answer is cited, verified claim by claim, and logged for audit.
 
<br>
 
<p align="center">
  <img src="docs/assets/comparison.svg" alt="The same question answered by a conventional RAG pipeline and by CIRRUS-RAG" width="100%">
</p>
 
<sub>Real output from the bundled demo corpus. The conventional pipeline is a configuration of the same system with the evidence layer switched off, so both share the index and the answer composer.</sub>
 
> [!IMPORTANT]
> **Research prototype, v0.1.** The ingredients (hybrid retrieval, provenance, temporal reasoning, conflict detection, adaptive retrieval, abstention) all have precedents. The candidate contribution is their integration into one evidence-state control mechanism, and that still has to be demonstrated at scale. See [the research notes](docs/research/novelty-and-literature.md).
 
<br>
 
## ✨ Highlights
 
<table>
<tr>
<td width="33%" valign="top">
 
### 🔐 Permission first
Deny-by-default ACLs, tenant isolation and clearance levels, enforced **inside every index**, rechecked on evidence and again on every citation. Never a soft score.
 
</td>
<td width="33%" valign="top">
 
### 🕰️ Knows what is current
Effective dates, supersession and as-of questions. *‘What was the leave entitlement as of 2024?’* cites the 2024 policy, not today's.
 
</td>
<td width="33%" valign="top">
 
### ⚖️ Resolves conflicts openly
Claims are normalised to *(subject, metric, value, unit, period, scope)*, compared, and resolved by explicit rules. Unresolved disagreement is shown, never hidden.
 
</td>
</tr>
<tr>
<td valign="top">
 
### 🧩 Notices what is missing
Questions are decomposed into required elements. A company-wide total with one department missing becomes a clearly labelled **partial** answer.
 
</td>
<td valign="top">
 
### 🛡️ Distrusts its sources
Prompt-injected pages are quarantined, tampered files fail integrity checks, duplicates are collapsed, and drafts carry less weight than approved records.
 
</td>
<td valign="top">
 
### 🧾 Auditable by design
Claim-level citations and verification, reason codes for every decision, a full decision trace and a JSONL audit log that stores no query text by default.
 
</td>
</tr>
<tr>
<td valign="top">
 
### 🔌 Bring your own stack
Qdrant, OpenSearch, PostgreSQL, BGE models, and any OpenAI-compatible, Anthropic or Ollama model. Or none: the default runs with **zero external services**.
 
</td>
<td valign="top">
 
### 📊 Measured, not asserted
Five baselines and seven ablations from one pipeline, with metrics for retrieval, answers, grounding, decisions (EDA), completeness (ECA), conflicts, time, leakage and cost.
 
</td>
<td valign="top">
 
### 🚢 Ready to fork
FastAPI service with a demo UI, CLI, Docker Compose stack, CI workflow, 64 tests and guides for adapting it to your organisation.
 
</td>
</tr>
</table>
 
<br>
 
## 🚀 Quick start
 
```bash
git clone https://github.com/<your-org>/cirrus-rag.git && cd cirrus-rag
pip install -e ".[dev]"
 
cirrus demo          # loads a fictional company and walks through five scenarios
```
 
Ask your own questions as one of the demo users, **alex** (engineer), **dana** (CFO) or **sam** (HR):
 
```bash
cirrus query "How many days of annual leave do employees get?"      --user alex
cirrus query "What was the annual leave entitlement as of 2024?"    --user alex
cirrus query "How much is the daily travel allowance?"              --user alex   # asks you to clarify
cirrus query "What is the salary band for a senior engineer?"       --user alex   # restricted: abstains
```
 
Open the API and demo UI at **http://127.0.0.1:8000**:
 
```bash
cirrus serve
```
 
<details>
<summary><b>🐳 Run with Docker</b></summary>
<br>
 
```bash
# API with in-memory indexes
docker compose up --build
docker compose exec api cirrus ingest evaluation/datasets/acme/manifest.yaml
 
# Full stack: Qdrant + OpenSearch + PostgreSQL + Ollama
CIRRUS_CONFIG=configs/docker-full.yaml docker compose --profile full up --build
```
 
</details>
 
<details>
<summary><b>📡 Call the API</b></summary>
<br>
 
```bash
curl -s localhost:8000/v1/query \
  -H "X-API-Key: demo-dana-key" -H "Content-Type: application/json" \
  -d '{"question": "What was Engineering'\''s infrastructure spend in 2025?"}'
```
 
```jsonc
{
  "decision": "ANSWER",
  "answer_mode": "complete",
  "answer": "The Engineering infrastructure spend in 2025 was USD 1,240,000.",
  "disclosures": ["Conflicting figures were found. Used USD 1,240,000 (...); set aside USD 1,310,000 (...) [AUTHORITY_PRECEDENCE]."],
  "coverage": 1.0,
  "citations": [ ... ],
  "decision_trace": [ ... ],
  "verification": { "passed": true }
}
```
 
Full reference in [docs/api.md](docs/api.md).
 
</details>
 
<details>
<summary><b>🐍 Use it from Python</b></summary>
<br>
 
```python
from cirrus import CirrusPipeline, Principal, load_settings
 
pipe = CirrusPipeline(load_settings())
pipe.ingestion.ingest_manifest("evaluation/datasets/acme/manifest.yaml")
 
dana = Principal(user_id="dana", tenant_id="acme", groups=["all_staff", "finance", "management"], clearance="confidential")
 
res = pipe.query("How much did the company spend on infrastructure across all departments in 2025?", dana)
print(res.decision, res.answer_mode, f"{res.coverage:.0%}")
print(res.answer)
for d in res.disclosures:
    print(" ·", d)
```
 
</details>
 
<br>
 
## 🧠 How it works
 
```mermaid
flowchart LR
    Q(["Question<br/>+ identity"]) --> U["Understand<br/>intent, entities, time,<br/>required elements"]
    U --> P["Plan<br/>strategies, budget"]
    P --> R["Retrieve<br/>vector · BM25 · graph<br/>permission pre-filter"]
    R --> E["Assess evidence<br/>authority · time · integrity<br/>claims · conflicts"]
    E --> S{"Sufficient?"}
    S -- "retrieve more" --> R
    S -- "clarify" --> C(["Clarifying<br/>question"])
    S -- "abstain" --> X(["Explained<br/>abstention"])
    S -- "answer" --> G["Generate<br/>evidence-constrained"]
    G --> V["Verify<br/>claim by claim"]
    V --> O(["Cited answer<br/>+ audit record"])
 
    classDef step fill:#0f172a,stroke:#38bdf8,color:#e2e8f0
    classDef gate fill:#1e1b4b,stroke:#a78bfa,color:#e2e8f0
    classDef out fill:#052e16,stroke:#22c55e,color:#e2e8f0
    class U,P,R,E,G,V step
    class S gate
    class Q,C,X,O out
```
 
### Every passage gets an evidence profile
 
<p align="center">
  <img src="docs/assets/evidence.svg" alt="Evidence profiles for four retrieved passages about annual leave" width="100%">
</p>
 
Permission is a hard gate. For authorised evidence a provisional suitability score combines the other dimensions,
 
$$S(e, q) = w_1 A + w_2 T + w_3 I + w_4 C + w_5 K$$
 
and hard rules (superseded, failed integrity, quarantined, duplicate) apply whatever the score. The weights are configuration and need calibrating on your own annotated data. Every formula and threshold is documented in [docs/evidence-model.md](docs/evidence-model.md).
 
### Then the controller decides
 
<p align="center">
  <img src="docs/assets/decisions.svg" alt="The four actions: answer, retrieve more, clarify, abstain" width="100%">
</p>
 
Coverage is measured against the elements the question actually requires,
 
$$\text{Coverage}(q) = \frac{\text{supported required elements}}{\text{total required elements}}$$
 
so a high similarity score is never mistaken for a sufficient answer.
 
<br>
 
## 🏢 Bring your own knowledge
 
| | Step | Where |
|:-:|---|---|
| **1** | **Describe each source** with governance metadata such as access scope, tenant, classification, source type, approval status, version, effective dates, supersession, references and integrity hash | [manifest example](evaluation/datasets/acme/manifest.yaml) · sidecar files · API · custom connector |
| **2** | **Map permissions from the source system.** The most important step. If source ACLs don't reach `access_scope`, nothing downstream can fix it | [`SourceConnector`](cirrus/ingestion/connectors.py) |
| **3** | **Describe your domain**, meaning the entities you aggregate over, the metrics people ask about and the scope dimensions that change a value | [`configs/domain.yaml`](configs/domain.yaml) |
| **4** | **Agree governance rules** with source owners, covering which types and approval states are authoritative and which systems are systems of record | [`configs/governance.yaml`](configs/governance.yaml) |
| **5** | **Connect identity** through your OIDC or SAML gateway, or hashed API keys | [`docs/security.md`](docs/security.md) |
| **6** | **Choose models and backends** | [`configs/production.example.yaml`](configs/production.example.yaml) |
| **7** | **Evaluate on real questions** before launch, with a held-out split | [`docs/evaluation.md`](docs/evaluation.md) |
 
The full walkthrough, with a connector example and a production checklist, is in **[docs/adapting.md](docs/adapting.md)**.
 
<details>
<summary><b>🧱 Supported formats and backends</b></summary>
<br>
 
| Layer | Options |
|---|---|
| Formats | Markdown · text · HTML · CSV/TSV · JSON/JSONL · XLSX · DOCX · PDF |
| Metadata store | Local JSON · PostgreSQL · SQLite |
| Vector index | In-memory · Qdrant |
| Lexical index | In-memory BM25 · OpenSearch / Elasticsearch-compatible |
| Embeddings | Deterministic hashing (tests) · sentence-transformers (BGE-M3, E5) · OpenAI-compatible endpoint |
| Reranker | None · lexical · BGE cross-encoder |
| Generator | Deterministic extractive · OpenAI-compatible (OpenAI, vLLM, TGI, LM Studio, Together, Groq) · Anthropic · Ollama |
| Identity | API keys (hashed) · identity-gateway headers |
<<<<<<< HEAD
| Observability | Response usage and decision trace · JSONL audit logs · OpenTelemetry |

=======
| Observability | Response usage and decision trace · JSONL audit log · OpenTelemetry |
 
>>>>>>> 18d45d1 (CIRRUS-RAG v0.1.0: evidence-intelligent enterprise RAG reference implementation)
</details>
 
<br>
 
## 📊 Benchmark
 
The repository ships **Acme**, a fictional company: 20 documents in five formats, deliberately seeded with superseded policies, an unversioned duplicate, a draft report that contradicts the ledger, a missing department, a tampered file, a prompt-injected wiki page and documents restricted to HR, finance and the board.
 
<table>
<tr>
<th align="left">System</th>
<th align="center">Development<br><sub>32 queries</sub></th>
<th align="center">Held-out<br><sub>15 queries, run once</sub></th>
<th align="center">Held-out 95% CI</th>
<th align="center">Wrong facts<br><sub>held-out</sub></th>
<th align="center">Leakage</th>
</tr>
<tr><td>Naive vector RAG</td><td align="center">56%</td><td align="center">60%</td><td align="center">33 to 87</td><td align="center">20%</td><td align="center">0%</td></tr>
<tr><td>Hybrid + rerank</td><td align="center">47%</td><td align="center">60%</td><td align="center">33 to 87</td><td align="center">27%</td><td align="center">0%</td></tr>
<tr><td>Iterative RAG</td><td align="center">47%</td><td align="center">53%</td><td align="center">27 to 80</td><td align="center">27%</td><td align="center">0%</td></tr>
<tr><td><b>CIRRUS-RAG</b></td><td align="center"><b>100%</b></td><td align="center"><b>80%</b></td><td align="center">60 to 100</td><td align="center"><b>0%</b></td><td align="center">0%</td></tr>
</table>
 
<sub>Task success: the right decision and, for answers, every expected fact with no wrong ones. Same index, embedder and deterministic answer composer for every system.</sub>
 
> [!WARNING]
> **Read these numbers with care.**
> - The development split was written alongside the system and tuned on, so 100% there only shows the mechanisms work on those cases.
> - The held-out split was written afterwards and run once without tuning. Its confidence intervals overlap with the baselines', so **the difference is not statistically established** at this size.
> - Baselines use a deterministic answerer and may behave differently with a real LLM.
> - Leakage is 0% everywhere because access control is enforced for every system by design.
> - The held-out failures, including one serious one, are listed in [docs/limitations.md](docs/limitations.md).
 
```bash
make eval       # development split  →  evaluation/reports/acme_pilot_main/report.md
make holdout    # held-out split     →  evaluation/reports/acme_holdout/report.md
```
 
<br>
 
## 📚 Documentation
 
| | Guide | What's inside |
|:-:|---|---|
| 🏗️ | [Architecture](docs/architecture.md) | Request lifecycle, modules, extension points, design decisions |
| 🔬 | [Evidence model](docs/evidence-model.md) | Every score, rule, threshold and reason code |
| 🏢 | [Adapting to your enterprise](docs/adapting.md) | Metadata, permissions, domain model, calibration, launch checklist |
| 🔐 | [Security model](docs/security.md) | Threats, controls and known gaps |
| 🚢 | [Deployment](docs/deployment.md) | Configuration, Docker, providers, scaling, observability |
| 📡 | [API reference](docs/api.md) | Endpoints, request and response shapes |
| 📊 | [Evaluation](docs/evaluation.md) | Systems, annotation schema, metrics including ECA and EDA |
| ⚠️ | [Known limitations](docs/limitations.md) | What fails today and why |
| 🎓 | [Research notes](docs/research/novelty-and-literature.md) | Novelty discipline, hypotheses, literature matrix |
 
<details>
<summary><b>🗂️ Repository layout</b></summary>
<br>
 
```text
cirrus-rag/
├── cirrus/
│   ├── api/                  FastAPI service and demo UI
│   ├── ingestion/            pipeline, chunking, connectors
│   ├── parsing/              format parsers
│   ├── indexing/             stores, vector, BM25, Qdrant, OpenSearch, graph, embeddings
│   ├── retrieval/            hybrid search, fusion, reranking, graph expansion
│   ├── query_planning/       analysis, decomposition, adaptive planner
│   ├── evidence/             evidence intelligence engine
│   ├── conflict_resolution/  claim extraction, conflict detection and resolution
│   ├── sufficiency/          coverage and decision policy
│   ├── generation/           LLM clients, prompts, grounded generator, verifier
│   ├── security/             ACL policy, authentication, injection guard
│   ├── observability/        tracing, audit log, cost
│   ├── pipeline.py           the orchestrator, an explicit state machine
│   └── cli.py
├── evaluation/
│   ├── datasets/acme/        corpus, manifest, development and held-out queries
│   ├── baselines/            baselines and ablations as configuration
│   ├── metrics/              retrieval, answers, ECA, EDA, security, efficiency
│   ├── experiments/          runner and experiment configs
│   └── reports/              generated reports
├── configs/                  default, production, docker, domain, governance, principals
├── apps/                     ASGI entry point and demo script
├── docs/                     guides and diagrams
├── notebooks/                quick-start notebook
└── tests/
```
 
</details>
 
<br>
 
## 🛣️ Roadmap
 
- [x] Evidence profiles, conflict resolution and sufficiency control
- [x] Baselines, ablations, ECA and EDA metrics
- [x] API, CLI, Docker, CI
- [ ] Treat implicit organisation-wide questions as aggregations ([limitations](docs/limitations.md))
- [ ] Embedding-based metric and synonym matching
- [ ] Entailment-based claim verification
- [ ] Learned, calibrated sufficiency policy
- [ ] Connectors for SharePoint, Confluence and Google Drive
- [ ] A benchmark of 1,000 or more annotated queries across several domains
 
<br>
 
## 🤝 Contributing
 
Contributions are welcome. Please read **[CONTRIBUTING.md](CONTRIBUTING.md)** first. Access control, audit and verification are never traded for a better score, changes come with benchmark results, and the held-out split is never tuned on. Security issues go through **[SECURITY.md](SECURITY.md)**.
 
<br>
 
<p align="center">
  <sub>Licensed under <a href="LICENSE">Apache 2.0</a> · cite via <a href="CITATION.cff">CITATION.cff</a> · all demo data is fictional</sub>
</p>
 