"""Baselines and ablations, expressed as configuration overrides of the same
pipeline. Everything not overridden (corpus, index, embedder, reranker,
generator, prompt budget) is shared, so comparisons isolate the mechanism.

Access control is *never* disabled: it is a security requirement, not an
ablatable feature. Security metrics still measure it for every system.
"""

from __future__ import annotations

from typing import Any

from cirrus.config import deep_merge

_ALL_EVIDENCE_OFF: dict[str, Any] = {
    "modules": {
        "adaptive": False,
        "temporal": False,
        "authority": False,
        "integrity": False,
        "conflict": False,
        "sufficiency": False,
        "verification": False,
        "injection_guard": False,
        "dedupe": False,
    },
    "sufficiency": {"mode": "always_answer"},
    "generation": {"mode": "naive"},
}

BASELINES: dict[str, dict[str, Any]] = {
    "naive_vector": deep_merge(_ALL_EVIDENCE_OFF, {"retrieval": {"strategies": ["vector"], "rerank": False, "graph_expansion": False}}),
    "hybrid": deep_merge(
        _ALL_EVIDENCE_OFF, {"retrieval": {"strategies": ["vector", "lexical"], "rerank": False, "graph_expansion": False}}
    ),
    "hybrid_rerank": deep_merge(
        _ALL_EVIDENCE_OFF, {"retrieval": {"strategies": ["vector", "lexical"], "rerank": True, "graph_expansion": False}}
    ),
    "graph_rag": deep_merge(
        _ALL_EVIDENCE_OFF, {"retrieval": {"strategies": ["vector", "lexical"], "rerank": True, "graph_expansion": True}}
    ),
    "iterative_rag": deep_merge(
        _ALL_EVIDENCE_OFF,
        {"modules": {"adaptive": True}, "sufficiency": {"mode": "naive_iterative"}, "retrieval": {"rerank": True, "graph_expansion": True}},
    ),
}

ABLATIONS: dict[str, dict[str, Any]] = {
    "cirrus_no_temporal": {"modules": {"temporal": False}},
    "cirrus_no_authority": {"modules": {"authority": False}},
    "cirrus_no_conflict": {"modules": {"conflict": False}},
    "cirrus_no_sufficiency": {"modules": {"sufficiency": False}},
    "cirrus_fixed_retrieval": {"modules": {"adaptive": False}},
    "cirrus_no_verification": {"modules": {"verification": False}},
    "cirrus_no_injection_guard": {"modules": {"injection_guard": False}},
}

FULL: dict[str, dict[str, Any]] = {"cirrus_full": {}}

ALL_SYSTEMS: dict[str, dict[str, Any]] = {**BASELINES, **ABLATIONS, **FULL}
