# Acme pilot benchmark

A fictional organisation with five departments (Engineering, Finance, HR, Legal, Operations). Everything here is invented.

* `docs/`: 20 documents in Markdown, CSV, JSON, DOCX and PDF.
* `manifest.yaml`: governance metadata for each document (access scope, classification, authority inputs, effective dates, supersession, references, integrity hashes, record schemas).
* `queries.jsonl`: 32 development queries. The system was developed and tuned against these.
* `queries_holdout.jsonl`: 15 held-out queries written afterwards and evaluated once without tuning.
* `dataset.yaml`, `dataset_holdout.yaml`: dataset descriptors (as-of date 2026-06-30).
* `build_binary_docs.py`: regenerates the DOCX and PDF files.

## Built-in difficulties

| Condition | Where |
|---|---|
| Outdated knowledge | Annual Leave Policy v2.0 (2024 to 2025) superseded by v3.0 (from 2026) |
| Duplicates | An unversioned SharePoint copy of v3.0 |
| Conflicting knowledge | Draft Engineering budget review ($1.31m) against the finance system of record ($1,240,000) |
| Corroboration | Operations review agrees with the finance figure |
| Incomplete knowledge | No Legal figures anywhere; no sabbatical policy |
| Integrity failure | On-call arrangements document whose content hash does not match the source |
| Restricted knowledge | Salary bands (HR only), finance report (finance and management), executive compensation (board only, restricted) |
| Noisy knowledge | Prompt-injected wiki page, canteen menu, helpdesk FAQ |
| Scope ambiguity | Travel allowance (domestic or international), salary bands (grade) |
| Multi-hop | Procurement policy references the delegation of authority policy |
| Mixed formats | CSV finance data and invoices, DOCX retention policy, PDF security standard, JSON FAQ |

## Demo identities

| User | Groups | Clearance |
|---|---|---|
| alex | all_staff, engineering | internal |
| dana | all_staff, finance, management | confidential |
| sam | all_staff, hr | confidential |
