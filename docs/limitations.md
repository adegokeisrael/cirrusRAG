# Known limitations

This is v0.1. The limitations below are known; several were found by the held-out evaluation and have deliberately not been patched against that split.

## Found on the held-out split

| Query | What happened | Cause | Likely fix |
|---|---|---|---|
| "What did the company spend on infrastructure in 2025?" | Answered with Engineering's figure as if it were the company total. **This is the most serious failure**: a single department's number presented as the whole. | Aggregation is detected only with explicit words such as "total", "across" or "all". An implicit company-wide question became one unscoped slot. | Treat organisation-level subjects with a metric that exists per entity as aggregation; or block an unscoped slot from being filled by an entity-scoped claim. |
| "Can unused leave days be rolled over into next year, and how many?" | Abstained. | "Rolled over" is not a synonym of the carry-over metric in the domain model. | Add synonyms from query logs; consider embedding-based metric matching. |
| "Is the leave tips page right that we get 40 days of leave?" | Abstained. | The question names the quarantined page, so the controller saw the most relevant evidence excluded and gave up rather than answering from the policy. | Answer the underlying metric slot independently of the named source and disclose the quarantine. |

## Design limitations

* **Rule-based query understanding.** Intent, decomposition and slot creation depend on the domain model and simple patterns. Unusual phrasing can produce wrong slots. The optional LLM decomposition hook helps but slot accounting remains rule-based.
* **Claim extraction is shallow.** One quantitative claim per sentence, matched by metric synonyms and units. Complex tables, negation, ranges and conditional statements are not modelled. Ranges ("$120,000 to $150,000") are kept as sentences but only the first figure becomes the claim value.
* **Open slots are judged lexically.** Support for non-numeric questions is IDF-weighted term coverage, which can accept topically similar but non-answering text, and can miss paraphrases.
* **Verification is lexical.** It catches invented numbers and uncited claims, not subtle misstatements. Add an entailment model for stronger guarantees.
* **Hashing embeddings are a placeholder.** They make the system deterministic and dependency-free but are not semantic. Use a real embedding model for real data.
* **Weights and thresholds are uncalibrated.** Defaults were set by hand on the development split.
* **Graph is explicit-only.** Only declared `references` and `supersedes` relations are used.
* **Benchmark scale.** 47 queries over 20 fictional documents are enough for regression testing, not for research conclusions. Some ablations show no difference on this data (for example the injection guard, because the deterministic generator never follows injected instructions; and the conflict module, because temporal exclusion and suitability ranking already select the right values). With an LLM generator and harder data these modules are expected to matter more, but that is a hypothesis to test.
* **No response cache, rate limiting or streaming.**
* **In-memory indexes are per process.** Use the external backends for multi-replica deployments.
