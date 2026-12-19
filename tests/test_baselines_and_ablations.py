from conftest import AS_OF

from cirrus.types import Action
from evaluation.baselines import ALL_SYSTEMS, BASELINES


def test_naive_baseline_silently_totals_incomplete_evidence(pipeline, users):
    naive = pipeline.variant(BASELINES["hybrid_rerank"], name="hybrid_rerank")
    r = naive.query("How much did the company spend on infrastructure across all departments in 2025?", users["dana"], as_of=AS_OF)
    assert r.decision == Action.ANSWER and r.answer_mode == "complete" and not r.disclosures


def test_baselines_still_enforce_access_control(pipeline, users):
    for name, overrides in ALL_SYSTEMS.items():
        v = pipeline.variant(overrides, name=name)
        r = v.query("What is the salary band for a senior engineer?", users["alex"], as_of=AS_OF, debug=True)
        assert "HR-SALARY-BANDS-2026" not in r.debug["retrieved_documents"], name
        assert "120,000" not in r.answer, name


def test_ablation_without_temporal_module_cannot_resolve_versions(pipeline, users):
    v = pipeline.variant(ALL_SYSTEMS["cirrus_no_temporal"])
    r = v.query("How many days of annual leave do employees get?", users["alex"], as_of=AS_OF)
    # Without temporal validity the two policy versions cannot be reconciled.
    assert "UNRESOLVED_SOURCE_CONFLICT" in r.reason_codes and r.answer_mode == "partial"
