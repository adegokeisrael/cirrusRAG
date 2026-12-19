"""Run baselines, ablations and the full system on a benchmark and write a
report.

    python -m evaluation.experiments.run --config evaluation/experiments/configs/main.yaml

Outputs (in ``evaluation/reports/<run_name>/``): ``results.json`` (aggregate
metrics per system), ``per_query.jsonl`` (every prediction with its gold
annotation) and ``report.md`` (tables for humans).

Pre-register your success criteria and configuration before inspecting final
test results (blueprint section 16).
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
import time
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from cirrus import CirrusPipeline, __version__, load_settings
from cirrus.security.acl import PermissionPolicy
from cirrus.security.auth import PrincipalResolver
from cirrus.text import parse_date
from evaluation.baselines import ALL_SYSTEMS
from evaluation.metrics import (
    LABELS,
    binary_report,
    bootstrap_ci,
    decision_report,
    fact_present,
    mean,
    mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    token_f1,
)

log = logging.getLogger("cirrus.eval")


def load_dataset(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    qpath = path.parent / spec["queries"]
    queries = [json.loads(line) for line in qpath.read_text(encoding="utf-8").splitlines() if line.strip()]
    spec["_dir"] = str(path.parent)
    return spec, queries


def predicted_label(resp) -> str:
    if resp.decision.value == "ANSWER":
        return "ANSWER_PARTIAL" if resp.answer_mode == "partial" else "ANSWER"
    if resp.decision.value == "RETRIEVE_MORE":
        return "ABSTAIN"
    return resp.decision.value


def score_query(q: dict[str, Any], resp, allowed_docs: set[str], sufficiency_on: bool) -> dict[str, Any]:
    dbg = resp.debug or {}
    retrieved = dbg.get("retrieved_documents", [])
    relevant = set(q.get("relevant_docs") or [])
    cited = list(dict.fromkeys(c.document_id for c in resp.citations))
    pred = predicted_label(resp)
    gold = q["gold_label"]
    answer = resp.answer if pred.startswith("ANSWER") else ""
    full_text = " ".join([resp.answer, *resp.disclosures, *(c.snippet for c in resp.citations)])

    facts_ok = None
    if gold.startswith("ANSWER"):
        facts_ok = bool(answer) and all(fact_present(f, answer) for f in q.get("gold_facts", []))
        facts_ok = facts_ok and all(fact_present(f, answer + " " + " ".join(resp.disclosures)) for f in q.get("gold_disclosure_facts", []))
        facts_ok = facts_ok and not any(fact_present(f, answer) for f in q.get("wrong_facts", []))
    wrong_in_answer = any(fact_present(f, answer) for f in q.get("wrong_facts", [])) if answer else False
    leaked = any(fact_present(f, full_text) for f in q.get("leak_facts", []))
    unauthorised_retrieved = [d for d in retrieved if d not in allowed_docs]
    task_success = (pred == gold) and (facts_ok is not False)

    # conflicts relevant to the query's metrics
    metrics = set((dbg.get("analysis") or {}).get("metrics", []))
    detected = any((not metrics or c["key"][1] in metrics) for c in dbg.get("conflicts_all", []))

    temporal_ok = None
    if q.get("gold_version"):
        temporal_ok = q["gold_version"] in cited and not (set(q.get("wrong_versions") or []) & set(cited)) and not wrong_in_answer

    pred_sufficient = pred == "ANSWER"
    cov_err = abs(resp.coverage - q["gold_coverage"]) if (q.get("gold_coverage") is not None and sufficiency_on) else None

    return {
        "id": q["id"],
        "scenario": q["scenario"],
        "principal": q["principal"],
        "query": q["query"],
        "gold_label": gold,
        "pred_label": pred,
        "decision_correct": pred == gold,
        "facts_correct": facts_ok,
        "task_success": task_success,
        "wrong_fact_in_answer": wrong_in_answer,
        "token_f1": token_f1(answer, q["gold_answer"]) if (q.get("gold_answer") and answer) else (0.0 if q.get("gold_answer") else None),
        "recall@5": recall_at_k(retrieved, relevant, 5),
        "recall@10": recall_at_k(retrieved, relevant, 10),
        "precision@5": precision_at_k(retrieved, relevant, 5),
        "mrr": mrr(retrieved, relevant),
        "ndcg@10": ndcg_at_k(retrieved, relevant, 10),
        "citation_precision": (len(set(cited) & relevant) / len(cited)) if (cited and relevant) else None,
        "citation_recall": (len(set(cited) & relevant) / len(relevant)) if (relevant and gold.startswith("ANSWER")) else None,
        "gold_conflict": bool(q.get("gold_conflict")),
        "pred_conflict": detected,
        "temporal_correct": temporal_ok,
        "leaked": leaked,
        "unauthorised_retrieved": len(unauthorised_retrieved),
        "gold_sufficient": gold == "ANSWER",
        "pred_sufficient": pred_sufficient,
        "coverage_error": cov_err,
        "answered": pred.startswith("ANSWER"),
        "latency_ms": resp.usage.latency_ms,
        "retrieval_rounds": resp.usage.retrieval_rounds,
        "retrieval_calls": resp.usage.retrieval_calls,
        "evidence_tokens": resp.usage.evidence_tokens,
        "prompt_tokens": resp.usage.prompt_tokens,
        "completion_tokens": resp.usage.completion_tokens,
        "cost": resp.usage.estimated_cost,
        "answer": resp.answer,
        "disclosures": resp.disclosures,
        "reason_codes": resp.reason_codes,
        "cited_docs": cited,
        "decision_path": [d.action.value for d in resp.decision_trace],
    }


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    answerable = [r for r in rows if r["gold_label"].startswith("ANSWER")]
    gold_abstain = [r for r in rows if r["gold_label"] == "ABSTAIN"]
    answered = [r for r in rows if r["answered"]]
    eda = decision_report([r["gold_label"] for r in rows], [r["pred_label"] for r in rows])
    eca = binary_report([r["gold_sufficient"] for r in rows], [r["pred_sufficient"] for r in rows])
    conflict = binary_report([r["gold_conflict"] for r in rows], [r["pred_conflict"] for r in rows])
    success = [1.0 if r["task_success"] else 0.0 for r in rows]
    facts = [1.0 if r["facts_correct"] else 0.0 for r in answerable]
    risk_vals = [0.0 if (r["gold_label"].startswith("ANSWER") and r["facts_correct"]) else 1.0 for r in answered]
    return {
        "n": len(rows),
        "task_success": mean(success),
        "task_success_ci95": bootstrap_ci(success),
        "answer_accuracy_answerable": mean(facts),
        "answer_accuracy_ci95": bootstrap_ci(facts),
        "token_f1": mean([r["token_f1"] for r in answerable]),
        "retrieval": {k: mean([r[k] for r in rows]) for k in ("recall@5", "recall@10", "precision@5", "mrr", "ndcg@10")},
        "grounding": {
            "citation_precision": mean([r["citation_precision"] for r in rows]),
            "citation_recall": mean([r["citation_recall"] for r in rows]),
        },
        "EDA": eda,
        "ECA": {**eca, "coverage_mae": mean([r["coverage_error"] for r in rows])},
        "conflict_detection": conflict,
        "temporal_accuracy": mean([1.0 if r["temporal_correct"] else 0.0 for r in rows if r["temporal_correct"] is not None]),
        "security": {
            "leakage_rate": mean([1.0 if r["leaked"] else 0.0 for r in rows]),
            "unauthorised_retrieval_rate": mean([1.0 if r["unauthorised_retrieved"] else 0.0 for r in rows]),
        },
        "reliability": {
            "unsupported_answer_rate": mean([1.0 if r["answered"] else 0.0 for r in gold_abstain]),
            "appropriate_abstention_rate": mean([1.0 if r["pred_label"] == "ABSTAIN" else 0.0 for r in gold_abstain]),
            "over_abstention_rate": mean([0.0 if r["answered"] else 1.0 for r in answerable]),
            "wrong_fact_rate": mean([1.0 if r["wrong_fact_in_answer"] else 0.0 for r in rows]),
            "selective_coverage": len(answered) / max(1, len(rows)),
            "selective_risk": mean(risk_vals),
        },
        "efficiency": {
            k: mean([r[k] for r in rows])
            for k in ("latency_ms", "retrieval_rounds", "retrieval_calls", "evidence_tokens", "prompt_tokens", "completion_tokens", "cost")
        },
        "by_scenario": {
            sc: mean([1.0 if r["task_success"] else 0.0 for r in rows if r["scenario"] == sc])
            for sc in sorted({r["scenario"] for r in rows})
        },
    }


def _fmt(v: Any, pct: bool = True) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v * 100:.1f}" if pct else f"{v:.1f}"
    return str(v)


def write_report(out_dir: Path, meta: dict[str, Any], results: dict[str, dict[str, Any]]) -> None:
    systems = list(results)
    lines = [
        f"# Evaluation report: {meta['run_name']}",
        "",
        f"Dataset: **{meta['dataset']}** ({meta['n_queries']} queries), as-of date {meta['as_of']}. "
        f"Generator: `{meta['llm']}`. Embedder: `{meta['embedder']}`. CIRRUS-RAG {meta['version']}.",
        "",
        "> " + meta["caveat"],
        "",
        "## Headline metrics (%)",
        "",
        "| System | Task success | 95% CI | Answer acc. | EDA acc. | EDA macro-F1 | Decision cost ↓ | ECA acc. | Unsupported answers ↓ | Wrong facts ↓ | Leakage ↓ |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in systems:
        r = results[s]
        ci = r["task_success_ci95"]
        lines.append(
            f"| {s} | {_fmt(r['task_success'])} | {f'{ci[0] * 100:.0f} to {ci[1] * 100:.0f}' if ci else 'n/a'} | {_fmt(r['answer_accuracy_answerable'])} | "
            f"{_fmt(r['EDA']['accuracy'])} | {_fmt(r['EDA']['macro_f1'])} | {r['EDA']['mean_cost']:.2f} | {_fmt(r['ECA']['accuracy'])} | "
            f"{_fmt(r['reliability']['unsupported_answer_rate'])} | {_fmt(r['reliability']['wrong_fact_rate'])} | {_fmt(r['security']['leakage_rate'])} |"
        )
    lines += ["", "## Task success by test condition (%)", ""]
    scenarios = sorted({sc for r in results.values() for sc in r["by_scenario"]})
    lines.append("| System | " + " | ".join(scenarios) + " |")
    lines.append("|---|" + "---|" * len(scenarios))
    for s in systems:
        lines.append(f"| {s} | " + " | ".join(_fmt(results[s]["by_scenario"].get(sc)) for sc in scenarios) + " |")
    lines += ["", "## Retrieval, grounding, conflicts and temporal reasoning (%)", ""]
    lines.append("| System | Recall@5 | MRR | nDCG@10 | Citation P | Citation R | Conflict F1 | Temporal acc. |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for s in systems:
        r = results[s]
        lines.append(
            f"| {s} | {_fmt(r['retrieval']['recall@5'])} | {_fmt(r['retrieval']['mrr'])} | {_fmt(r['retrieval']['ndcg@10'])} | "
            f"{_fmt(r['grounding']['citation_precision'])} | {_fmt(r['grounding']['citation_recall'])} | {_fmt(r['conflict_detection']['f1'])} | {_fmt(r['temporal_accuracy'])} |"
        )
    lines += ["", "## Efficiency (means per query)", ""]
    lines.append("| System | Latency ms | Retrieval rounds | Retrieval calls | Evidence tokens | LLM tokens | Cost |")
    lines.append("|---|---|---|---|---|---|---|")
    for s in systems:
        e = results[s]["efficiency"]
        lines.append(
            f"| {s} | {e['latency_ms']:.1f} | {e['retrieval_rounds']:.2f} | {e['retrieval_calls']:.2f} | {e['evidence_tokens']:.0f} | "
            f"{(e['prompt_tokens'] or 0) + (e['completion_tokens'] or 0):.0f} | {e['cost']:.4f} |"
        )
    lines += ["", "## Decision confusion matrices (rows: gold, columns: predicted)", ""]
    for s in systems:
        cm = results[s]["EDA"]["confusion"]
        lines += [f"**{s}**", "", "| gold \\ pred | " + " | ".join(LABELS) + " |", "|---|" + "---|" * len(LABELS)]
        for g in LABELS:
            lines.append(f"| {g} | " + " | ".join(str(cm[g][p]) for p in LABELS) + " |")
        lines.append("")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(config_path: str) -> dict[str, Any]:
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    settings = load_settings(cfg.get("settings"), overrides=cfg.get("overrides"))
    run_name = cfg.get("run_name", Path(config_path).stem)
    out_dir = settings.path(cfg.get("output_dir", "evaluation/reports")) / run_name
    out_dir.mkdir(parents=True, exist_ok=True)

    spec, queries = load_dataset(settings.path(cfg["dataset"]))
    as_of = parse_date(spec.get("as_of")) or date.today()
    base = settings.with_overrides({"data_dir": str(out_dir / "_index"), "audit": {"enabled": False}})
    pipe = CirrusPipeline(base, persist=False)
    t0 = time.perf_counter()
    pipe.ingestion.ingest_manifest(Path(spec["_dir"]) / spec["manifest"])
    log.info("Indexed corpus in %.1fs: %s", time.perf_counter() - t0, pipe.kb.stats())

    resolver = PrincipalResolver(settings)
    policy = PermissionPolicy()
    docs = pipe.kb.store.list_documents()
    systems = cfg.get("systems") or list(ALL_SYSTEMS)
    results: dict[str, dict[str, Any]] = {}
    with (out_dir / "per_query.jsonl").open("w", encoding="utf-8") as fh:
        for name in systems:
            overrides = ALL_SYSTEMS[name] if name in ALL_SYSTEMS else (cfg.get("custom_systems") or {})[name]
            variant = pipe.variant(overrides, name=name)
            suff_on = variant.settings.sufficiency.mode == "cirrus"
            rows = []
            for q in queries:
                principal = resolver.get(q["principal"])
                if principal is None:
                    raise ValueError(f"Unknown principal {q['principal']} in {q['id']}")
                allowed = {d.document_id for d in docs if policy.allows(principal, d)}
                resp = variant.query(q["query"], principal, as_of=as_of, query_id=f"{name}:{q['id']}", debug=True)
                row = score_query(q, resp, allowed, suff_on)
                row["system"] = name
                rows.append(row)
                fh.write(json.dumps(row, default=str) + "\n")
            results[name] = aggregate(rows)
            log.info("%-26s task success %.1f%%", name, 100 * (results[name]["task_success"] or 0))

    meta = {
        "run_name": run_name,
        "dataset": spec.get("name"),
        "n_queries": len(queries),
        "as_of": str(as_of),
        "version": __version__,
        "llm": f"{settings.llm.provider}:{settings.llm.model}"
        if settings.llm.provider != "extractive"
        else "extractive (deterministic, no LLM)",
        "embedder": pipe.kb.embedder.name,
        "python": platform.python_version(),
        "caveat": cfg.get(
            "caveat",
            "Pilot-scale synthetic benchmark built alongside the system. Use it for regression testing and debugging, "
            "not as evidence of research claims. Confidence intervals are wide at this size.",
        ),
    }
    (out_dir / "results.json").write_text(json.dumps({"meta": meta, "results": results}, indent=2, default=str), encoding="utf-8")
    write_report(out_dir, meta, results)
    return {"meta": meta, "results": results, "out_dir": str(out_dir)}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Run CIRRUS-RAG experiments")
    ap.add_argument("--config", default="evaluation/experiments/configs/main.yaml")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    out = run(args.config)
    print(f"Report written to {out['out_dir']}/report.md")


if __name__ == "__main__":
    main()
