# Deployment and operations

## Configuration

Settings come from YAML (`CIRRUS_CONFIG`, default `configs/default.yaml`). A file can `extends:` another, and any string can reference environment variables as `${VAR}` or `${VAR:-default}`.

| File | Purpose |
|---|---|
| `configs/default.yaml` | Zero-dependency local mode |
| `configs/production.example.yaml` | PostgreSQL, Qdrant, OpenSearch, BGE models, Ollama or hosted LLM, gateway authentication, OpenTelemetry |
| `configs/docker-full.yaml` | The full Docker Compose stack with demo keys |
| `configs/domain.yaml` | Entities, metrics, scopes |
| `configs/governance.yaml` | Authority and precedence |
| `configs/principals.yaml` | Demo identities and API keys (replace in production) |

## Docker

```bash
docker compose up --build                       # API only, in-memory indexes, data in a volume
docker compose exec api cirrus ingest evaluation/datasets/acme/manifest.yaml

CIRRUS_CONFIG=configs/docker-full.yaml docker compose --profile full up --build
docker compose exec ollama ollama pull qwen2.5:7b-instruct   # if using Ollama
```

Build-time extras are set with `--build-arg EXTRAS="parsers,qdrant,opensearch,postgres,embeddings,otel"`. The `embeddings` extra pulls in PyTorch and makes the image much larger.

## LLM providers

| Provider | Settings |
|---|---|
| None (deterministic) | `provider: extractive` |
| OpenAI or any OpenAI-compatible server (vLLM, TGI, LM Studio, Together, Groq, Azure through a compatible proxy) | `provider: openai`, `model`, `base_url`, `api_key` |
| Ollama | `provider: ollama`, `model`, optional `base_url` (default `http://localhost:11434/v1`) |
| Anthropic | `provider: anthropic`, `model`, `api_key` |

Set `cost_per_1k_prompt` and `cost_per_1k_completion` to track spend per query in responses and the audit log.

## Scaling

* The API is stateless apart from the knowledge base. With `storage.backend: sql`, Qdrant and OpenSearch, run several API replicas behind a load balancer.
* With in-memory indexes each replica holds its own copy, rebuilt from the store at start-up. That is fine for small corpora and read-heavy use; run ingestion through one replica and restart others, or move to the external backends.
* Ingestion of large corpora is best run as a batch job with the CLI or a connector script, with `save=False` per document and one `kb.save()` at the end.

## Observability

* Responses include `usage` (rounds, retrieval calls, evidence tokens, LLM tokens, cost, latency) and the full `decision_trace`.
* The audit log (`audit.path`) has one JSON line per query: principal, decision path, reason codes, evidence IDs and versions, conflicts, verification result, model and embedder, module configuration, usage and span timings.
* Set `observability.otel: true` and install the `otel` extra to emit spans through OpenTelemetry; configure the exporter with the standard `OTEL_*` environment variables.

Useful operational signals: abstention and clarification rates by collection (a sudden rise often means a broken connector or ACL mapping), verification failure rate (prompt or model regressions), retrieval rounds per query (cost) and the share of answers relying on low-authority sources.

## Backups and retention

Back up the metadata store and the vector and lexical indexes together, or treat the indexes as rebuildable from the store. Define audit log retention with your privacy and compliance teams; by default the log holds no question text or evidence content.
