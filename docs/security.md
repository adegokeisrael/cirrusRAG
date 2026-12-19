# Security model

## Principles (from blueprint section 10)

* Authorisation is enforced before evidence reaches the model. Prompt instructions are never the access-control mechanism.
* Access controls apply through ingestion, indexing, retrieval, generation and output.
* Unauthorised information must not appear in citations, summaries, logs or answers.
* Retrieved documents are untrusted data.
* Audit records are sufficient to reproduce decisions without retaining unnecessary sensitive content.

## Controls

| Threat | Control | Where |
|---|---|---|
| User sees content outside their groups | Deny-by-default `access_scope`, tenant match and clearance check | `security/acl.py` |
| Unauthorised chunks retrieved | `AccessFilter` translated into native index filters (Python for in-memory, Qdrant payload filter, OpenSearch `filter` clause) | `indexing/*` |
| Metadata changed after indexing | Chunks re-hydrated with current metadata and re-checked | `KnowledgeBase.hydrate`, `HybridRetriever` |
| Graph expansion reaches restricted neighbours | Explicit permission check on every neighbour | `HybridRetriever._expand` |
| Restricted content in a citation | Final permission gate on every citation; violations logged as security errors | `pipeline.py` |
| Revealing that restricted documents exist | Abstentions use one neutral sentence for every case; disclosures only mention documents the user may see | `generation/generator.py` |
| Prompt injection in sources | Pattern-based guard quarantines flagged items; evidence delimited and escaped; system prompt states evidence is data; claim verification on output | `security/injection.py`, `generation/` |
| Hallucinated or altered figures | Arithmetic in code; claim verification of numbers and citations; deterministic fallback | `generation/verifier.py` |
| Tampered or corrupted sources | Content hash compared with `expected_hash`; failed items excluded and disclosed | `ingestion/pipeline.py`, `evidence/engine.py` |
| Cross-tenant access | Tenant in every filter; admin actions limited to own tenant | `security/acl.py`, `api/app.py` |
| Debug data exposure | Debug output only for admins and only if `security.allow_debug` is true | `api/app.py` |
| Sensitive data in logs | Audit stores evidence IDs and a query hash, not text, by default | `observability/` |
| Credential exposure | Secrets via environment variables; hashed API keys supported | `config.py`, `security/auth.py` |

Access control is deliberately **not** an ablation option. Every baseline in the evaluation enforces it, and the harness measures leakage for all of them.

## Known gaps

* The injection guard is heuristic. Treat it as one layer; for high-risk deployments add a classifier and keep claim verification on.
* Lexical verification does not prove entailment. Add an NLI or LLM-judge verifier behind `ClaimVerifier` for stronger guarantees.
* There is no built-in rate limiting; apply it at your gateway.
* Response caching is not implemented. If you add it, key the cache on the principal's effective access filter, never on the question alone.
* Embeddings can leak information about their source text. Protect vector stores like the documents themselves.

## Reporting vulnerabilities

See [SECURITY.md](../SECURITY.md).
