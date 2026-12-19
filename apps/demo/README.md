# Demo

Two ways to see CIRRUS-RAG working on the fictional Acme corpus:

* **Terminal:** `cirrus demo` (or `python apps/demo/run_scenarios.py`) runs five scenarios: the CFO's incomplete company-wide total, the same question from a user without finance access, an outdated policy alongside a prompt-injected wiki page, an ambiguous allowance and a restricted salary band.
* **Browser:** `cirrus ingest evaluation/datasets/acme/manifest.yaml && cirrus serve`, then open <http://127.0.0.1:8000>. Pick an identity, ask a question or click a sample, and inspect the decision, disclosures, evidence and decision trace.

Demo identities: `alex` (engineer), `dana` (chief financial officer), `sam` (HR partner), `admin` (knowledge administrator). Their API keys are in `configs/principals.yaml` and are for local use only.
