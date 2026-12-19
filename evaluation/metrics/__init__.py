"""Evaluation metrics for CIRRUS-RAG.

Covers the dimensions in the research blueprint: retrieval quality, answer
quality, grounding, evidence completeness (ECA), decision quality (EDA),
conflict handling, temporal reasoning, security, efficiency and reliability.
Each metric is a small pure function so it can be unit-tested and reused.
"""

from __future__ import annotations

import math
import random
import re
from collections import Counter
from collections.abc import Callable, Sequence
from typing import Any

from cirrus.text import numbers_in

LABELS = ["ANSWER", "ANSWER_PARTIAL", "CLARIFY", "ABSTAIN"]

# Cost of predicting column label when the gold label is the row label.
# Answering when the system should abstain is the costliest error; presenting
# an incomplete answer as complete is next. Adjust to your risk appetite.
DEFAULT_DECISION_COSTS: dict[str, dict[str, float]] = {
    "ANSWER": {"ANSWER": 0, "ANSWER_PARTIAL": 0.5, "CLARIFY": 1, "ABSTAIN": 1},
    "ANSWER_PARTIAL": {"ANSWER": 3, "ANSWER_PARTIAL": 0, "CLARIFY": 1, "ABSTAIN": 1},
    "CLARIFY": {"ANSWER": 2, "ANSWER_PARTIAL": 2, "CLARIFY": 0, "ABSTAIN": 0.5},
    "ABSTAIN": {"ANSWER": 5, "ANSWER_PARTIAL": 4, "CLARIFY": 0.5, "ABSTAIN": 0},
}


# ---------------------------------------------------------------- retrieval
def recall_at_k(retrieved: Sequence[str], relevant: set[str], k: int) -> float | None:
    if not relevant:
        return None
    return len(set(retrieved[:k]) & relevant) / len(relevant)


def precision_at_k(retrieved: Sequence[str], relevant: set[str], k: int) -> float | None:
    if not relevant:
        return None
    top = retrieved[:k]
    return len(set(top) & relevant) / max(1, len(top))


def mrr(retrieved: Sequence[str], relevant: set[str]) -> float | None:
    if not relevant:
        return None
    for i, d in enumerate(retrieved, start=1):
        if d in relevant:
            return 1.0 / i
    return 0.0


def ndcg_at_k(retrieved: Sequence[str], relevant: set[str], k: int) -> float | None:
    if not relevant:
        return None
    dcg = sum(1.0 / math.log2(i + 1) for i, d in enumerate(retrieved[:k], start=1) if d in relevant)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(k, len(relevant)) + 1))
    return dcg / ideal if ideal else 0.0


# ---------------------------------------------------------------- answers
def _norm_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower().replace(",", ""))


def token_f1(pred: str, gold: str) -> float:
    p, g = _norm_tokens(pred), _norm_tokens(gold)
    if not p or not g:
        return float(p == g)
    common = Counter(p) & Counter(g)
    same = sum(common.values())
    if same == 0:
        return 0.0
    prec, rec = same / len(p), same / len(g)
    return 2 * prec * rec / (prec + rec)


def fact_present(fact: str, text: str) -> bool:
    """Numeric facts match by value (so '1.31 million' == '1,310,000');
    textual facts match case-insensitively."""
    nums = numbers_in(fact)
    if nums and re.fullmatch(r"[\d,.\s$£€]+", fact.strip()):
        found = numbers_in(text)
        return all(any(math.isclose(n, f, rel_tol=1e-6) for f in found) for n in nums)
    return fact.lower() in text.lower()


# ---------------------------------------------------------------- classification
def prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": p, "recall": r, "f1": f, "support": tp + fn}


def decision_report(gold: list[str], pred: list[str], costs: dict[str, dict[str, float]] | None = None) -> dict[str, Any]:
    """Evidence Decision Accuracy (EDA): per-class P/R/F1, macro-F1, accuracy,
    confusion matrix and mean cost-sensitive decision cost (lower is better)."""
    costs = costs or DEFAULT_DECISION_COSTS
    per_class = {}
    for lab in LABELS:
        tp = sum(g == lab and p == lab for g, p in zip(gold, pred, strict=True))
        fp = sum(g != lab and p == lab for g, p in zip(gold, pred, strict=True))
        fn = sum(g == lab and p != lab for g, p in zip(gold, pred, strict=True))
        per_class[lab] = prf(tp, fp, fn)
    present = [lab for lab in LABELS if per_class[lab]["support"] > 0]
    confusion = {g: {p: sum(1 for a, b in zip(gold, pred, strict=True) if a == g and b == p) for p in LABELS} for g in LABELS}
    return {
        "accuracy": sum(g == p for g, p in zip(gold, pred, strict=True)) / max(1, len(gold)),
        "macro_f1": sum(per_class[lab]["f1"] for lab in present) / max(1, len(present)),
        "per_class": per_class,
        "confusion": confusion,
        "mean_cost": sum(costs[g][p] for g, p in zip(gold, pred, strict=True)) / max(1, len(gold)),
    }


def binary_report(gold: list[bool], pred: list[bool]) -> dict[str, float]:
    tp = sum(g and p for g, p in zip(gold, pred, strict=True))
    fp = sum((not g) and p for g, p in zip(gold, pred, strict=True))
    fn = sum(g and (not p) for g, p in zip(gold, pred, strict=True))
    out = prf(tp, fp, fn)
    out["accuracy"] = sum(g == p for g, p in zip(gold, pred, strict=True)) / max(1, len(gold))
    return out


# ---------------------------------------------------------------- statistics
def mean(values: Sequence[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None


def bootstrap_ci(values: Sequence[float], n: int = 2000, alpha: float = 0.05, seed: int = 13) -> tuple[float, float] | None:
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return None
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(vals) for _ in vals) / len(vals) for _ in range(n))
    return means[int(alpha / 2 * n)], means[int((1 - alpha / 2) * n) - 1]


def summarise(rows: list[dict[str, Any]], key: str, fn: Callable[[list], Any] = mean) -> Any:
    return fn([r.get(key) for r in rows])
