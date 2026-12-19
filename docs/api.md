# API reference

Interactive OpenAPI docs are served at `/docs` when the API is running.

All `/v1` endpoints need a principal: `X-API-Key` in `api_key` mode, or gateway headers in `trusted_headers` mode.

## `POST /v1/query`

```json
{ "question": "What was Engineering's infrastructure spend in 2025?", "as_of": "2026-06-30" }
```

`as_of` is optional (defaults to today). `debug: true` is honoured only for administrators when `security.allow_debug` is enabled.

Response (abridged):

```json
{
  "query_id": "Q_3f2a9c1b7d4e",
  "decision": "ANSWER",
  "answer_mode": "complete",
  "answer": "The Engineering infrastructure spend in 2025 was USD 1,240,000.",
  "claims": [{"text": "...", "evidence_ids": ["FIN-EXP-FY2025::c0000"], "kind": "fact", "supported": true}],
  "citations": [{"evidence_id": "FIN-EXP-FY2025::c0000", "document_id": "FIN-EXP-FY2025", "title": "...", "version": null, "snippet": "..."}],
  "disclosures": ["Conflicting figures were found. Used USD 1,240,000 (...); set aside USD 1,310,000 (...) [AUTHORITY_PRECEDENCE]."],
  "reason_codes": ["SUFFICIENT_EVIDENCE"],
  "coverage": 1.0,
  "missing": [],
  "conflicts": [{"conflict_id": "CONFLICT_1A2B3C4D", "status": "resolved", "resolution_rule": "AUTHORITY_PRECEDENCE"}],
  "clarification_options": [],
  "verification": {"checked": true, "supported_claims": 1, "unsupported_claims": 0, "passed": true},
  "decision_trace": [{"round": 0, "action": "ANSWER", "coverage": 1.0, "reason_codes": ["SUFFICIENT_EVIDENCE"]}],
  "usage": {"retrieval_rounds": 1, "retrieval_calls": 1, "evidence_tokens": 210, "latency_ms": 6.1}
}
```

| `decision` | `answer_mode` | Meaning |
|---|---|---|
| `ANSWER` | `complete` | All required elements strongly supported |
| `ANSWER` | `partial` | Qualified answer; see `missing` and `disclosures` |
| `CLARIFY` | | See `clarification_options` |
| `ABSTAIN` | | See `reason_codes` |

## `GET /v1/documents`

Documents the caller may access, with version, effective dates, supersession and integrity status.

## `POST /v1/ingest` (administrators)

Multipart form with `file` and `metadata` (a JSON string). `metadata.access_scope` is required.

```bash
curl -X POST localhost:8000/v1/ingest -H "X-API-Key: demo-admin-key" \
  -F file=@policy.pdf \
  -F 'metadata={"document_id":"HR-POL-9","title":"Expenses Policy","access_scope":["all_staff"],
                "source_type":"official_policy","approval_status":"approved","version":"2.0",
                "effective_from":"2026-01-01","supersedes":["HR-POL-8"]}'
```

## Other endpoints

| Method and path | Who | Purpose |
|---|---|---|
| `GET /health` | anyone | Liveness |
| `GET /v1/me` | any principal | Resolved identity |
| `DELETE /v1/documents/{id}` | administrators | Remove a document from all indexes |
| `GET /v1/audit/{query_id}` | administrators | Audit record for a query in the caller's tenant |
| `GET /v1/stats` | administrators | Index statistics, embedder and model |

## Python

```python
from cirrus import CirrusPipeline, Principal, load_settings

pipe = CirrusPipeline(load_settings())
pipe.ingestion.ingest_manifest("evaluation/datasets/acme/manifest.yaml")
user = Principal(user_id="dana", tenant_id="acme", groups=["all_staff", "finance", "management"], clearance="confidential")
res = pipe.query("How much did the company spend on infrastructure across all departments in 2025?", user)
print(res.decision, res.answer_mode, res.answer)
```
