import json

import yaml

from evaluation.metrics import decision_report, fact_present, mrr, ndcg_at_k, recall_at_k, token_f1


def test_retrieval_metrics():
    assert recall_at_k(["a", "b", "c"], {"b", "z"}, 2) == 0.5
    assert mrr(["x", "b"], {"b"}) == 0.5
    assert ndcg_at_k(["b"], {"b"}, 10) == 1.0
    assert recall_at_k(["a"], set(), 5) is None


def test_fact_matching_and_f1():
    assert fact_present("1,310,000", "It was $1.31 million.")
    assert fact_present("Chief Financial Officer", "the chief financial officer approves")
    assert not fact_present("20", "25 days")
    assert token_f1("25 days per year", "25 days per year") == 1.0


def test_eda_cost_penalises_unsupported_answers():
    rep = decision_report(["ABSTAIN", "ANSWER"], ["ANSWER", "ANSWER"])
    assert rep["accuracy"] == 0.5 and rep["mean_cost"] == 2.5


def test_experiment_runner_end_to_end(tmp_path, settings):
    from evaluation.experiments.run import run

    cfg = tmp_path / "exp.yaml"
    cfg.write_text(
        yaml.safe_dump(
            {
                "run_name": "t",
                "dataset": "evaluation/datasets/acme/dataset.yaml",
                "output_dir": str(tmp_path),
                "systems": ["hybrid_rerank", "cirrus_full"],
            }
        )
    )
    out = run(str(cfg))
    res = json.loads((tmp_path / "t" / "results.json").read_text())["results"]
    assert set(res) == {"hybrid_rerank", "cirrus_full"}
    assert res["cirrus_full"]["security"]["leakage_rate"] == 0.0
    assert res["cirrus_full"]["task_success"] > res["hybrid_rerank"]["task_success"]
    assert (tmp_path / "t" / "report.md").exists() and out["meta"]["n_queries"] == 32
