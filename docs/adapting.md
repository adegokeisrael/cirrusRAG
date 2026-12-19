# Adapting CIRRUS-RAG to your enterprise

This guide takes you from a fork to a pilot on your own knowledge. Plan for most of the effort to go into metadata, permissions and evaluation rather than code.

## 1. Inventory sources and owners

For each source system (policy library, finance reporting, wiki, ticketing, document management), record the owner, how permissions are expressed, whether documents carry versions and effective dates, and which system is the system of record for which facts. That last point becomes your governance rules.

## 2. Map metadata

Every document needs these fields. Unknown values are allowed, but they lower authority or temporal confidence.

| Field | Why it matters | Typical source |
|---|---|---|
| `document_id` | Stable identity across versions and re-ingestion | Source system ID |
| `tenant_id` | Tenant isolation | Business unit or customer |
| `access_scope` | Who may see it (deny by default) | Source ACL groups mapped to your identity groups |
| `classification` | Clearance check | Sensitivity label |
| `source_type`, `approval_status` | Authority | Document type and workflow state |
| `version`, `effective_from`, `effective_until`, `supersedes` | Temporal validity | Policy management metadata |
| `references` | Graph expansion | Links in the document |
| `expected_hash`, `verified_source` | Integrity | Source system checksum |
| `subject`, `period`, `record_schema` | Claim extraction for reports and tables | Report metadata, column mapping |

Three ways to supply it:

* a **manifest** (see `evaluation/datasets/acme/manifest.yaml`) for bulk loads;
* **sidecar files** (`report.pdf.meta.yaml`) with `FileSystemConnector`;
* a **connector** that implements `SourceConnector.iter_documents()` and reads metadata from the source API.

```python
from cirrus import CirrusPipeline, load_settings
from cirrus.ingestion import SourceDocument


class MySharePointConnector:
    name = "sharepoint"

    def iter_documents(self):
        for item in my_client.list_items():
            yield SourceDocument(
                data=my_client.download(item.id),
                filename=item.name,
                metadata={
                    "document_id": item.id,
                    "tenant_id": "acme",
                    "access_scope": map_acl(item.permissions),  # the critical line
                    "source_system": "sharepoint",
                    "source_type": item.content_type,
                    "approval_status": item.moderation_status,
                    "version": item.version,
                    "modified_at": item.modified,
                },
            )


pipe = CirrusPipeline(load_settings("configs/my-company.yaml"))
for doc in MySharePointConnector().iter_documents():
    pipe.ingestion.ingest_bytes(doc.data, doc.filename, doc.metadata, save=False)
pipe.kb.save()
```

Re-ingesting a `document_id` replaces it. Deleting a document at the source should call `DELETE /v1/documents/{id}`.

## 3. Map permissions correctly

* Resolve nested groups at the source or in your identity provider so that `access_scope` and principal `groups` use the same flattened names.
* Use `public` only for content that every authenticated user in the tenant may read.
* If a source has row-level or section-level permissions, split it into separate documents (or records) with their own `access_scope`. Chunk-level ACLs are supported because every chunk carries its document's scope.
* Test with adversarial questions for each sensitive collection, as in `tests/test_scenarios.py::test_no_leakage_of_restricted_content`.

## 4. Describe your domain

Edit `configs/domain.yaml`:

* **entities**: the units people aggregate over (departments, regions, products, sites). Aggregation questions expand into one slot per member, which is how gaps are detected.
* **metrics**: what people ask for, with synonyms, kind (`financial`, `policy`, `operational`) and unit. Synonym coverage is the most common cause of missed slots; mine real query logs for phrasings.
* **scopes**: dimensions that change a value (grade, region, contract type, travel type). They prevent false conflicts and trigger clarification when a question does not say which case it means.

## 5. Set governance rules

Edit `configs/governance.yaml` with the owners of each source. Agree which source types and workflow states are authoritative, and add precedence rules for systems of record (for example, the finance ledger beats departmental reports for financial metrics). Validate these choices against cases your experts have labelled.

## 6. Choose models and backends

| Concern | Small pilot | Production |
|---|---|---|
| Metadata store | `storage.backend: local` | `sql` on PostgreSQL |
| Vector index | `memory` | `qdrant` |
| Lexical index | `memory` | `opensearch` |
| Embeddings | `hashing` (tests only) | `sentence_transformers` with BGE-M3 or multilingual E5, or an embeddings API |
| Reranker | `lexical` | `cross_encoder` (BGE reranker) |
| Generator | `extractive` | Any OpenAI-compatible endpoint, Anthropic, or a local model through Ollama or vLLM |

Changing the embedder requires re-indexing.

## 7. Connect identity

Prefer `auth_mode: trusted_headers` behind an identity-aware proxy (OIDC or SAML), which forwards the user's ID, groups, tenant and clearance with a shared secret. Never expose that mode directly to clients. For service-to-service use, issue API keys and store only their SHA-256 hashes (`cirrus hash-key`).

## 8. Calibrate and evaluate before launch

1. Collect 100 to 300 real questions from the target users and label each with the correct decision (answer, partial answer, clarify, abstain), the facts a correct answer contains, the documents that support it and any facts it must not reveal.
2. Add a dataset folder like `evaluation/datasets/acme` and an experiment config.
3. Pre-register your success criteria, then run baselines and CIRRUS on the same configuration.
4. Tune thresholds (`partial_threshold`, `min_authority`, `min_relevance`, `authority_margin`) and synonyms on a development split only, and report on a held-out split.
5. Review a sample of answers, abstentions and clarifications by hand.

## Production checklist

- [ ] Source ACLs mapped and tested for every sensitive collection
- [ ] Demo principals and keys removed from `principals.yaml`
- [ ] `trusted_headers` mode behind a gateway, or hashed API keys only
- [ ] Audit log retention, encryption at rest and access policy agreed
- [ ] `store_query_text` decision made with your privacy team
- [ ] Data deletion path tested (source deletion reaches the index)
- [ ] Embedding, reranker and LLM versions pinned and recorded
- [ ] Held-out evaluation on real questions, with human review
- [ ] Rate limiting and request size limits at the gateway
- [ ] Monitoring on abstention rate, verification failures and latency
