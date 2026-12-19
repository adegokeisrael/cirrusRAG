# Changelog

## 0.1.0 (December 2026)

First public version of the reference implementation.

* Evidence-intelligent pipeline with adaptive retrieval, evidence profiling, claim-level conflict detection and resolution, sufficiency-based ANSWER / RETRIEVE_MORE / CLARIFY / ABSTAIN decisions, evidence-constrained generation and claim verification.
* Parsers for Markdown, text, HTML, CSV/TSV, JSON/JSONL, XLSX, DOCX and PDF.
* In-memory, Qdrant and OpenSearch indexes; local and SQL metadata stores.
* OpenAI-compatible, Anthropic and Ollama LLM clients plus a deterministic extractive generator.
* FastAPI service with demo UI, CLI, Docker Compose stack and CI.
* Evaluation harness with five baselines, seven ablations, ECA and EDA metrics, and the Acme pilot benchmark (32 development and 15 held-out queries).
