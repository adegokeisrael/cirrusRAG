# Contributing

Thank you for helping improve CIRRUS-RAG.

## Setting up

```bash
pip install -e ".[dev]"
make test lint
```

## Ground rules

* **Never weaken access control, audit or verification** to improve a metric. Access control is not an ablation option.
* **Measure changes.** Run `make eval` and include the metric changes in your pull request. Do not tune against the held-out split (`queries_holdout.jsonl`); if you must change it, add a new held-out split and say so.
* **Keep research-critical logic explicit.** The planner, evidence engine, sufficiency controller and metrics should stay plain, testable Python.
* **Keep the default install dependency-free.** New backends and models go behind optional extras with lazy imports.
* **Avoid overclaiming** in documentation. State what was measured, on what data and with what uncertainty.

## Adding things

| To add | Where |
|---|---|
| A document format | `cirrus/parsing/__init__.py` with `@register(".ext")` |
| A source system | A `SourceConnector` in `cirrus/ingestion/connectors.py` or your own package |
| A vector or lexical backend | `cirrus/indexing/` following `qdrant_index.py` or `opensearch_index.py`; it must enforce `AccessFilter` natively |
| An LLM provider | `cirrus/generation/llm.py` implementing `complete(system, user)` |
| A baseline or ablation | `evaluation/baselines/__init__.py` as configuration overrides |
| A metric | `evaluation/metrics/__init__.py` with a unit test |
| A benchmark | A folder under `evaluation/datasets/` with `dataset.yaml`, a manifest and query files |

## Style

Python 3.10+, type hints, `ruff` for linting and formatting, British English in documentation and user-facing text.
